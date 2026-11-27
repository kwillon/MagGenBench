"""Retrieve and cache MP thermo entries by exact chemical subsystem."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

THERMO_TYPE = "GGA_GGA+U"
ENDPOINT = "https://api.materialsproject.org"
FIELDS = ("material_id", "thermo_id", "thermo_type", "chemsys", "entries", "is_stable",
          "energy_per_atom", "energy_above_hull", "last_updated")


def subsystems(system):
    elements = sorted(set(system.split("-")))
    if not all(elements):
        raise ValueError("Empty element in chemical system")
    return {"-".join(parts) for size in range(1, len(elements) + 1)
            for parts in combinations(elements, size)}


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def structure_hash(structure):
    return hashlib.sha256(json_bytes(structure)).hexdigest()


def normalize_doc(doc):
    """Preserve the thermo document's correction exactly once."""
    from pymatgen.entries.computed_entries import ComputedStructureEntry

    if doc["thermo_type"] != THERMO_TYPE:
        raise ValueError(f"Unexpected thermo type for {doc['material_id']}")
    entries = []
    for run_type, raw in sorted(doc["entries"].items()):
        if run_type not in {"GGA", "GGA+U"}:
            raise ValueError(f"Unexpected energy run type {run_type}")
        entry = ComputedStructureEntry.from_dict(raw)
        composition = entry.composition.element_composition
        if composition.chemical_system != doc["chemsys"] or composition != entry.structure.composition.element_composition:
            raise ValueError(f"Entry and structure compositions disagree for {entry.entry_id}")
        if not entry.entry_id:
            raise ValueError(f"Missing calculation identity for {doc['material_id']}")
        structure = entry.structure.as_dict()
        matches_thermo_energy = math.isclose(
            entry.energy_per_atom, doc["energy_per_atom"], rel_tol=0, abs_tol=1e-6
        )
        entries.append({
            "entry_id": f"{doc['material_id']}-{run_type}", "source_entry_id": raw["entry_id"],
            "material_id": str(doc["material_id"]),
            "thermo_id": doc.get("thermo_id") or f"{doc['material_id']}_{THERMO_TYPE}",
            "thermo_type": THERMO_TYPE, "run_type": run_type,
            "chemical_system": doc["chemsys"], "composition": composition.get_el_amt_dict(),
            "energy_total_eV": entry.uncorrected_energy, "corrected_energy_total_eV": entry.energy,
            "correction_eV": entry.correction, "energy_adjustments": raw.get("energy_adjustments", []),
            "structure": structure, "structure_sha256": structure_hash(structure),
            "mp_selected_energy": matches_thermo_energy,
            "mp_stable": bool(doc["is_stable"] and matches_thermo_energy),
            "mp_reported_hull_eV_per_atom": doc["energy_above_hull"] if matches_thermo_energy else None,
            "last_updated": doc["last_updated"],
        })
    if not any(entry["mp_selected_energy"] for entry in entries):
        raise ValueError(f"No entry matches the MP thermodynamic energy for {doc['material_id']}")
    return entries


class ReferenceCache:
    def __init__(self, path: Path, *, read_only=False):
        if read_only:
            self.db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS systems (
                version TEXT, system TEXT, retrieved TEXT, api_version TEXT, documents INTEGER,
                PRIMARY KEY (version, system)
            );
            CREATE TABLE IF NOT EXISTS entries (
                version TEXT, system TEXT, material_id TEXT, entry_id TEXT, payload TEXT,
                PRIMARY KEY (version, system, material_id, entry_id)
            );
        """)

    def close(self):
        self.db.close()

    def completed(self, version):
        return {row[0] for row in self.db.execute("SELECT system FROM systems WHERE version = ?", (version,))}

    def save_batch(self, version, documents, api_version):
        stamp = datetime.now(timezone.utc).isoformat()
        with self.db:
            for system, docs in documents.items():
                entries = {}
                for doc in docs:
                    for entry in normalize_doc(doc):
                        key = (entry["material_id"], entry["entry_id"])
                        if key in entries and entries[key] != entry:
                            raise ValueError(f"Conflicting duplicate MP entry {key}")
                        entries[key] = entry
                self.db.execute("DELETE FROM entries WHERE version = ? AND system = ?", (version, system))
                self.db.executemany(
                    "INSERT INTO entries VALUES (?, ?, ?, ?, ?)",
                    [(version, system, *key, json_bytes(entry).decode()) for key, entry in entries.items()],
                )
                self.db.execute("INSERT OR REPLACE INTO systems VALUES (?, ?, ?, ?, ?)",
                                (version, system, stamp, api_version, len(docs)))

    def export(self, version, systems):
        metadata = {row[0]: row[1:] for row in self.db.execute(
            "SELECT system, retrieved, api_version, documents FROM systems WHERE version = ?", (version,)
        ) if row[0] in systems}
        entries = []
        for system in sorted(metadata):
            entries.extend(json.loads(row[0]) for row in self.db.execute(
                "SELECT payload FROM entries WHERE version = ? AND system = ? ORDER BY material_id, entry_id",
                (version, system),
            ))
        return metadata, entries


class MPClient:
    def __init__(self, session, api_key, *, pause=time.sleep):
        if not api_key:
            raise ValueError("Set MP_API_KEY in the process environment for online retrieval")
        self.session = session
        self.headers = {"X-API-KEY": api_key}
        self.pause = pause
        self.requests = 0

    def get(self, route, params=None):
        import requests

        for attempt in range(5):
            self.requests += 1
            try:
                response = self.session.get(ENDPOINT + route, params=params, headers=self.headers, timeout=90)
            except (requests.ConnectionError, requests.Timeout):
                self.pause(2 ** attempt)
                continue
            if response.status_code == 429 or response.status_code >= 500:
                delay = response.headers.get("Retry-After", "")
                self.pause(max(2 ** attempt, int(delay) if delay.isdigit() else 0))
                continue
            if not response.ok:
                raise RuntimeError(f"MP {route} returned HTTP {response.status_code}")
            return response.json()
        raise RuntimeError(f"MP {route} failed after five attempts")

    def database_version(self):
        version = self.get("/heartbeat")["db_version"]
        if not version:
            raise ValueError("MP did not report a database version")
        return version

    def fetch(self, systems):
        docs = {system: [] for system in systems}
        ids = set()
        expected = None
        api_version = None
        while expected is None or len(ids) < expected:
            payload = self.get("/materials/thermo/", {
                "chemsys": ",".join(systems), "thermo_types": THERMO_TYPE,
                "_fields": ",".join(FIELDS), "_limit": 500, "_skip": len(ids),
            })
            meta = payload["meta"]
            if expected is not None and (meta["total_doc"] != expected or meta["api_version"] != api_version):
                raise RuntimeError("MP pagination metadata changed within a batch")
            expected, api_version = meta["total_doc"], meta["api_version"]
            if not payload["data"] and len(ids) < expected:
                raise RuntimeError("MP pagination ended before total_doc")
            for doc in payload["data"]:
                identity = (doc["material_id"], doc["thermo_type"])
                if identity in ids or doc["chemsys"] not in docs:
                    raise RuntimeError("MP returned a duplicate or unexpected document during pagination")
                ids.add(identity)
                docs[doc["chemsys"]].append(doc)
        if len(ids) != expected:
            raise RuntimeError("MP document count differs from total_doc")
        return docs, api_version


def populate(cache, client, version, systems, batch_size=35):
    if batch_size < 1:
        raise ValueError("Batch size must be positive")
    pending = sorted(set(systems) - cache.completed(version), key=lambda key: (key.count("-"), key))
    for start in range(0, len(pending), batch_size):
        batch = pending[start:start + batch_size]
        docs, api_version = client.fetch(batch)
        if client.database_version() != version:
            raise RuntimeError("MP database version changed during retrieval")
        cache.save_batch(version, docs, api_version)
    return len(pending)

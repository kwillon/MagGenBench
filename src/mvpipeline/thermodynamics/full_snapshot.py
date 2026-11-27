"""Materialize a version-pinned MP thermo partition and audit subsystem coverage."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from mvpipeline.enrichment.standardized import read_csv, sha256_file
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR

from .download import CACHE_NAME, write_json
from .references import FIELDS, THERMO_TYPE, ReferenceCache, json_bytes, normalize_doc

STAGE_DIR = OUTPUT_DIR / "stage3"
VERSION = "2026.09.28"
DELTA_REVISION = 4
BUCKET = "https://materialsproject-build.s3.amazonaws.com/collections/thermo/"
OBJECT = ("version=2026-09-28/thermo_type=GGA_GGA%252BU/"
          "part-00000-05ebcbbc-3530-4cf6-8e52-6aca01f1baa7-c000.zstd.parquet")
OBJECT_BYTES = 231032760
OBJECT_SHA256 = "3bdd8daa844a3a47959402a5bc3f3e81406f5de67e0272e087e9c19ecb81368f"
NORMALIZATION_VERSION = 2
BULK_NAME = "mp_2026.09.28_gga_gga_u.parquet"
FULL_CACHE = "full_reference_cache.sqlite"
PROVENANCE = "full_reference_manifest.json"


def inventory_sources(root):
    return read_csv(root / OUTPUT_DIR / "reference_system_inventory.csv")[1]


def delta_active_files(logs):
    active = {}
    for body in logs:
        for line in body.splitlines():
            action = json.loads(line)
            if "protocol" in action and action["protocol"]["minReaderVersion"] > 1:
                raise ValueError("Unsupported Delta protocol")
            if "add" in action:
                added = action["add"]
                if added.get("deletionVector"):
                    raise ValueError("Delta deletion vectors require a dedicated reader")
                active[added["path"]] = added
            if "remove" in action:
                active.pop(action["remove"]["path"], None)
    return active


def verify_delta_logs(logs):
    active = delta_active_files(logs)
    subset = {p: info["size"] for p, info in active.items() if info["partitionValues"] == {
        "version": VERSION.replace(".", "-"), "thermo_type": THERMO_TYPE,
    }}
    if subset != {OBJECT: OBJECT_BYTES}:
        raise ValueError(f"Pinned Delta partition differs from the expected object: {subset}")


def fetch_partition(output):
    import requests

    output.mkdir(parents=True, exist_ok=True)
    logs = output / "thermo_delta_log"
    logs.mkdir(exist_ok=True)
    paths = []
    with requests.Session() as session:
        for revision in range(DELTA_REVISION + 1):
            name = f"{revision:020}.json"
            path = logs / name
            if not path.exists():
                response = session.get(BUCKET + "_delta_log/" + name, timeout=30)
                response.raise_for_status()
                path.write_bytes(response.content)
            paths.append(path)
        verify_delta_logs([path.read_bytes() for path in paths])
        target = output / BULK_NAME
        if not target.exists():
            partial = target.with_suffix(".partial")
            with session.get(BUCKET + OBJECT, timeout=(30, 120), stream=True) as response:
                response.raise_for_status()
                with partial.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=2**20):
                        handle.write(chunk)
            if partial.stat().st_size != OBJECT_BYTES:
                raise ValueError("MP partition byte count mismatch")
            partial.replace(target)
        if target.stat().st_size != OBJECT_BYTES:
            raise ValueError("MP partition byte count mismatch")
    return target, {path.name: sha256_file(path) for path in paths}


def materialize(root, partition, log_hashes):
    """Publish a local cache only after the whole partition has been scanned."""
    import pyarrow.parquet as pq

    output = root / STAGE_DIR
    output.mkdir(parents=True, exist_ok=True)
    digest = sha256_file(partition)
    if digest != OBJECT_SHA256:
        raise ValueError("MP partition SHA-256 mismatch")
    systems = {row["chemical_system"] for row in inventory_sources(root)}
    required_hash = hashlib.sha256(json_bytes(sorted(systems))).hexdigest()
    state_path = output / "snapshot_import.json"
    database = output / FULL_CACHE
    if state_path.exists() and database.exists():
        state = json.loads(state_path.read_bytes())
        if (state["object_sha256"], state["required_systems_sha256"]) != (digest, required_hash):
            raise ValueError("Frozen MP snapshot differs from the requested input")
        if state.get("normalization_version") == NORMALIZATION_VERSION:
            return state
    parquet = pq.ParquetFile(partition)
    columns = [field for field in (*FIELDS, "deprecated") if field in parquet.schema_arrow.names]
    required = set(FIELDS) - {"thermo_id", "thermo_type"}
    if not required <= set(columns):
        raise ValueError(f"Missing MP columns {sorted(required - set(columns))}")
    stage = database.with_suffix(".partial.sqlite")
    cache = ReferenceCache(stage)
    counts = Counter()
    failures = {}
    try:
        cache.db.executescript("DELETE FROM entries; DELETE FROM systems;")
        for batch in parquet.iter_batches(batch_size=1024, columns=columns):
            rows = []
            for doc in batch.to_pylist(maps_as_pydicts="strict"):
                system = doc["chemsys"]
                if system not in systems:
                    continue
                doc["thermo_type"] = THERMO_TYPE
                last = doc["last_updated"]
                doc["last_updated"] = last.isoformat() if isinstance(last, datetime) else last
                counts[system] += 1
                try:
                    entries = normalize_bulk_doc(doc)
                    rows.extend((VERSION, system, entry["material_id"], entry["entry_id"],
                                 json_bytes(entry).decode()) for entry in entries)
                except (ValueError, TypeError, KeyError, AttributeError) as exc:
                    failures.setdefault(system, []).append(f"{doc['material_id']}: {exc}")
            with cache.db:
                for row in rows:
                    cache.db.execute("INSERT INTO entries VALUES (?, ?, ?, ?, ?) "
                                     "ON CONFLICT DO NOTHING", row)
                    stored = cache.db.execute(
                        "SELECT payload FROM entries WHERE version=? AND system=? AND material_id=? AND entry_id=?",
                        row[:4],
                    ).fetchone()[0]
                    if stored != row[4]:
                        failures.setdefault(row[1], []).append(f"Conflicting duplicate entry {row[3]}")
        stamp = datetime.now(timezone.utc).isoformat()
        with cache.db:
            cache.db.executemany("INSERT INTO systems VALUES (?, ?, ?, ?, ?)", (
                (VERSION, system, stamp, f"aws_delta_revision_{DELTA_REVISION}", counts[system])
                for system in sorted(systems - failures.keys())
            ))
    finally:
        cache.close()
    stage.replace(database)
    state = {
        "database_version": VERSION, "thermo_type": THERMO_TYPE,
        "source": BUCKET + OBJECT, "object_bytes": partition.stat().st_size, "object_sha256": digest,
        "delta_revision": DELTA_REVISION, "delta_log_sha256": log_hashes,
        "parquet_total_documents": parquet.metadata.num_rows, "matched_documents": sum(counts.values()),
        "required_systems_sha256": required_hash, "incomplete_systems": failures,
        "normalization_version": NORMALIZATION_VERSION,
    }
    write_json(state_path, state)
    return state


def normalize_bulk_doc(doc):
    """Decode Delta's JSON adjustment column and sparse Structure fields."""
    for raw in doc["entries"].values():
        if isinstance(raw["energy_adjustments"], str):
            raw["energy_adjustments"] = json.loads(raw["energy_adjustments"])
        structure = raw["structure"]
        for site in structure["sites"]:
            if site.get("name") is None:
                site.pop("name", None)
            site["properties"] = {key: value for key, value in (site.get("properties") or {}).items()
                                  if value is not None}
            site["species"] = [{key: value for key, value in species.items() if value is not None}
                               for species in site["species"]]
    entries = normalize_doc(doc)
    for entry in entries:
        raw = doc["entries"][entry["run_type"]]
        entry["source_task_id"] = raw.get("data", {}).get("task_id")
        entry["source_license"] = raw.get("data", {}).get("license")
        entry["mp_deprecated"] = doc.get("deprecated")
    return entries


def json_entry_rows(db, version=VERSION, *, systems=None):
    cursor = db.execute("SELECT system, material_id, entry_id, payload FROM entries "
                        "WHERE version=? ORDER BY system, material_id, entry_id", (version,))
    for system, material, entry_id, payload in cursor:
        if systems is None or system in systems:
            yield system, material, entry_id, json.loads(payload)


def compare_entry(a, b):
    return (
        a["composition"] == b["composition"] and a["run_type"] == b["run_type"]
        and geometry_sha256(a["structure"]) == geometry_sha256(b["structure"])
        and all(math.isclose(a[field], b[field], rel_tol=0, abs_tol=1e-10)
                for field in ("energy_total_eV", "corrected_energy_total_eV"))
    )


def geometry_sha256(structure):
    """Hash exact ordered model input, excluding ancillary MP site metadata."""
    def numbers(values):
        return [float(value) if value else 0.0 for value in values]

    model_input = {
        "lattice": [numbers(row) for row in structure["lattice"]["matrix"]],
        "pbc": structure["lattice"].get("pbc", [True, True, True]),
        "sites": [
            [numbers(site["abc"]), sorted((specie["element"], float(specie["occu"])) for specie in site["species"])]
            for site in structure["sites"]
        ],
    }
    return hashlib.sha256(json_bytes(model_input)).hexdigest()


def report_inventory(root, state):
    output = root / STAGE_DIR
    source = inventory_sources(root)
    pilot = ReferenceCache(root / OUTPUT_DIR / CACHE_NAME)
    full = ReferenceCache(output / FULL_CACHE)
    energy_db = sqlite3.connect(root / OUTPUT_DIR / "chgnet_reference_energies.sqlite")
    try:
        original_completed = pilot.completed(VERSION)
        before = {(s, m, e): row for s, m, e, row in json_entry_rows(pilot.db)}
        completed = full.completed(VERSION)
        checked = set()
        previous_energy = {digest for digest, value in energy_db.execute("SELECT structure_sha256,result FROM predicted")
                           if "energy_eV_per_atom" in json.loads(value)}
        systems = Counter()
        evaluated = Counter()
        hashes_by_system = {}
        size_by_hash = {}
        geometry_by_payload = {}
        geometry_sizes = {}
        rest_by_geometry = {}
        for old in before.values():
            key = geometry_sha256(old["structure"])
            rest_by_geometry.setdefault(key, set()).add(old["structure_sha256"])
        energies_by_geometry = {key for key, hashes in rest_by_geometry.items() if hashes & previous_energy}
        matching = 0
        different = []
        new_in_pilot_systems = []
        manifest_hash = hashlib.sha256()
        for key, material, eid, row in json_entry_rows(full.db):
            digest = row["structure_sha256"]
            geometry = geometry_sha256(row["structure"])
            manifest_hash.update(json_bytes(row))
            size_by_hash[digest] = len(row["structure"]["sites"])
            geometry_by_payload[digest] = geometry
            geometry_sizes[geometry] = size_by_hash[digest]
            hashes_by_system.setdefault(key, set()).add(digest)
            systems[key] += 1
            evaluated[key] += geometry in energies_by_geometry
            identity = (key, material, eid)
            if identity in before:
                checked.add(identity)
                if compare_entry(before[identity], row):
                    matching += 1
                else:
                    different.append(identity)
            elif key in original_completed:
                new_in_pilot_systems.append(identity)
        original_absent = sorted(before.keys() - checked)
        report = []
        for row in source:
            key = row["chemical_system"]
            report.append({
                **row, "cached_in_pilot": key in original_completed, "reference_status": (
                    "incomplete" if key in state["incomplete_systems"] else
                    ("completed_nonempty" if systems[key] else "completed_empty") if key in completed else "missing"
                ),
                "reference_entries": systems[key], "unique_reference_structures": len(hashes_by_system.get(key, ())),
                "reference_entries_with_cached_chgnet": evaluated[key],
            })
        write_stage_csv_atomic(output / "full_reference_inventory.csv", report, list(report[0]))
        outstanding = [row for row in report if row["reference_status"] in {"incomplete", "missing"}
                       or (row["n_elements"] == "1" and not row["reference_entries"])]
        write_stage_csv_atomic(output / "missing_reference_systems.csv", outstanding, list(report[0]))
        aliases = [
            {"bulk_structure_sha256": digest, "geometry_sha256": geometry,
             "rest_energy_structure_hashes": sorted(rest_by_geometry.get(geometry, ()))}
            for digest, geometry in sorted(geometry_by_payload.items())
        ]
        write_stage_csv_atomic(output / "full_reference_structure_index.csv", aliases, list(aliases[0]))
        cached_geometries = geometry_sizes.keys() & energies_by_geometry
        result = {
            **state, "required_systems": len(report), "completed_systems": len(completed),
            "original_cached_systems": len(original_completed),
            "original_missing_systems": len(report) - len(original_completed),
            "snapshot_entries": sum(systems.values()), "snapshot_unique_serialized_structure_hashes": len(size_by_hash),
            "snapshot_unique_structures": len(geometry_sizes),
            "snapshot_unique_structures_already_evaluated": len(cached_geometries),
            "reference_structure_index_sha256": sha256_file(output / "full_reference_structure_index.csv"),
            "snapshot_payload_sha256": manifest_hash.hexdigest(), "cache_file": FULL_CACHE,
            "cache_bytes": (output / FULL_CACHE).stat().st_size,
            "subsystem_status_counts": Counter(row["reference_status"] for row in report),
            "structure_size_sites_histogram": dict(sorted(Counter(geometry_sizes.values()).items())),
            "cached_structure_size_sites_histogram": dict(sorted(
                Counter(geometry_sizes[digest] for digest in cached_geometries).items()
            )),
            "reference_coverage": "Version-pinned official MP availability only",
            "rest_overlap": {"common_entries": len(checked), "matched_entries": matching,
                             "differing_entries": different, "pilot_entries_absent": original_absent,
                             "bulk_additions_in_pilot_systems": new_in_pilot_systems},
        }
        write_json(output / PROVENANCE, result)
        return result
    finally:
        pilot.close()
        full.close()
        energy_db.close()

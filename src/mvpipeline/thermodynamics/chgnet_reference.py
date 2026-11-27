"""Bounded single-point CHGNet reference inference with persistent reuse."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
import warnings
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path

from mvpipeline.enrichment.standardized import sha256_file

from .references import json_bytes, subsystems

CHECKPOINT = "0.3.0"
ENERGY_CACHE = "chgnet_reference_energies.sqlite"
REPLAY_TOLERANCE = 2e-5


def choose_references(entries, candidates, *, limit, site_limit):
    """Cover unary controls and whole subsystems where the budget permits."""
    by_sha = {}
    by_system = defaultdict(set)
    for entry in entries:
        digest = entry["structure_sha256"]
        if len(entry["structure"]["sites"]) <= site_limit:
            previous = by_sha.get(digest)
            if previous is None or entry["mp_stable"]:
                by_sha[digest] = entry
            by_system[entry["chemical_system"]].add(digest)
    counts = Counter(row["chemical_system"] for row in candidates if row["pilot_subset"] == "main")

    def order(digest):
        entry = by_sha[digest]
        distance = entry["mp_reported_hull_eV_per_atom"]
        return (not entry["mp_stable"], entry["chemical_system"].count("-"),
                distance if distance is not None else math.inf, digest)

    ordered_refs = sorted(by_sha, key=order)
    selected = dict.fromkeys(
        digest for digest in ordered_refs
        if by_sha[digest]["mp_stable"] and "-" not in by_sha[digest]["chemical_system"]
    )
    selected = dict.fromkeys(list(selected)[:limit])
    for system in sorted(counts, key=lambda key: (key.count("-"), -counts[key], key)):
        pool = set().union(*(by_system[subsystem] for subsystem in subsystems(system)))
        if len(pool | selected.keys()) <= limit:
            selected.update(dict.fromkeys(sorted(pool - selected.keys(), key=order)))
    for digest in ordered_refs:
        if len(selected) == limit:
            break
        selected[digest] = None
    return [by_sha[digest] for digest in selected]


class CHGNetRunner:
    def __init__(self, device="cpu", threads=2):
        import torch
        from chgnet.model import CHGNet

        torch.set_num_threads(threads)
        self.model = CHGNet.load(model_name=CHECKPOINT, use_device=device)
        checkpoint_dir = Path(__import__("chgnet").__file__).parent / "pretrained" / CHECKPOINT
        checkpoints = list(checkpoint_dir.glob("*.pth.tar"))
        if len(checkpoints) != 1:
            raise RuntimeError(f"Cannot identify unique checkpoint file in {checkpoint_dir}")
        self.protocol = {
            "checkpoint": CHECKPOINT, "checkpoint_sha256": sha256_file(checkpoints[0]),
            "chgnet": version("chgnet"), "torch": torch.__version__, "pymatgen": version("pymatgen"),
            "graph_algorithm": self.model.graph_converter.algorithm,
            "atom_graph_cutoff_A": self.model.graph_converter.atom_graph_cutoff,
            "device": device, "threads": threads, "task": "e", "geometry_protocol": "static_single_point",
        }

    def predict(self, structure):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            result = float(self.model.predict_structure(structure, task="e")["e"])
        if not math.isfinite(result):
            raise ValueError("Nonfinite CHGNet result")
        return result


def replay_candidates(runner, candidates, root):
    from pymatgen.core import Structure

    counts = Counter()
    rows = []
    for row in candidates:
        cohort = row["analysis_cohort"]
        if row["pilot_subset"] != "main" or counts[cohort] >= 2:
            continue
        counts[cohort] += 1
        path = root / row["cif_path"]
        if sha256_file(path) != row["cif_sha256"]:
            raise RuntimeError(f"Pilot input CIF changed for {row['structure_id']}")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                value = runner.predict(Structure.from_file(path))
            delta = value - float(row["chgnet_energy_eV_per_atom"])
            rows.append({"structure_id": row["structure_id"], "checkpoint_energy_eV_per_atom": value,
                         "delta_eV_per_atom": delta, "matches": abs(delta) <= REPLAY_TOLERANCE})
        except (ValueError, RuntimeError, AttributeError, SystemExit) as exc:
            rows.append({"structure_id": row["structure_id"], "error": str(exc), "matches": False})
    return rows


def infer_references(path, protocol, selected, *, runner=None):
    from pymatgen.core import Structure

    signature = hashlib.sha256(json_bytes(protocol)).hexdigest()
    results = {}
    run_start = time.monotonic()
    attempted = 0
    db = sqlite3.connect(path, timeout=30)
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS predicted (
            signature TEXT, structure_sha256 TEXT, result TEXT,
            PRIMARY KEY(signature, structure_sha256)
        )""")
        for entry in selected:
            digest = entry["structure_sha256"]
            cached = db.execute("SELECT result FROM predicted WHERE signature = ? AND structure_sha256 = ?",
                                (signature, digest)).fetchone()
            if cached:
                results[digest] = json.loads(cached[0])
            elif runner is not None:
                attempted += 1
                start = time.monotonic()
                try:
                    structure = Structure.from_dict(entry["structure"])
                    value = runner.predict(structure)
                    result = {"energy_eV_per_atom": value}
                except (ValueError, RuntimeError, AttributeError, SystemExit) as exc:
                    result = {"error": f"{type(exc).__name__}: {exc}"}
                result["seconds"] = time.monotonic() - start
                with db:
                    db.execute("INSERT OR IGNORE INTO predicted VALUES (?, ?, ?)",
                               (signature, digest, json_bytes(result).decode()))
                results[digest] = result
                if attempted % 100 == 0:
                    print(f"CHGNet reference checkpoint: {len(results)}/{len(selected)}", flush=True)
    finally:
        db.close()
    return results, {"new_inferences": attempted, "inference_seconds": time.monotonic() - run_start}

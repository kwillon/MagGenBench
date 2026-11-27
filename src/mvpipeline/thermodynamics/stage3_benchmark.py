"""Bounded timing and memory benchmarks on measured reference pools."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from mvpipeline.enrichment.standardized import read_csv
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR

from .chgnet_reference import CHGNetRunner, ENERGY_CACHE
from .download import CACHE_NAME, write_json
from .full_run import (RUN_ENERGY_NAME, cached_energies, candidate_rows, forward_rows, frozen_protocol,
                       geometry_energy_index, geometry_index, make_hull, score_one, seeded_cache)
from .full_snapshot import FULL_CACHE, PROVENANCE, STAGE_DIR
from .hull import FixedHull
from .linear_hull import LinearHull
from .references import ReferenceCache, json_bytes, subsystems

EQUIVALENCE_TOLERANCE = 1e-7


def worker(path, engine):
    from pymatgen.analysis.phase_diagram import PhaseDiagram  # noqa: F401
    from scipy.optimize import linprog  # noqa: F401

    data = json.loads(path.read_bytes())
    cls = FixedHull if engine == "pymatgen_phase_diagram" else LinearHull
    start = time.perf_counter()
    hull = cls(data["entries"], data["completed"])
    result = score_one(data["candidate"], hull)
    print(json.dumps({"status": result["calculation_status"], "solve_seconds": time.perf_counter() - start,
                      "energy_eV_per_atom": result.get("reference_hull_energy_eV_per_atom"),
                      "residual": result.get("composition_residual")}))


def timed_worker(case, engine, timeout):
    import psutil

    begin = time.perf_counter()
    args = [sys.executable, "-m", "mvpipeline.thermodynamics.stage3_benchmark", "worker", str(case), engine]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
        task = psutil.Process(process.pid)
        max_rss = 0
        while process.poll() is None and time.perf_counter() - begin < timeout:
            try:
                measured = []
                for member in (task, *task.children(recursive=True)):
                    try:
                        info = member.memory_info()
                        measured.append(getattr(info, "peak_wset", info.rss))
                    except psutil.NoSuchProcess:
                        continue
                max_rss = max(max_rss, sum(measured))
            except psutil.NoSuchProcess:
                break
            time.sleep(0.02)
        if process.poll() is None:
            for child in task.children(recursive=True):
                try:
                    child.kill()
                except psutil.NoSuchProcess:
                    pass
            process.kill()
            process.communicate()
            result = {"status": "worker_timeout"}
        else:
            stdout, stderr = process.communicate()
            result = json.loads(stdout) if process.returncode == 0 else {
                "status": "worker_error", "error": stderr[-1000:],
            }
    return dict(result, wall_seconds=time.perf_counter() - begin, peak_rss_MiB=max_rss / 2**20)


def benchmark_hulls(root, timeout=20):
    output = root / STAGE_DIR
    cache = ReferenceCache(output / FULL_CACHE)
    try:
        hull, _ = make_hull(cache, "a")
    finally:
        cache.close()
    candidates = defaultdict(list)
    for row in candidate_rows(root):
        order = len(row["chemical_system"].split("-"))
        if order >= 2 and row["chgnet_energy_eV_per_atom"]:
            candidates[order].append(row)

    result_rows = []
    equivalence = []
    for order, rows in sorted(candidates.items()):
        eligible = []
        for row in rows:
            keys = subsystems(row["chemical_system"])
            elements = row["chemical_system"].split("-")
            if keys <= hull.completed_systems and all(hull.entries[el] for el in elements):
                count = sum(len(hull.entries[key]) for key in keys)
                eligible.append((count, row["structure_id"], row))
        if not eligible:
            result_rows.append({"n_elements": order, "status": "no_supported_benchmark_case"})
            continue
        count, _, row = sorted(eligible)[len(eligible) // 2]
        case = output / f"benchmark_case_{order}.json"
        keys = subsystems(row["chemical_system"])
        write_json(case, {"candidate": row, "completed": sorted(keys),
                          "entries": [entry for key in sorted(keys) for entry in hull.entries[key]]})
        metrics = {}
        print(f"Benchmark {order} elements, {count} phases", flush=True)
        for engine in ("linear_highs", "pymatgen_phase_diagram"):
            metrics[engine] = timed_worker(case, engine, timeout)
            result_rows.append(dict(n_elements=order, chemical_system=row["chemical_system"],
                                    structure_id=row["structure_id"], reference_entries=count,
                                    solver=engine, **metrics[engine]))
        lp = metrics["linear_highs"].get("energy_eV_per_atom")
        pd = metrics["pymatgen_phase_diagram"].get("energy_eV_per_atom")
        difference = abs(lp - pd) if lp is not None and pd is not None else None
        equivalence.append({
            "structure_id": row["structure_id"], "chemical_system": row["chemical_system"], "n_elements": order,
            "reference_pool": "bulk_same_pool_both_solvers",
            "linear_status": metrics["linear_highs"]["status"], "pymatgen_status": metrics["pymatgen_phase_diagram"]["status"],
            "linear_hull_eV_per_atom": lp, "pymatgen_hull_eV_per_atom": pd, "absolute_difference_eV_per_atom": difference,
            "linear_conservation_residual": metrics["linear_highs"].get("residual"),
            "pymatgen_conservation_residual": metrics["pymatgen_phase_diagram"].get("residual"),
            "equivalent": difference <= EQUIVALENCE_TOLERANCE if difference is not None else None,
        })
    cache = ReferenceCache(root / OUTPUT_DIR / CACHE_NAME)
    try:
        pilot_hull, _ = make_hull(cache, "a")
    finally:
        cache.close()
    old_rows = read_csv(root / OUTPUT_DIR / "pilot_hull_mode_a.csv")[1]
    for row in old_rows:
        if row["calculation_status"] != "ok":
            continue
        new = score_one(row, pilot_hull)
        old = float(row["reference_hull_energy_eV_per_atom"])
        value = new.get("reference_hull_energy_eV_per_atom")
        difference = abs(value - old) if value is not None else None
        equivalence.append({
            "structure_id": row["structure_id"], "chemical_system": row["chemical_system"], "n_elements": row["n_elements"],
            "reference_pool": "rest_pilot_same_pool_both_solvers",
            "linear_status": new["calculation_status"], "pymatgen_status": "ok_pilot_baseline",
            "linear_hull_eV_per_atom": value, "pymatgen_hull_eV_per_atom": old, "absolute_difference_eV_per_atom": difference,
            "linear_conservation_residual": new.get("composition_residual"),
            "pymatgen_conservation_residual": row["composition_residual"],
            "equivalent": difference <= EQUIVALENCE_TOLERANCE if difference is not None else None,
        })
    fields = ("n_elements", "chemical_system", "structure_id", "reference_entries", "solver", "status",
              "wall_seconds", "solve_seconds", "peak_rss_MiB", "energy_eV_per_atom", "residual", "error")
    write_stage_csv_atomic(output / "high_dimensional_hull_benchmark.csv", result_rows, fields)
    write_stage_csv_atomic(output / "hull_solver_equivalence.csv", equivalence, list(equivalence[0]))


def size_bin(size):
    return next(bucket for bucket in (8, 16, 32, 64, 128, 256, 512, float("inf")) if size <= bucket)


def benchmark_chgnet(root, per_bin=4):
    import psutil
    import torch
    from pymatgen.core import Structure

    output = root / STAGE_DIR
    protocol = frozen_protocol(root)
    runner = CHGNetRunner(device=protocol["device"], threads=protocol["threads"])
    if runner.protocol != protocol:
        raise ValueError("Benchmark runtime differs from the frozen pilot protocol")
    pilot_energies = cached_energies(root / OUTPUT_DIR / ENERGY_CACHE, protocol)
    run_cache = seeded_cache(root, RUN_ENERGY_NAME)
    current = cached_energies(run_cache, protocol)
    signature = hashlib.sha256(json_bytes(protocol)).hexdigest()
    index = geometry_index(root)
    reused = geometry_energy_index(index, current)
    usable = {key for key, status in reused.items() if "energy_eV_per_atom" in status}
    used = set(reused)
    size_by_geometry = {}
    samples = defaultdict(list)
    cache = ReferenceCache(output / FULL_CACHE)
    try:
        for entry in forward_rows(cache):
            n = len(entry["structure"]["sites"])
            bucket = size_bin(n)
            digest = index[entry["structure_sha256"]][0]
            size_by_geometry[digest] = bucket
            if len(samples[bucket]) < per_bin and digest not in used:
                used.add(digest)
                samples[bucket].append(entry)
    finally:
        cache.close()
    process = psutil.Process()
    rows = []
    for bucket, entries in sorted(samples.items()):
        for entry in entries:
            structure = Structure.from_dict(entry["structure"])
            begin = time.perf_counter()
            cpu_before = sum(process.cpu_times()[:2])
            result = {}
            try:
                result["energy_eV_per_atom"] = runner.predict(structure)
                result["status"] = "ok"
            except (ValueError, RuntimeError, AttributeError, SystemExit) as exc:
                result = {"status": "error", "error": str(exc)}
            seconds = time.perf_counter() - begin
            cpu = sum(process.cpu_times()[:2]) - cpu_before
            memory = process.memory_info()
            rows.append({
                "structure_sha256": entry["structure_sha256"], "material_id": entry["material_id"],
                "sites": len(structure), "size_bucket_upper_sites": str(bucket), "wall_seconds": seconds,
                "cpu_seconds": cpu, "process_cpu_percent": 100 * cpu / seconds,
                "peak_rss_MiB": getattr(memory, "peak_wset", memory.rss) / 2**20,
                "energy_eV_per_atom": result.get("energy_eV_per_atom"), "status": result["status"],
                "error": result.get("error"),
            })
            persisted = {key: result[key] for key in ("energy_eV_per_atom", "error") if key in result}
            persisted["seconds"] = seconds
            with closing(sqlite3.connect(run_cache)) as db, db:
                db.execute("INSERT OR IGNORE INTO predicted VALUES (?,?,?)",
                           (signature, entry["structure_sha256"], json_bytes(persisted).decode()))
    write_stage_csv_atomic(output / "chgnet_reference_benchmark.csv", rows, list(rows[0]))
    manifest = json.loads((output / PROVENANCE).read_bytes())
    inventory = Counter()
    for size, count in manifest["structure_size_sites_histogram"].items():
        inventory[str(size_bin(int(size)))] += count
    latest = geometry_energy_index(index, cached_energies(run_cache, protocol))
    cached = Counter(str(size_by_geometry[key]) for key, state in latest.items() if "energy_eV_per_atom" in state)
    bins = {}
    for bucket in sorted(samples):
        group = [row for row in rows if row["size_bucket_upper_sites"] == str(bucket)]
        seconds = sum(row["wall_seconds"] for row in group)
        bins[str(bucket)] = {"n": len(group), "errors": sum(row["status"] != "ok" for row in group),
                             "structures_per_second": len(group) / seconds,
                             "atoms_per_second": sum(row["sites"] for row in group) / seconds,
                             "median_seconds": statistics.median(row["wall_seconds"] for row in group),
                             "mean_cpu_percent": 100 * sum(row["cpu_seconds"] for row in group) / seconds,
                             "peak_rss_MiB": max(row["peak_rss_MiB"] for row in group)}
    remaining = inventory - cached
    estimate = sum(count * bins[bucket]["median_seconds"] for bucket, count in remaining.items() if bucket in bins)
    uncovered = sum(count for bucket, count in remaining.items() if bucket not in bins)
    write_json(output / "full_run_cost_estimate.json", {
        "hardware": {"logical_cores": psutil.cpu_count(), "available_ram_bytes": psutil.virtual_memory().available,
                     "torch_cuda_available": torch.cuda.is_available(), "protocol": protocol},
        "measured_size_bins": bins, "snapshot_size_bins": inventory,
        "snapshot_unique_structures": manifest["snapshot_unique_structures"],
        "already_cached_original_pilot": manifest["snapshot_unique_structures_already_evaluated"],
        "already_cached_total": sum(cached.values()),
        "cache_reuse_before_benchmark": len(usable),
        "cpu_wall_hours_remaining_median_projection": estimate / 3600,
        "projection_uncovered_structures": uncovered,
        "storage_bytes": {"source_parquet": manifest["object_bytes"], "reference_sqlite": manifest["cache_bytes"],
                          "pilot_energy_sqlite": (root / OUTPUT_DIR / ENERGY_CACHE).stat().st_size,
                          "estimated_full_energy_sqlite": round(
                              (root / OUTPUT_DIR / ENERGY_CACHE).stat().st_size / len(pilot_energies)
                              * manifest["snapshot_unique_structures"]
                          )},
        "qualification": "Small stratified cold timing sample. Excludes hull building, retry, IO and shared-machine load.",
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    h = sub.add_parser("hulls")
    h.add_argument("--timeout", type=float, default=20)
    c = sub.add_parser("chgnet")
    c.add_argument("--per-bin", type=int, default=4)
    w = sub.add_parser("worker")
    w.add_argument("path", type=Path)
    w.add_argument("engine")
    args = parser.parse_args()
    if args.command == "worker":
        worker(args.path, args.engine)
    elif args.command == "hulls":
        benchmark_hulls(Path("."), timeout=args.timeout)
    else:
        benchmark_chgnet(Path("."), per_bin=args.per_bin)


if __name__ == "__main__":
    main()

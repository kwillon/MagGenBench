"""Prepare and execute resumable, cache-backed thermodynamic benchmark stages."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from mvpipeline.enrichment.standardized import STANDARDIZED_MASTER_PATH, read_csv, sha256_file
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR, OUTPUT_NAME

from .chgnet_reference import ENERGY_CACHE, CHGNetRunner, infer_references
from .download import CACHE_NAME, write_json
from .full_snapshot import (FULL_CACHE, PROVENANCE, STAGE_DIR, VERSION, fetch_partition, json_entry_rows,
                            materialize, report_inventory)
from .hull import RESULT_FIELDS
from .linear_hull import LinearHull
from .pilot import CONFIG_NAME
from .references import ReferenceCache, json_bytes, subsystems

PILOT_ENERGY_NAME = "pilot_complete_chgnet_energies.sqlite"
RUN_ENERGY_NAME = "full_chgnet_energies.sqlite"
CACHE_ONLY_ENV = "MAGGENBENCH_REQUIRE_CACHE_REUSE"


def seeded_cache(root, filename, output=None):
    stage3 = root / STAGE_DIR
    destination = (output or stage3) / filename
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        source_path = stage3 / PILOT_ENERGY_NAME
        if filename != RUN_ENERGY_NAME or not source_path.exists():
            source_path = root / OUTPUT_DIR / ENERGY_CACHE
        if filename == RUN_ENERGY_NAME and destination.parent != stage3 and (stage3 / filename).exists():
            source_path = stage3 / filename
        with closing(sqlite3.connect(source_path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(destination.with_suffix(".partial.sqlite"))) as target:
                source.backup(target)
        destination.with_suffix(".partial.sqlite").replace(destination)
    return destination


def frozen_protocol(root):
    config = json.loads((root / OUTPUT_DIR / CONFIG_NAME).read_bytes())
    replays = config["candidate_replays"]
    if not replays or not all(row["matches"] for row in replays):
        raise RuntimeError("Pilot checkpoint replay evidence is missing or failed")
    return config["protocol"]


def cached_energies(path, protocol):
    signature = hashlib.sha256(json_bytes(protocol)).hexdigest()
    with closing(sqlite3.connect(path)) as db:
        return {digest: json.loads(payload) for digest, payload in db.execute(
            "SELECT structure_sha256,result FROM predicted WHERE signature=? ORDER BY structure_sha256", (signature,)
        )}


def geometry_index(root):
    output = root / STAGE_DIR
    path = output / "full_reference_structure_index.csv"
    manifest = json.loads((output / PROVENANCE).read_bytes())
    if sha256_file(path) != manifest["reference_structure_index_sha256"]:
        raise ValueError("Reference structure index SHA-256 mismatch")
    return {row["bulk_structure_sha256"]: (row["geometry_sha256"], json.loads(row["rest_energy_structure_hashes"]))
            for row in read_csv(path)[1]}


def geometry_energy_index(index, predictions):
    by_geometry = {}
    for payload, (geometry, aliases) in index.items():
        for key in (payload, *aliases):
            result = predictions.get(key)
            if result is None:
                continue
            prior = by_geometry.get(geometry, {})
            if "energy_eV_per_atom" in prior and "energy_eV_per_atom" in result:
                if not math.isclose(prior["energy_eV_per_atom"], result["energy_eV_per_atom"],
                                    rel_tol=0, abs_tol=2e-5):
                    raise ValueError(f"Conflicting CHGNet energies for identical geometry {geometry}")
            elif "energy_eV_per_atom" in result or not prior:
                by_geometry[geometry] = result
    return by_geometry


def forward_rows(cache, systems=None):
    for _, _, _, entry in json_entry_rows(cache.db, systems=systems):
        yield entry


def infer_scope(root, *, scope="full", batch_size=128, limit=None, output=None):
    protocol = frozen_protocol(root)
    runner = CHGNetRunner(device=protocol["device"], threads=protocol["threads"])
    if runner.protocol != protocol:
        raise RuntimeError("CHGNet geometry, checkpoint or runtime protocol differs from pilot")
    if scope == "pilot":
        systems = pilot_systems(root)
        path = seeded_cache(root, PILOT_ENERGY_NAME)
    else:
        systems = None
        path = seeded_cache(root, RUN_ENERGY_NAME, output)
    cache = ReferenceCache(root / STAGE_DIR / FULL_CACHE, read_only=output is not None)
    index = geometry_index(root)
    existing = cached_energies(path, protocol)
    seen = set(geometry_energy_index(index, existing))
    initial_reuse = len(seen)
    if os.environ.get(CACHE_ONLY_ENV) == "1":
        if scope != "full" or limit is not None or len(seen) != len({key for key, _ in index.values()}):
            cache.close()
            raise RuntimeError("Cache-only verification found pending reference geometries")
    batch = []
    attempted = 0
    errors = 0
    start = time.monotonic()
    try:
        for entry in forward_rows(cache, systems):
            payload = entry["structure_sha256"]
            digest = index[payload][0]
            if digest in seen:
                continue
            seen.add(digest)
            batch.append(entry)
            if len(batch) == batch_size or limit is not None and attempted + len(batch) == limit:
                result, _ = infer_references(path, protocol, batch, runner=runner)
                attempted += len(batch)
                errors += sum("error" in item for item in result.values())
                batch.clear()
                if limit is not None and attempted >= limit:
                    break
                if attempted % (batch_size * 8) == 0:
                    print(f"{scope} reference cache: {attempted} new attempts, {errors} errors", flush=True)
        if batch:
            result, _ = infer_references(path, protocol, batch, runner=runner)
            attempted += len(batch)
            errors += sum("error" in item for item in result.values())
    finally:
        cache.close()
    wall = time.monotonic() - start
    print(f"{scope} references: {attempted} new, {initial_reuse} reused, {errors} errors, {wall:.2f} seconds", flush=True)
    if scope == "full" and output is not None:
        final = geometry_energy_index(index, cached_energies(path, protocol))
        attempts = output / "reference_inference_runs.jsonl"
        current = {"geometry_count": len(set(geometry for geometry, _ in index.values())),
                   "attempted_total": len(final), "successful_total": sum("energy_eV_per_atom" in row for row in final.values()),
                   "failed_total": sum("error" in row for row in final.values()), "reused_this_run": initial_reuse,
                   "new_attempts": attempted, "new_errors": errors, "wall_seconds_this_run": wall, "protocol": protocol}
        with attempts.open("ab") as handle:
            handle.write(json_bytes(current))
        current["runs"] = [json.loads(line) for line in attempts.read_bytes().splitlines()]
        write_json(output / "full_reference_inference_summary.json", current)


def pilot_systems(root):
    return set().union(*(subsystems(row["chemical_system"]) for row in
                         read_csv(root / OUTPUT_DIR / "pilot_candidates.csv")[1]))


def make_hull(cache, mode, predictions=None, *, hull_class=LinearHull, systems=None):
    completed = cache.completed(VERSION)
    if systems is not None:
        completed &= systems
    unavailable = set()
    counts = Counter()

    def phases():
        for system, _, _, entry in json_entry_rows(cache.db, systems=systems):
            if mode == "a":
                if not entry["mp_selected_energy"]:
                    counts["unselected_mp_energy"] += 1
                    continue
                total = entry["corrected_energy_total_eV"]
            else:
                prediction = predictions.get(entry["structure_sha256"], {})
                if "energy_eV_per_atom" not in prediction:
                    unavailable.add(system)
                    counts["reference_inference_failed" if prediction else "reference_not_evaluated"] += 1
                    continue
                total = prediction["energy_eV_per_atom"] * sum(entry["composition"].values())
            counts["eligible_reference_entries"] += 1
            yield {key: entry[key] for key in ("material_id", "entry_id", "chemical_system", "composition")} | {
                "hull_energy_total_eV": total,
            }

    hull = hull_class(phases(), completed)
    hull.completed_systems -= unavailable
    return hull, counts


def candidate_rows(root):
    source = {row["structure_id"]: row for row in read_csv(root / STANDARDIZED_MASTER_PATH)[1]}
    for physical in read_csv(root / OUTPUT_DIR / OUTPUT_NAME)[1]:
        raw = source[physical["structure_id"]]
        yield {key: physical[key] for key in (
            "structure_id", "analysis_cohort", "analysis_family", "analysis_state", "chemical_system",
            "cell_composition", "cif_sha256", "geometry",
        )} | {
            "chgnet_energy_eV_per_atom": raw["energy_total_energy_eV_per_atom"],
            "chgnet_energy_total_eV": raw["energy_total_energy_eV"],
            "chgnet_error": raw["energy_error_message"],
        }


def score_one(row, hull, *, approximate=False):
    if not row["cell_composition"]:
        return {"calculation_status": "unsupported_composition", "solver_status": "not_run",
                "reference_coverage": "not_evaluated"}
    try:
        result = hull.evaluate(
            row["cell_composition"],
            float(row["chgnet_energy_eV_per_atom"]) if row["chgnet_energy_eV_per_atom"] else None,
            supplied_total=float(row["chgnet_energy_total_eV"]) if row["chgnet_energy_total_eV"] else None,
            allow_incomplete=approximate,
        )
    except ValueError as exc:
        return {"calculation_status": "unsupported_composition", "solver_status": "not_run",
                "error_message": str(exc), "reference_coverage": "not_evaluated"}
    if not row["chgnet_energy_eV_per_atom"]:
        result["error_message"] = row["chgnet_error"]
    return result


def full_hull(root, mode, output=None):
    stage3 = root / STAGE_DIR
    use_approximate = output is not None and mode == "b"
    output = output or stage3
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((stage3 / PROVENANCE).read_bytes())
    predictions = None
    if mode == "b":
        index = geometry_index(root)
        raw_predictions = cached_energies(seeded_cache(root, RUN_ENERGY_NAME, output), frozen_protocol(root))
        by_geometry = geometry_energy_index(index, raw_predictions)
        predictions = {payload: by_geometry[geometry] for payload, (geometry, _) in index.items()
                       if geometry in by_geometry}
    # Bind rows to the exact source snapshot, candidate CSV and energy cache contents.
    signature = hashlib.sha256(json_bytes({
        "mode": mode, "snapshot": manifest["snapshot_payload_sha256"],
        "coverage": sha256_file(stage3 / "full_reference_inventory.csv"),
        "candidate_geometry": sha256_file(root / OUTPUT_DIR / OUTPUT_NAME),
        "candidate_energies": sha256_file(root / STANDARDIZED_MASTER_PATH),
        "energies": predictions, "solver": "composition_lp_highs_v1", "approximate": use_approximate,
    })).hexdigest()
    candidates = list(candidate_rows(root))
    checkpoint = sqlite3.connect(output / "full_hull_results.sqlite")
    checkpoint.execute("CREATE TABLE IF NOT EXISTS results (signature TEXT, uid TEXT, payload TEXT, "
                       "PRIMARY KEY(signature,uid))")
    results = {uid: json.loads(payload) for uid, payload in checkpoint.execute(
        "SELECT uid,payload FROM results WHERE signature=?", (signature,)
    )}
    pending = [row for row in candidates if row["structure_id"] not in results]
    if pending and os.environ.get(CACHE_ONLY_ENV) == "1":
        checkpoint.close()
        raise RuntimeError(f"Cache-only verification found {len(pending)} pending Mode {mode} hulls")
    if pending:
        cache = ReferenceCache(stage3 / FULL_CACHE, read_only=output != stage3)
        try:
            hull, _ = make_hull(cache, mode, predictions)
        finally:
            cache.close()
        for start in range(0, len(pending), 128):
            batch = {row["structure_id"]: score_one(row, hull, approximate=use_approximate)
                     for row in pending[start:start + 128]}
            with checkpoint:
                checkpoint.executemany("INSERT OR IGNORE INTO results VALUES (?,?,?)",
                                       ((signature, uid, json_bytes(answer).decode()) for uid, answer in batch.items()))
            results.update(batch)
            if (start + len(batch)) % 1024 == 0:
                print(f"Mode {mode} hull checkpoint: {start + len(batch)}/{len(pending)}", flush=True)
    checkpoint.close()
    fields = list(candidates[0]) + list(RESULT_FIELDS) + ["solver_status", "result_signature"]
    write_stage_csv_atomic(output / f"full_hull_mode_{mode}.csv",
                           (dict(row, **results[row["structure_id"]], result_signature=signature)
                            for row in candidates), fields)
    print(f"Mode {mode}: {len(candidates)} rows, {len(pending)} new hull evaluations", flush=True)


def combined(root, output=None):
    stage4 = output is not None
    output = output or root / STAGE_DIR
    physical = read_csv(root / OUTPUT_DIR / OUTPUT_NAME)[1]
    modes = {}
    for mode in ("a", "b"):
        mode_rows = read_csv(output / f"full_hull_mode_{mode}.csv")[1]
        modes[mode] = {row["structure_id"]: row for row in mode_rows}
        if len(modes[mode]) != len(mode_rows):
            raise ValueError(f"Duplicate candidate IDs in Mode {mode}")
    ids = {row["structure_id"] for row in physical}
    if any(set(index) != ids for index in modes.values()) or len(ids) != len(physical):
        raise ValueError("Full evaluation and magnetization population IDs differ")
    rows = [dict(row, **{f"mode_{mode}_{key}": index[row["structure_id"]][key]
                         for mode, index in modes.items() for key in (*RESULT_FIELDS, "solver_status")})
            for row in physical]
    if stage4:
        from .stage4_validation import enrich_combined

        rows = enrich_combined(root, rows)
    name = "physical_properties_full.csv" if stage4 else "full_physical_evaluation.csv"
    write_stage_csv_atomic(output / name, rows, list(rows[0]))


def validation_report(root, output=None):
    stage4 = output is not None
    output = output or root / STAGE_DIR
    counts = Counter()
    maximum = Counter()
    for mode in ("a", "b"):
        for row in read_csv(output / f"full_hull_mode_{mode}.csv")[1]:
            status = row["calculation_status"]
            counts[(mode, row["analysis_cohort"], status, row["reference_coverage"])] += 1
            if row["composition_residual"]:
                value = float(row["composition_residual"])
                if not math.isfinite(value):
                    raise ValueError("Invalid hull conservation residual")
                maximum[mode] = max(maximum[mode], value)
    rows = [{"mode": mode, "cohort": cohort, "status": status, "coverage": coverage, "n": n,
             "maximum_residual_for_mode": maximum[mode]}
            for (mode, cohort, status, coverage), n in sorted(counts.items())]
    write_stage_csv_atomic(output / "full_coverage_validation.csv", rows, list(rows[0]))
    if stage4:
        from .stage4_validation import validate_stage4

        validate_stage4(root, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--output-dir", type=Path, help="Separate full-run destination using the frozen Stage 3 inputs")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("snapshot")
    infer = sub.add_parser("infer")
    infer.add_argument("--scope", choices=("pilot", "full"), default="full")
    infer.add_argument("--batch-size", type=int, default=128)
    infer.add_argument("--limit", type=int)
    sub.add_parser("hull-a")
    sub.add_parser("hull-b")
    sub.add_parser("combine")
    sub.add_parser("validate")
    args = parser.parse_args()
    root = args.repo_root
    output = args.output_dir
    if output is not None and output.resolve() == (root / STAGE_DIR).resolve():
        parser.error("--output-dir must differ from the frozen Stage 3 directory")
    if args.command == "snapshot":
        if output is None:
            path, logs = fetch_partition(root / STAGE_DIR)
            report = report_inventory(root, materialize(root, path, logs))
        else:
            from .stage4_snapshot import verify_snapshot

            report = verify_snapshot(root, output)
        print(f"{report['completed_systems']} completed systems, {report['snapshot_entries']} entries")
    elif args.command == "infer":
        if args.batch_size < 1 or args.limit is not None and args.limit < 1:
            parser.error("limits and batch size must be positive")
        infer_scope(root, scope=args.scope, batch_size=args.batch_size, limit=args.limit, output=output)
    elif args.command in {"hull-a", "hull-b"}:
        full_hull(root, args.command[-1], output)
    elif args.command == "combine":
        combined(root, output)
    else:
        validation_report(root, output)


if __name__ == "__main__":
    main()

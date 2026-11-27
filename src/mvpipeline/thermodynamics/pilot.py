"""Run the frozen MP and CHGNet hull pilot from a local reference snapshot."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median

from mvpipeline.enrichment.standardized import read_csv, sha256_file
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR

from .chgnet_reference import (
    ENERGY_CACHE, REPLAY_TOLERANCE, CHGNetRunner, choose_references, infer_references, replay_candidates,
)
from .download import CACHE_NAME, REFERENCE_MANIFEST, snapshot_checksum, write_json
from .hull import RESULT_FIELDS, FixedHull
from .pilot_inputs import MANIFEST, inventory
from .references import ReferenceCache, json_bytes, subsystems

CONFIG_NAME = "chgnet_pilot_protocol.json"
MAX_HULL_ELEMENTS = 6
THRESHOLDS = (25, 50, 100)


def score(candidates, hull, *, approximate=False, gate=True):
    results = []
    for candidate in candidates:
        energy = candidate["chgnet_energy_eV_per_atom"]
        if int(candidate["n_elements"]) > MAX_HULL_ELEMENTS:
            keys = subsystems(candidate["chemical_system"])
            result = {
                "calculation_status": "pilot_complexity_limit", "reference_coverage": "not_evaluated",
                "requested_subsystems": len(keys), "retrieved_subsystems": len(keys & hull.completed_systems),
                "reference_entries": sum(len(hull.entries[key]) for key in keys),
                "error_message": f"Pilot hull limit is {MAX_HULL_ELEMENTS} elements",
            }
        elif not gate and energy:
            result = {"calculation_status": "checkpoint_unverified", "reference_coverage": "not_evaluated"}
        else:
            result = hull.evaluate(
                candidate["cell_composition"], float(energy) if energy else None,
                supplied_total=float(candidate["chgnet_energy_total_eV"]) if energy else None,
                allow_incomplete=approximate,
            )
        if not energy:
            result["error_message"] = candidate["chgnet_error"]
        results.append(dict(candidate, **result))
    return results


def reference_hulls(entries, metadata, predictions):
    mode_a = FixedHull(
        (dict(entry, hull_energy_total_eV=entry["corrected_energy_total_eV"])
         for entry in entries if entry["mp_selected_energy"]), metadata,
    )
    b_entries = []
    missed = set()
    for entry in entries:
        prediction = predictions.get(entry["structure_sha256"], {})
        if "energy_eV_per_atom" not in prediction:
            missed.add(entry["chemical_system"])
            continue
        b_entries.append(dict(entry, hull_energy_total_eV=prediction["energy_eV_per_atom"] *
                              sum(entry["composition"].values())))
    mode_b = FixedHull(b_entries, set(metadata) - missed)
    missed_stable = {
        entry["chemical_system"] for entry in entries if entry["mp_stable"]
        and "energy_eV_per_atom" not in predictions.get(entry["structure_sha256"], {})
    }
    stable_b = FixedHull((entry for entry in b_entries if entry["mp_stable"]), set(metadata) - missed_stable)
    return mode_a, mode_b, stable_b


def comparison(a_rows, b_rows, stable_rows):
    for a, b, stable in zip(a_rows, b_rows, stable_rows, strict=True):
        a_value, b_value = a.get("signed_hull_distance_eV_per_atom"), b.get("signed_hull_distance_eV_per_atom")
        stable_value = stable.get("signed_hull_distance_eV_per_atom")
        record = {
            **{key: a[key] for key in ("structure_id", "analysis_cohort", "pilot_subset", "chemical_system")},
            "status_a": a["calculation_status"], "status_b": b["calculation_status"],
            "coverage_a": a["reference_coverage"], "coverage_b": b["reference_coverage"],
            "signed_a_eV_per_atom": a_value, "signed_b_eV_per_atom": b_value,
            "b_minus_a_eV_per_atom": None, "decomposition_same_material_ids": None,
            "decomposition_max_coefficient_difference": None,
            "status_b_mp_stable_only": stable["calculation_status"],
            "signed_b_mp_stable_only_eV_per_atom": stable_value,
            "signed_b_minus_mp_stable_only_eV_per_atom": (
                b_value - stable_value if b_value is not None and stable_value is not None else None
            ),
            **{f"agreement_{threshold}_meV_per_atom": None for threshold in THRESHOLDS},
        }
        if a_value is not None and b_value is not None:
            record["b_minus_a_eV_per_atom"] = b_value - a_value
            a_weights = decomposition_weights(a)
            b_weights = decomposition_weights(b)
            record["decomposition_same_material_ids"] = a_weights.keys() == b_weights.keys()
            record["decomposition_max_coefficient_difference"] = max(
                abs(a_weights.get(mid, 0) - b_weights.get(mid, 0)) for mid in a_weights.keys() | b_weights.keys()
            )
            for threshold in THRESHOLDS:
                record[f"agreement_{threshold}_meV_per_atom"] = (
                    (max(a_value, 0) < threshold / 1000) == (max(b_value, 0) < threshold / 1000)
                )
        yield record


def decomposition_weights(row):
    weights = defaultdict(float)
    for phase, coefficient in zip(json.loads(row["reference_phase_ids"]), json.loads(row["decomposition_coefficients"])):
        weights[phase["material_id"]] += coefficient
    return weights


def summary(rows):
    from scipy.stats import spearmanr

    paired = [row for row in rows if row["b_minus_a_eV_per_atom"] is not None]
    a_values = [row["signed_a_eV_per_atom"] for row in paired]
    b_values = [row["signed_b_eV_per_atom"] for row in paired]
    differences = [row["b_minus_a_eV_per_atom"] for row in paired]
    stable_sensitivity = [
        row["signed_b_minus_mp_stable_only_eV_per_atom"] for row in paired
        if row["signed_b_minus_mp_stable_only_eV_per_atom"] is not None
    ]
    result = {
        "rows": len(rows), "paired": len(paired), "paired_complete": sum(row["status_b"] == "ok" for row in paired),
        "a_status": Counter(row["status_a"] for row in rows), "b_status": Counter(row["status_b"] for row in rows),
    }
    if paired:
        result.update({
            "mae_eV_per_atom": mean(map(abs, differences)), "median_absolute_eV_per_atom": median(map(abs, differences)),
            "mean_signed_b_minus_a_eV_per_atom": mean(differences),
            "spearman": float(spearmanr(a_values, b_values).statistic) if len(set(a_values)) > 1 and len(set(b_values)) > 1 else None,
            "negative_percent_a": 100 * mean(value < 0 for value in a_values),
            "negative_percent_b": 100 * mean(value < 0 for value in b_values),
            "decomposition_material_set_agreement": mean(row["decomposition_same_material_ids"] for row in paired),
            "threshold_agreement": {
                threshold: mean(row[f"agreement_{threshold}_meV_per_atom"] for row in paired) for threshold in THRESHOLDS
            },
            "stable_only_sensitivity_pairs": len(stable_sensitivity),
            "stable_only_sensitivity_median_absolute_eV_per_atom": (
                median(map(abs, stable_sensitivity)) if stable_sensitivity else None
            ),
        })
    return result


def reference_checks(entries, predictions, hull):
    selected = [entry for entry in entries if entry["mp_selected_energy"]]
    stable = {}
    for entry in selected:
        system = entry["chemical_system"]
        if entry["mp_stable"] and system.count("-") < 3:
            stable.setdefault(system, entry)
    controls = []
    for system in sorted(stable, key=lambda key: (key.count("-"), key)):
        entry = stable[system]
        result = hull.evaluate(
            entry["composition"], entry["corrected_energy_total_eV"] / sum(entry["composition"].values())
        )
        controls.append({"chemical_system": system, "material_id": entry["material_id"],
                         "status": result["calculation_status"], "value_eV_per_atom": result.get("signed_hull_distance_eV_per_atom")})
    paired = []
    for entry in selected:
        predicted = predictions.get(entry["structure_sha256"], {})
        if "energy_eV_per_atom" in predicted:
            mp_energy = entry["corrected_energy_total_eV"] / sum(entry["composition"].values())
            paired.append({
                "material_id": entry["material_id"], "entry_id": entry["entry_id"],
                "chemical_system": entry["chemical_system"], "run_type": entry["run_type"],
                "mp_energy_eV_per_atom": mp_energy, "chgnet_energy_eV_per_atom": predicted["energy_eV_per_atom"],
                "chgnet_minus_mp_eV_per_atom": predicted["energy_eV_per_atom"] - mp_energy,
            })
    return controls, paired


def run(root, *, infer=False, limit=600, site_limit=80, threads=2):
    output = root / OUTPUT_DIR
    reference = json.loads((output / REFERENCE_MANIFEST).read_bytes())
    candidates = read_csv(output / MANIFEST)[1]
    if sha256_file(output / MANIFEST) != reference["pilot_manifest_sha256"]:
        raise RuntimeError("Frozen pilot manifest SHA-256 mismatch")
    _, systems, required = inventory(candidates)
    cache = ReferenceCache(output / CACHE_NAME)
    try:
        metadata, entries = cache.export(reference["database_version"], required)
    finally:
        cache.close()
    if snapshot_checksum(metadata, entries) != reference["snapshot_sha256"]:
        raise RuntimeError("Frozen reference snapshot SHA-256 mismatch")

    config_path = output / CONFIG_NAME
    runner = CHGNetRunner(threads=threads) if infer else None
    if config_path.exists():
        config = json.loads(config_path.read_bytes())
        if runner is not None and runner.protocol != config["protocol"]:
            raise RuntimeError("CHGNet runtime differs from the frozen pilot protocol")
        limit, site_limit = config["reference_limit"], config["site_limit"]
    elif runner is not None:
        config = {"protocol": runner.protocol, "reference_limit": limit, "site_limit": site_limit,
                  "candidate_replays": replay_candidates(runner, candidates, root)}
        write_json(config_path, config)
    else:
        config = {"protocol": None, "candidate_replays": []}
    selected = choose_references(entries, candidates, limit=limit, site_limit=site_limit)
    predictions, timing = infer_references(output / ENERGY_CACHE, config["protocol"], selected, runner=runner)
    replays = config["candidate_replays"]
    gate = bool(replays) and all(row["matches"] for row in replays)
    a, b, stable = reference_hulls(entries, metadata, predictions)
    start = time.monotonic()
    a_rows = score(candidates, a, gate=gate)
    b_rows = score(candidates, b, approximate=True, gate=gate)
    stable_rows = score(candidates, stable, approximate=True, gate=gate)
    hull_seconds = time.monotonic() - start
    result_fields = (*candidates[0], *RESULT_FIELDS)
    write_stage_csv_atomic(output / "pilot_hull_mode_a.csv", a_rows, result_fields)
    write_stage_csv_atomic(output / "pilot_hull_mode_b.csv", b_rows, result_fields)
    compared = list(comparison(a_rows, b_rows, stable_rows))
    write_stage_csv_atomic(output / "pilot_comparison.csv", compared, list(compared[0]))

    coverage = []
    required_by = Counter(subsystem for system in systems for subsystem in subsystems(system))
    for system in sorted(required, key=lambda key: (key.count("-"), key)):
        coverage.append({
            "chemical_system": system, "candidate_system": system in systems,
            "requested_by_n_candidate_systems": required_by[system],
            "mp_query_complete": system in metadata, "mp_documents": metadata.get(system, (None, None, None))[2],
            "mode_a_reference_entries": len(a.entries[system]), "mode_b_reference_entries": len(b.entries[system]),
            "mode_b_complete": system in b.completed_systems,
        })
    write_stage_csv_atomic(output / "reference_coverage.csv", coverage, list(coverage[0]))
    controls, matched_energies = reference_checks(entries, predictions, a)
    if matched_energies:
        write_stage_csv_atomic(output / "paired_mp_chgnet_energies.csv", matched_energies, list(matched_energies[0]))
    main = [row for row in compared if row["pilot_subset"] == "main"]
    grouped = {cohort: summary([row for row in main if row["analysis_cohort"] == cohort])
               for cohort in sorted({row["analysis_cohort"] for row in main})}
    stats = {
        "main": summary(main), "complete_only": summary([row for row in main if row["status_b"] == "ok"]),
        "diagnostic": summary([row for row in compared if row["pilot_subset"] == "diagnostic"]),
        "cohorts": grouped, "mp_stable_controls": controls, "candidate_checkpoint_gate_passed": gate,
        "candidate_replay_tolerance_eV_per_atom": REPLAY_TOLERANCE, "candidate_replays": replays,
        "reference_prediction_errors": {
            digest: row["error"] for digest, row in predictions.items() if "error" in row
        },
        "model_protocol": config["protocol"],
        "mode_b_energy_snapshot_sha256": hashlib.sha256(json_bytes({
            digest: {key: value for key, value in row.items() if key != "seconds"}
            for digest, row in predictions.items()
        })).hexdigest(),
        "library_versions": {name: version(name) for name in ("pymatgen", "pymatgen-core", "numpy", "scipy", "requests")},
    }
    write_json(output / "pilot_statistics.json", stats)
    cost_path = output / "computational_cost_estimate.json"
    if not cost_path.exists() or timing["new_inferences"]:
        inference_sum = sum(row["seconds"] for row in predictions.values())
        write_json(cost_path, {
            "pilot": {
                "mp_requests": reference["requests"], "mp_retrieval_seconds": reference["retrieval_seconds"],
                "mp_entries": len(entries), "mp_unique_structures": reference["unique_structure_hashes"],
                "planned_chgnet_structures": len(selected), "cached_chgnet_attempts": len(predictions),
                "successful_chgnet_predictions": sum("energy_eV_per_atom" in row for row in predictions.values()),
                "sum_inference_seconds": inference_sum, "hull_scoring_seconds": hull_seconds, **timing,
            },
            "full_job": {
                "required_exact_subsystems": 38413, "candidate_systems": 5489,
                "unique_reference_structures": None,
                "illustrative_reference_inference_hours": {
                    str(count): count * (inference_sum / len(predictions)) / 3600
                    for count in (10000, 50000, 100000) if predictions
                },
                "scope": "Inference-only scenarios at pilot average runtime, before IO and high-order hulls",
            },
        })
    print(f"Mode A {dict(Counter(row['calculation_status'] for row in a_rows))}", flush=True)
    print(f"Mode B {dict(Counter(row['calculation_status'] for row in b_rows))}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--infer", action="store_true")
    parser.add_argument("--reference-limit", type=int, default=600)
    parser.add_argument("--site-limit", type=int, default=80)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    if min(args.reference_limit, args.site_limit, args.threads) < 1:
        parser.error("limits and threads must be positive")
    run(args.repo_root, infer=args.infer, limit=args.reference_limit, site_limit=args.site_limit, threads=args.threads)


if __name__ == "__main__":
    main()

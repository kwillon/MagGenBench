"""Separate reference evaluator and pool-size effects on fixed pilot candidates."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from mvpipeline.enrichment.standardized import read_csv
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR

from .chgnet_reference import ENERGY_CACHE
from .download import CACHE_NAME, write_json
from .full_run import (PILOT_ENERGY_NAME, cached_energies, frozen_protocol, geometry_energy_index,
                       geometry_index, make_hull, pilot_systems, score_one)
from .full_snapshot import FULL_CACHE, PROVENANCE, STAGE_DIR
from .references import ReferenceCache

SEED = 1984
THRESHOLDS = (25, 50, 100)
METRICS = ("mae", "mean_signed", "spearman", *[f"agreement_{t}_meV" for t in THRESHOLDS])


def clustered_summary(pairs, *, resamples=1000, seed=SEED):
    import numpy as np
    from scipy.stats import spearmanr

    if not pairs:
        return {"n": 0, "chemical_systems": 0}
    systems = defaultdict(list)
    for index, (system, left, right) in enumerate(pairs):
        systems[system].append(index)
    groups = list(systems.values())
    values = np.asarray([(a, b) for _, a, b in pairs])
    rng = np.random.default_rng(seed)

    def metrics(array):
        x, y = array.T
        difference = y - x
        rank = (spearmanr(x, y).statistic if len(set(x)) > 1 and len(set(y)) > 1 else float("nan"))
        return [abs(difference).mean(), difference.mean(), rank, *(
            ((np.maximum(x, 0) < t / 1000) == (np.maximum(y, 0) < t / 1000)).mean()
            for t in THRESHOLDS
        )]

    estimates = metrics(values)
    boot = []
    if len(groups) >= 2:
        for _ in range(resamples):
            picked = rng.integers(0, len(groups), size=len(groups))
            indices = [i for group in picked for i in groups[group]]
            boot.append(metrics(values[indices]))
    distributions = np.asarray(boot).T if boot else [()] * len(METRICS)
    summary = {"n": len(pairs), "chemical_systems": len(groups), "resamples": resamples, "seed": seed}
    for label, estimate, distribution in zip(METRICS, estimates, distributions, strict=True):
        valid = [value for value in distribution if np.isfinite(value)]
        summary[label] = {"estimate": float(estimate) if np.isfinite(estimate) else None,
                          "cluster_95_ci": np.percentile(valid, [2.5, 97.5]).tolist() if valid else None}
    return summary


def run(root):
    output = root / STAGE_DIR
    protocol = frozen_protocol(root)
    old_energy = cached_energies(root / OUTPUT_DIR / ENERGY_CACHE, protocol)
    new_energy = cached_energies(output / PILOT_ENERGY_NAME, protocol)
    if any(new_energy.get(key) != value for key, value in old_energy.items()):
        raise ValueError("Original pilot reference energies changed in the comparison cache")
    manifest = json.loads((output / PROVENANCE).read_bytes())
    if manifest["rest_overlap"]["differing_entries"] or manifest["rest_overlap"]["pilot_entries_absent"]:
        raise ValueError("Original approximate pool is not a validated subset of the bulk snapshot")
    index = geometry_index(root)
    by_geometry = geometry_energy_index(index, new_energy)
    bulk_predictions = {payload: by_geometry[geometry] for payload, (geometry, _) in index.items()
                        if geometry in by_geometry}
    cache = ReferenceCache(output / FULL_CACHE)
    try:
        systems = pilot_systems(root)
        a, _ = make_hull(cache, "a", systems=systems)
        complete_b, b_counts = make_hull(cache, "b", bulk_predictions, systems=systems)
    finally:
        cache.close()
    cache = ReferenceCache(root / OUTPUT_DIR / CACHE_NAME)
    try:
        approx_b, _ = make_hull(cache, "b", old_energy)
    finally:
        cache.close()
    output_rows = []
    comparisons = defaultdict(list)
    violations = []
    for candidate in read_csv(root / OUTPUT_DIR / "pilot_candidates.csv")[1]:
        a_result = score_one(candidate, a)
        full_result = score_one(candidate, complete_b)
        approx_result = score_one(candidate, approx_b, approximate=True)
        values = [result.get("signed_hull_distance_eV_per_atom") for result in (a_result, full_result, approx_result)]
        hull_a, hull_b, hull_original = (result.get("reference_hull_energy_eV_per_atom")
                                        for result in (a_result, full_result, approx_result))
        a_value, b_value, original_value = values
        evaluator = b_value - a_value if a_value is not None and b_value is not None else None
        pool = b_value - original_value if original_value is not None and b_value is not None else None
        if pool is not None and hull_b > hull_original + 1e-8:
            violations.append(candidate["structure_id"])
        system = candidate["chemical_system"]
        if candidate["pilot_subset"] == "main":
            if evaluator is not None:
                comparisons["evaluator_complete_B_minus_A"].append((system, a_value, b_value))
            if pool is not None:
                comparisons["pool_complete_B_minus_original_B"].append((system, original_value, b_value))
        output_rows.append({
            **{key: candidate[key] for key in ("structure_id", "analysis_cohort", "pilot_subset", "chemical_system",
                                                "cell_composition", "cif_sha256")},
            "status_a_complete": a_result["calculation_status"],
            "status_b_complete": full_result["calculation_status"],
            "status_b_original": approx_result["calculation_status"],
            "hull_energy_a_complete_eV_per_atom": hull_a, "hull_energy_b_complete_eV_per_atom": hull_b,
            "hull_energy_b_original_eV_per_atom": hull_original,
            "signed_a_complete_eV_per_atom": a_value, "signed_b_complete_eV_per_atom": b_value,
            "signed_b_original_eV_per_atom": original_value, "evaluator_delta_signed_eV_per_atom": evaluator,
            "pool_delta_signed_eV_per_atom": pool,
            "monotonic_hull_energy": hull_b <= hull_original + 1e-8 if pool is not None else None,
        })
    write_stage_csv_atomic(output / "complete_vs_approximate_hull.csv", output_rows, list(output_rows[0]))
    write_json(output / "complete_vs_approximate_statistics.json", {
        "comparison": {label: clustered_summary(comparisons[label]) for label in (
            "evaluator_complete_B_minus_A", "pool_complete_B_minus_original_B",
        )},
        "complete_reference_energy_counts": b_counts,
        "monotonicity_violations": violations, "pilot_reference_cache_entries": len(new_energy),
        "original_reference_cache_entries": len(old_energy),
        "confidence_interval": "95% percentile bootstrap of chemical systems, sampling entire within-system clusters",
    })
    if violations:
        raise ValueError(f"Reference-pool monotonicity violations: {violations}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    run(parser.parse_args().repo_root)

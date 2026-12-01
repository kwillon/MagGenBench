"""Cohort summaries and denominator-aware scientific analysis of Stage 4."""

from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict
from pathlib import Path

from mvpipeline.enrichment.standardized import STANDARDIZED_COHORTS, read_csv, sha256_file
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR

from .download import write_json
from .references import subsystems
from .stage4_validation import unique_index

THRESHOLDS = (25, 50, 100)
JOINT_THRESHOLDS = (0, *THRESHOLDS)
POLARIZATION_THRESHOLDS = (0.1, 0.5, 1.0, 1.5)
# Complete Mode B release screens: meV/atom, T, and strict polarization.
RELEASE_SCREENS = {"primary": (100, 0.5, False), "strict": (25, 1.5, True)}
VARIANTS = {"signed": "", "magnitude": "_magnitude", "clipped": "_clip_at_zero"}
MAGNETIC_COLUMNS = {
    "dxmag_moment_muB_per_formula_unit": "magnetism_predicted_moment_value",
    "volumetric_magnetization_kA_m": "predicted_volumetric_magnetization_kA_m",
    "mass_magnetization_A_m2_kg": "predicted_mass_magnetization_A_m2_kg",
    "polarization_T": "predicted_magnetic_polarization_T",
}
BITOL = 1e-9


def number(value):
    return float(value) if value not in ("", None) else None


def quantiles(values):
    import numpy as np

    if not values:
        return {}
    data = np.asarray(values)
    q05, q25, q50, q75, q95 = np.percentile(data, [5, 25, 50, 75, 95])
    return {"median": float(q50), "q25": float(q25), "q75": float(q75), "iqr": float(q75 - q25),
            "mean": float(data.mean()), "std": float(data.std(ddof=1)) if len(data) > 1 else None,
            "p05": float(q05), "p95": float(q95)}


def generation_budgets(root, rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["analysis_cohort"]].append(row)
    facts = []
    for cohort in STANDARDIZED_COHORTS:
        key = cohort.key
        if key.startswith("crysjepa_"):
            path = Path(f"tables/03_features/{key}_with_classes.csv")
        elif key.endswith("_finetuned"):
            path = Path(f"tables/03_features/phase5b_{key}_with_classes.csv")
        else:
            path = Path("tables/03_features/master_structures_with_classes.csv")
        source = [row for row in read_csv(root / path)[1] if row["model_name"].strip() == cohort.model_name]
        ids = {row["sample_uid"].strip() for row in source}
        passed = {row["sample_uid"].strip() for row in source if row["status"].strip() == "validated"}
        derived = {row["sample_uid"].strip() for row in grouped[key]}
        if not source or "" in ids or len(ids) != len(source) or passed != derived:
            raise ValueError(f"Canonical generated manifest IDs differ for {key}")
        facts.append({"analysis_cohort": key, "generator": cohort.analysis_family,
                      "manifest": path.as_posix(), "manifest_sha256": sha256_file(root / path),
                      "generated_candidates": len(ids), "qc_candidates": len(passed)})
    return facts


def hull_value(row, mode, convention="screening"):
    return number(row[f"mode_{mode}_{convention}_hull_distance_eV_per_atom"])


def is_complete(row, mode):
    return row[f"mode_{mode}_calculation_status"] == "ok"


def screening_passes(value, threshold_meV):
    """Keep the zero grid row robust to sub-nano-eV solver roundoff."""
    return value <= threshold_meV / 1000 + BITOL


def joint_counts(rows, mode, variant, negative_policy, threshold_meV, threshold_T):
    """QC-qualified bounds use complete scores plus unknowns that could still pass."""
    pol_key = MAGNETIC_COLUMNS["polarization_T"] + VARIANTS[variant]
    qualified = unknown = valid = excluded_negative = 0
    for row in rows:
        polarization = number(row[pol_key])
        complete = is_complete(row, mode) and polarization is not None
        signed = hull_value(row, mode, "signed")
        screen = hull_value(row, mode)
        valid += complete
        if complete and negative_policy == "exclude" and signed < 0:
            excluded_negative += 1
            continue
        if complete:
            qualified += screening_passes(screen, threshold_meV) and polarization >= threshold_T
        elif polarization is None or polarization >= threshold_T:
            # Adding missing competing phases may only increase the screening distance.
            unknown += screen is None or screening_passes(screen, threshold_meV)
    return qualified, unknown, valid, excluded_negative


def per_cohort_statistics(rows, budgets):
    coverage = []
    stats = []
    joint = []
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["analysis_cohort"]].append(row)
    for budget in budgets:
        cohort = budget["analysis_cohort"]
        pool = grouped[cohort]
        paired = [row for row in pool if all(is_complete(row, mode) for mode in ("a", "b"))]
        for mode in ("a", "b"):
            count = Counter(row[f"mode_{mode}_calculation_status"] for row in pool)
            valid_hulls = count["ok"] + count["approximate"]
            missing_energy = count["missing_candidate_energy"]
            unsupported = count["missing_elemental_reference"] + count["unsupported_composition"]
            missingness = {
                "analysis_cohort": cohort, "generator": budget["generator"], "mode": mode,
                "generated": budget["generated_candidates"], "qc": len(pool), "valid_hulls": valid_hulls,
                "successful_magnetization": sum(row["calculation_status"] == "ok" for row in pool),
                "complete": count["ok"], "approximate": count["approximate"], "unsupported": unsupported,
                "incomplete_reference": count["approximate"] + count["incomplete_reference"],
                "candidate_energy_missing": missing_energy, "failed_other": len(pool) - valid_hulls - missing_energy - unsupported,
                "matched_complete_both_modes": len(paired), "status_counts": dict(count),
            }
            coverage.append(missingness)
            for scope, selection in (("complete", [r for r in pool if is_complete(r, mode)]),
                                      ("valid_all", pool), ("approximate", [
                                          r for r in pool if r[f"mode_{mode}_calculation_status"] == "approximate"
                                      ])):
                signed = [hull_value(row, mode, "signed") for row in selection if hull_value(row, mode) is not None]
                screen = [max(0, value) for value in signed]
                for kind, dataset in (("signed", signed), ("screening", screen)):
                    stats.append({
                        "analysis_cohort": cohort, "mode": mode, "metric": "hull_eV_per_atom",
                        "variant": kind, "scope": scope, "n": len(dataset), **quantiles(dataset),
                        "fraction_negative_signed": sum(value < 0 for value in signed) / len(signed) if signed else None,
                        "negative_within_1e_9_eV_per_atom": sum(-BITOL <= value < 0 for value in signed),
                        **{f"fraction_below_{t}_meV": sum(v < t / 1000 for v in screen) / len(screen) if screen else None
                           for t in THRESHOLDS},
                    })
            for variant in VARIANTS:
                for policy in ("include", "exclude"):
                    for meV in JOINT_THRESHOLDS:
                        for tesla in POLARIZATION_THRESHOLDS:
                            qualified, unknown, complete, excluded = joint_counts(pool, mode, variant, policy, meV, tesla)
                            for name, denominator in (("generated", budget["generated_candidates"]), ("qc", len(pool)),
                                                      ("complete_valid", complete)):
                                upper_n = qualified + (unknown if name != "complete_valid" else 0)
                                joint.append({
                                    "analysis_cohort": cohort, "generator": budget["generator"], "mode": mode,
                                    "magnetization_variant": variant, "negative_signed_policy": policy,
                                    "hull_threshold_meV": meV, "polarization_threshold_T": tesla,
                                    "denominator_type": name, "denominator": denominator, "qualified": qualified,
                                    "unresolved_possible_qualifiers": unknown, "known_negative_excluded": excluded,
                                    "yield_lower": qualified / denominator if denominator else None,
                                    "yield_upper": upper_n / denominator if denominator else None,
                                    "physical_only_upper_including_qc_rejects": (
                                        (upper_n + denominator - len(pool)) / denominator if name == "generated" else None
                                    ),
                                })
        for metric, field in MAGNETIC_COLUMNS.items():
            for variant, suffix in VARIANTS.items():
                values = [number(row[field + suffix]) for row in pool if row[field + suffix] != ""]
                stats.append({"analysis_cohort": cohort, "mode": "", "metric": metric, "variant": variant,
                              "scope": "qc", "n": len(values), **quantiles(values)})
    return coverage, stats, joint


def paired_metrics(values):
    import numpy as np
    from scipy.stats import spearmanr

    left, right = values.T[:2]
    delta = right - left
    rho = spearmanr(left, right).statistic if np.ptp(left) and np.ptp(right) else math.nan
    return np.array([np.abs(delta).mean(), np.median(np.abs(delta)), delta.mean(), rho, *(
        np.mean((left.clip(0) < t / 1000) == (right.clip(0) < t / 1000)) for t in THRESHOLDS
    )])


def paired_confidence(rows, *, resamples=1000, seed=1984, alternate=None):
    import numpy as np

    complete = [row for row in rows if all(is_complete(row, mode) for mode in ("a", "b"))]
    if not complete:
        return {"matched_count": 0, "systems": 0}
    group = defaultdict(list)
    for i, row in enumerate(complete):
        group[row["chemical_system"]].append(i)
    blocks = list(group.values())
    values = np.array([(hull_value(row, "a", "signed"), hull_value(row, "b", "signed")) for row in complete])
    rng = np.random.default_rng(seed)
    metric_fn = alternate or paired_metrics
    observed = metric_fn(values)
    bootstrap = []
    if len(blocks) > 1:
        for indices in rng.integers(0, len(blocks), size=(resamples, len(blocks))):
            sample = [i for index in indices for i in blocks[index]]
            bootstrap.append(metric_fn(values[sample]))
    fields = ("mae_eV_per_atom", "median_absolute_eV_per_atom", "mean_signed_b_minus_a_eV_per_atom",
              "spearman_signed", *(f"agreement_{t}_meV" for t in THRESHOLDS))
    metrics = {"matched_count": len(complete), "systems": len(blocks), "seed": seed, "resamples": resamples}
    for i, (key, value) in enumerate(zip(fields, observed)):
        metrics[key] = float(value) if math.isfinite(value) else None
        estimates = [float(row[i]) for row in bootstrap if math.isfinite(row[i])]
        interval = np.percentile(estimates, [2.5, 97.5]).tolist() if estimates else [None, None]
        metrics[f"{key}_lower_95"], metrics[f"{key}_upper_95"] = interval
    for k in (25, 50, 100, 500):
        sets = []
        for mode in ("a", "b"):
            ordered = sorted(complete, key=lambda row: (hull_value(row, mode), row["structure_id"]))
            selected = ordered[:k]
            cutoff = hull_value(selected[-1], mode)
            metrics[f"top_{k}_cutoff_{mode}_eV_per_atom"] = cutoff
            metrics[f"top_{k}_rows_tied_at_cutoff_{mode}"] = sum(hull_value(row, mode) == cutoff for row in complete)
            sets.append({row["structure_id"] for row in selected})
        metrics[f"top_{k}_actual_k"] = min(k, len(complete))
        metrics[f"top_{k}_overlap"] = len(sets[0] & sets[1])
        metrics[f"top_{k}_jaccard"] = len(sets[0] & sets[1]) / len(sets[0] | sets[1])
    return metrics


def rankings(rows, budgets):
    from scipy.stats import rankdata, spearmanr

    out = []
    ranking_agreement = []
    for grouping, key in (("cohort", "analysis_cohort"), ("generator", "generator")):
        labels = sorted({row[key] for row in rows})
        groups = {label: [row for row in rows if row[key] == label] for label in labels}
        budgets_by_group = {label: sum(row["generated_candidates"] for row in budgets if row[key] == label) for label in labels}
        for metric, field in MAGNETIC_COLUMNS.items():
            for variant, suffix in VARIANTS.items():
                values = [quantiles([float(row[field + suffix]) for row in groups[label]])["median"] for label in labels]
                ranks = rankdata([-v for v in values], method="min")
                out.extend({"level": grouping, "group": label, "metric": metric, "variant": variant,
                            "mode": "", "score": value, "rank": int(rank)}
                           for label, value, rank in zip(labels, values, ranks, strict=True))
        for metric in ("matched_median_screening_eV_per_atom", "qualified_50meV_0p5T_per_generated_lower",
                       "qualified_50meV_0p5T_fraction_of_matched"):
            scores = {}
            for mode in ("a", "b"):
                values = []
                for label in labels:
                    group = groups[label]
                    paired = [row for row in group if all(is_complete(row, m) for m in ("a", "b"))]
                    if metric == "matched_median_screening_eV_per_atom":
                        value = quantiles([hull_value(row, mode) for row in paired]).get("median", math.nan)
                    elif metric == "qualified_50meV_0p5T_per_generated_lower":
                        value = joint_counts(group, mode, "signed", "include", 50, 0.5)[0] / budgets_by_group[label]
                    else:
                        value = joint_counts(paired, mode, "signed", "include", 50, 0.5)[0] / len(paired) if paired else math.nan
                    values.append(value)
                ranks = rankdata(values if "median" in metric else [-v for v in values], method="min", nan_policy="omit")
                scores[mode] = ranks
                out.extend({"level": grouping, "group": label, "metric": metric, "variant": "signed",
                            "mode": mode, "score": value if math.isfinite(value) else None,
                            "rank": int(rank) if math.isfinite(rank) else None}
                           for label, value, rank in zip(labels, values, ranks, strict=True))
            valid = [(a, b) for a, b in zip(scores["a"], scores["b"], strict=True) if math.isfinite(a) and math.isfinite(b)]
            a, b = zip(*valid) if valid else ((), ())
            if len(set(a)) > 1 and len(set(b)) > 1:
                rho = float(spearmanr(a, b).statistic)
                ranking_agreement.append({"level": grouping, "metric": metric, "n_groups": len(valid),
                                          "spearman": rho, "same_rank": sum(int(x == y) for x, y in valid)})
    return out, ranking_agreement


def pareto_front(points):
    """Return all nondominated points, preserving objective ties."""
    by_energy = defaultdict(list)
    for energy, moment, row in points:
        by_energy[energy].append((moment, row))
    frontier = []
    best = -math.inf
    for energy, group in sorted(by_energy.items()):
        highest = max(moment for moment, _ in group)
        if highest > best:
            frontier.extend((energy, moment, row) for moment, row in group if moment == highest)
            best = highest
    return frontier


def union_fields(rows):
    return list(dict.fromkeys(key for row in rows for key in row))


def population_shifts(rows, budgets, joint):
    """Adapted minus base on independent populations, with shared evaluator coverage."""
    cohorts = defaultdict(list)
    for budget in budgets:
        cohorts[budget["generator"]].append(budget["analysis_cohort"])
    result = []
    for generator, (base, adapted) in cohorts.items():
        populations = [[row for row in rows if row["analysis_cohort"] == cohort] for cohort in (base, adapted)]
        matched = [[row for row in pop if all(is_complete(row, mode) for mode in ("a", "b"))] for pop in populations]

        def record(metric, scope, pair, **extra):
            low, high = pair
            result.append({"generator": generator, "base_cohort": base, "adapted_cohort": adapted,
                           "metric": metric, "scope": scope, "base": low, "adapted": high,
                           "adapted_minus_base": high - low if low is not None and high is not None else None,
                           "base_qc": len(populations[0]), "adapted_qc": len(populations[1]),
                           "base_matched": len(matched[0]), "adapted_matched": len(matched[1]), **extra})

        for metric, field in MAGNETIC_COLUMNS.items():
            medians = [quantiles([number(row[field]) for row in pop if row[field] != ""]).get("median")
                       for pop in populations]
            record(metric, "all_qc_median", medians)
        for mode in ("a", "b"):
            screening = [[hull_value(row, mode) for row in pop] for pop in matched]
            record("screening_meV_per_atom", "matched_complete_within_cohort_median",
                   [quantiles([1000 * value for value in values]).get("median") for values in screening], mode=mode)
            for threshold in THRESHOLDS:
                record(f"fraction_below_{threshold}_meV", "matched_complete_within_cohort",
                       [sum(value < threshold / 1000 for value in values) / len(values) if values else None
                        for values in screening], mode=mode)
            for denom in ("generated", "qc", "complete_valid"):
                selected = {row["analysis_cohort"]: row for row in joint if row["mode"] == mode and
                            row["analysis_cohort"] in {base, adapted} and row["denominator_type"] == denom and
                            row["magnetization_variant"] == "signed" and row["negative_signed_policy"] == "include" and
                            row["hull_threshold_meV"] == 50 and row["polarization_threshold_T"] == .5}
                low, high = selected[base], selected[adapted]
                bounds = [low["yield_lower"], low["yield_upper"], high["yield_lower"], high["yield_upper"]]
                record("joint_yield_50meV_0p5T", denom, [bounds[0], bounds[2]], mode=mode,
                       delta_lower=bounds[2] - bounds[1] if all(value is not None for value in bounds) else None,
                       delta_upper=bounds[3] - bounds[0] if all(value is not None for value in bounds) else None)
    return result


def failed_reference_impact(rows, failed):
    by_system = Counter(row["chemical_system"] for row in failed)
    result = []
    for row in rows:
        keys = sorted(subsystems(row["chemical_system"]) & by_system.keys())
        missing = json_list(row["mode_b_missing_elemental_references"])
        if row["mode_b_calculation_status"] == "approximate" and not keys:
            raise ValueError("Approximate candidate has no failed reference in an eligible subsystem")
        result.append({"structure_id": row["structure_id"], "analysis_cohort": row["analysis_cohort"],
                       "generator": row["generator"], "n_elements": row["n_elements"],
                       "mode_b_status": row["mode_b_calculation_status"], "failed_reference_subsystems": keys,
                       "affected_reference_entries": sum(by_system[key] for key in keys),
                       "missing_elemental_references": missing, "missing_candidate_energy": row["chgnet_status"] != "ok"})
    return result


def json_list(value):
    import json

    return json.loads(value) if value else []


def run(root, *, resamples=1000):
    output = root / OUTPUT_DIR / "stage4"
    rows = read_csv(output / "physical_properties_full.csv")[1]
    unique_index(rows)
    budgets = generation_budgets(root, rows)
    coverage, statistics, joint = per_cohort_statistics(rows, budgets)
    comparison = []
    missingness = []
    pareto = []
    cohorts = [row["analysis_cohort"] for row in budgets]
    for cohort in ("all", *cohorts):
        group = rows if cohort == "all" else [row for row in rows if row["analysis_cohort"] == cohort]
        paired = [row for row in group if all(is_complete(row, mode) for mode in ("a", "b"))]
        other = [row for row in group if not all(is_complete(row, mode) for mode in ("a", "b"))]
        comparison.append({"analysis_cohort": cohort, **paired_confidence(group, resamples=resamples)})
        for label, part in (("complete_pair", paired), ("not_complete_pair", other)):
            possible_a = [row for row in part if is_complete(row, "a")]
            missingness.append({
                "analysis_cohort": cohort, "scope": label, "n": len(part),
                "yb_rows": sum(row["yb_unsupported"] == "True" for row in part),
                "element_count_median": quantiles([int(row["n_elements"]) for row in part]).get("median"),
                "polarization_T_median": quantiles([float(row[MAGNETIC_COLUMNS["polarization_T"]]) for row in part]).get("median"),
                "mode_a_available": len(possible_a),
                "mode_a_median_screening_eV_per_atom": quantiles([hull_value(row, "a") for row in possible_a]).get("median"),
            })
        for mode in ("a", "b"):
            for variant, suffix in VARIANTS.items():
                pts = [(hull_value(row, mode), float(row[MAGNETIC_COLUMNS["polarization_T"] + suffix]), row)
                       for row in paired]
                pareto.extend({"front_group": cohort, "analysis_cohort": row["analysis_cohort"],
                               "structure_id": row["structure_id"], "mode": mode, "variant": variant,
                               "screening_eV_per_atom": energy, "polarization_T": moment}
                              for energy, moment, row in pareto_front(pts))
    ranks, agreement = rankings(rows, budgets)
    shifts = population_shifts(rows, budgets, joint)
    ref_impact = failed_reference_impact(rows, read_csv(output / "failed_reference_geometries.csv")[1])
    magnetic = [
        {key: value for key, value in row.items() if key in {
            "structure_id", "analysis_cohort", "signed_negative", "magnetism_predicted_moment_value",
            "predicted_volumetric_magnetization_kA_m", "predicted_mass_magnetization_A_m2_kg",
            "predicted_magnetic_polarization_T",
        } or key.endswith(("_magnitude", "_clip_at_zero"))}
        for row in rows
    ]
    for name, items in {
        "generation_budget": budgets, "physical_coverage_by_cohort": coverage,
        "physical_statistics_by_cohort": statistics, "joint_candidate_yield": joint,
        "hull_evaluator_comparison": comparison, "hull_missingness_bias": missingness,
        "ranking_sensitivity": ranks, "evaluator_rank_agreement": agreement,
        "pareto_candidates": pareto, "magnetization_sensitivity": magnetic,
        "base_vs_adapted_shifts": shifts, "failed_reference_impact": ref_impact,
    }.items():
        write_stage_csv_atomic(output / f"{name}.csv", items, union_fields(items))
    write_json(output / "statistical_protocol.json", {
        "paired_scope": "same candidates with complete and valid hulls in both modes",
        "confidence_interval": "95% percentile from whole exact candidate chemical-system clusters, conditional on "
                               "the fixed reference snapshot and fitted models",
        "bootstrap_seed": 1984, "bootstrap_resamples": resamples,
        "joint_thresholds": {"hull_meV_per_atom": JOINT_THRESHOLDS, "polarization_T": POLARIZATION_THRESHOLDS,
                             "inclusive_energy_tolerance_eV_per_atom": BITOL},
        "unknown_bounds": "QC gate; approximate distances above the energy cutoff cannot qualify after adding phases; "
                          "separate all-generated physical-only upper sensitivity; complete scores required for lower bounds",
        "top_k_ties": "order by screening distance then immutable structure ID",
        "generator_ranking": "pooled two cohorts per generator; qualified yield uses verified generated budgets",
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--resamples", type=int, default=1000)
    args = parser.parse_args()
    if args.resamples < 1:
        parser.error("resamples must be positive")
    run(args.repo_root, resamples=args.resamples)

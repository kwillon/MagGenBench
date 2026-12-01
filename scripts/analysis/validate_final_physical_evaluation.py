"""Check frozen Stage 4 outputs and analyze the common complete population."""

import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from mvpipeline.analysis.figure5_overlap import (
    SlicedW1, bin_indices, common_edges, fixed_directions, histogram_mass, overlap, standardize,
)
from mvpipeline.enrichment.standardized import read_csv, sha256_file
from mvpipeline.magnetism.physical import BOHR_MAGNETON_A_M2, VACUUM_PERMEABILITY_H_PER_M
from mvpipeline.thermodynamics.stage4_statistics import BITOL, generation_budgets, quantiles

ROOT = Path(".")
BASE = ROOT / "reproduced/physical_evaluation"
STAGE = BASE / "stage4"
OUT = BASE / "final_validation"
ID = "structure_id"
COHORT = "analysis_cohort"
FAMILY = "generator"
MOMENT = "magnetism_predicted_moment_value"
VOLUME = "predicted_volumetric_magnetization_kA_m"
POL = "predicted_magnetic_polarization_T"
MODES = ("a", "b")


def field(mode, name):
    return f"mode_{mode}_{name}"


def signed(mode):
    return field(mode, "signed_hull_distance_eV_per_atom")


def screen(mode):
    return field(mode, "screening_hull_distance_eV_per_atom")


def save(data, basename):
    data.to_csv(OUT / f"{basename}.csv", index=False, lineterminator="\n")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def yield_masks(data, mode, exclude_negative, threshold=.05, polarization=.5):
    complete = data[field(mode, "calculation_status")].eq("ok")
    energy_pass = data[screen(mode)] <= threshold + BITOL
    pol_pass = data[POL] >= polarization
    signed_pass = data[signed(mode)] >= 0 if exclude_negative else True
    qualified = complete & energy_pass & pol_pass & signed_pass
    unknown = ~complete & (pol_pass | data[POL].isna()) & (energy_pass | data[screen(mode)].isna())
    return qualified, unknown, complete & data[POL].notna()


def audit(data, budgets, validation):
    checks = []

    def passed(topic, method, evidence):
        checks.append({"check": topic, "verification": method, "evidence": evidence, "status": "pass"})

    original = BASE / "predicted_magnetization.csv"
    check(sha256_file(STAGE / "physical_properties_full.csv") == validation["combined_sha256"] and
          sha256_file(original) == validation["input_magnetization_sha256"], "Stage 4 input/output digest changed")
    source = pd.read_csv(original).set_index(ID)
    current = data.set_index(ID)
    check(len(current) == 12281 and current.index.is_unique and set(current.index) == set(source.index) and
          current[MOMENT].equals(source[MOMENT].reindex(current.index)), "Candidate identity or signed moment mismatch")
    passed("Candidate identity and DXMag sign", "Exact ID set and source values, SHA-256 tied to Stage 4",
           f"{len(data)} IDs, {data[COHORT].nunique()} cohorts, {(data[MOMENT] < 0).sum()} negative moments")

    z = data.formula_units_per_cell
    volume = data.unit_cell_volume_A3
    total = data[MOMENT] * z
    magnetization = total * BOHR_MAGNETON_A_M2 / (volume * 1e-30)
    check((z.gt(0) & volume.gt(0)).all() and data.magnetism_moment_unit.eq("muB").all() and
          data.magnetism_moment_normalization.eq("per_formula_unit").all(), "Formula or cell convention mismatch")
    for expected, column in (
        (total, "predicted_cell_moment_muB"), (magnetization, "predicted_volumetric_magnetization_A_m"),
        (magnetization / 1000, VOLUME), (magnetization * VACUUM_PERMEABILITY_H_PER_M, POL),
    ):
        np.testing.assert_allclose(expected, data[column], rtol=1e-12, atol=1e-12, equal_nan=False)
    passed("Formula-unit and SI conversion", "Reconstructed μB/cell, A/m, kA/m and μ0M from frozen cells",
           "All 12,281 rows agree")
    for multiplier in (2, 4, 8):
        enlarged = data[MOMENT] * (z * multiplier) * BOHR_MAGNETON_A_M2 / (volume * multiplier * 1e-30)
        np.testing.assert_allclose(enlarged, magnetization, rtol=1e-12, atol=1e-12, equal_nan=False)
    passed("Supercell invariance", "Scaled Z and cell volume at fixed formula moment across all rows",
           "Volume multipliers 2, 4 and 8. Real Structure supercell exercised by existing magnetism tests.")

    for mode, expected_approximate in (("a", 0), ("b", 927)):
        status = data[field(mode, "calculation_status")]
        coverage = data[field(mode, "reference_coverage")]
        complete = status.eq("ok")
        approx = status.eq("approximate")
        scored = data.loc[complete | approx]
        yb = status.eq("missing_elemental_reference")
        missing = status.eq("missing_candidate_energy")
        check(yb.sum() == 139 and missing.sum() == 4 and approx.sum() == expected_approximate and
              np.array_equal(yb, data.yb_unsupported) and np.array_equal(missing, data.chgnet_status.ne("ok")) and
              coverage[complete].eq("complete").all() and coverage[approx].eq("incomplete").all() and
              data.loc[~(complete | approx), [signed(mode), screen(mode)]].isna().all().all(),
              f"Unexpected statuses or scores in Mode {mode}")
        np.testing.assert_allclose(
            scored.chgnet_energy_eV_per_atom - scored[field(mode, "reference_hull_energy_eV_per_atom")],
            scored[signed(mode)], atol=1e-10, rtol=0,
        )
        np.testing.assert_allclose(scored[signed(mode)].clip(lower=0), scored[screen(mode)], atol=1e-12, rtol=0)
        for weights in scored[field(mode, "decomposition_coefficients")].map(json.loads):
            check(len(weights) > 0 and min(weights) >= 0 and abs(sum(weights) - 1) < 1e-8,
                  f"Invalid atomic-fraction weights for Mode {mode}")
        residual = validation["max_atomic_fraction_residual"][mode]
        check(residual < 1e-8, "Saved composition closure failed")
        passed(f"Mode {mode.upper()} units, sign and coverage", "Reconciled candidate minus hull in eV/atom and max(0, signed)",
               f"{complete.sum()} complete, {approx.sum()} approximate, 139 Yb, 4 missing energies")
        passed(f"Mode {mode.upper()} decomposition", "Checked nonnegative unit-sum weights. Reused hash-bound Stage 4 atomic-fraction/energy reconstruction.",
               f"Maximum atomic-fraction residual {residual:.3g}; Stage 4 replayed {validation['replayed_candidates']} IDs")

    stored = pd.read_csv(STAGE / "joint_candidate_yield.csv")
    index = stored.set_index([COHORT, "mode", "magnetization_variant", "negative_signed_policy",
                              "hull_threshold_meV", "polarization_threshold_T", "denominator_type"])
    checked = 0
    for cohort, pool in data.groupby(COHORT):
        for mode, policy in ((mode, policy) for mode in MODES for policy in ("include", "exclude")):
            for threshold in (0, 25, 50, 100):
                for polarization in (.1, .5, 1., 1.5):
                    qualified, unknown, valid = yield_masks(pool, mode, policy == "exclude", threshold / 1000, polarization)
                    for kind, denominator in (("generated", budgets.at[cohort, "generated_candidates"]),
                                              ("qc", len(pool)), ("complete_valid", valid.sum())):
                        row = index.loc[(cohort, mode, "signed", policy, threshold, polarization, kind)]
                        lo = qualified.sum() / denominator
                        hi = (qualified.sum() + (unknown.sum() if kind != "complete_valid" else 0)) / denominator
                        check(row.denominator == denominator and row.qualified == qualified.sum() and
                              row.unresolved_possible_qualifiers == unknown.sum() and
                              np.isclose(row.yield_lower, lo) and np.isclose(row.yield_upper, hi) and
                              0 <= lo <= hi <= 1, "Yield bounds disagree with frozen Stage 4 table")
                        checked += 1
    passed("Generation budgets and lower/upper yield", "Canonical generated and QC IDs, eligible unknowns use monotone hull bounds",
           f"{budgets.generated_candidates.sum()} generated, {checked} signed grid rows checked including both sign policies")
    return checks


def joint_comparison(all_rows, pair, budgets):
    results = []
    for scope, selection in (("common_complete", pair), ("all_mode_complete", all_rows)):
        for name, pool in [(("overall", "all"), selection),
                           *[(("cohort", name), g) for name, g in selection.groupby(COHORT)],
                           *[(("generator", name), g) for name, g in selection.groupby(FAMILY)]]:
            cohorts = pool[COHORT].unique()
            generated = int(budgets.loc[cohorts, "generated_candidates"].sum())
            qc = int(budgets.loc[cohorts, "qc_candidates"].sum())
            for mode in MODES:
                valid_pool = pool.loc[pool[field(mode, "calculation_status")].eq("ok")]
                for policy in ("include", "exclude"):
                    passes, unknown, valid = yield_masks(pool, mode, policy == "exclude")
                    n = int(passes.sum())
                    results.append({"population": scope, "level": name[0], "group": name[1], "mode": mode,
                                    "negative_signed_policy": policy, "generated": generated, "qc": qc,
                                    "complete": int(valid.sum()), "qualified": n,
                                    "possible_unresolved": int(unknown.sum()) if scope == "all_mode_complete" else None,
                                    "qualified_per_complete": n / valid.sum(),
                                    "confirmed_per_generated": n / generated,
                                    "upper_per_generated": ((n + unknown.sum()) / generated
                                                            if scope == "all_mode_complete" else None),
                                    "negative_signed_count": int(valid_pool[signed(mode)].lt(0).sum()),
                                    "median_screening_meV_per_atom": 1000 * valid_pool[screen(mode)].median(),
                                    "median_signed_meV_per_atom": 1000 * valid_pool[signed(mode)].median(),
                                    "median_polarization_T": valid_pool[POL].median()})
    summary = pd.DataFrame(results)
    group_by = ["population", "level", "mode", "negative_signed_policy"]
    summary["qualified_per_generated_rank"] = summary.groupby(group_by).confirmed_per_generated.rank(method="min", ascending=False)
    summary["complete_median_hull_rank"] = summary.groupby(group_by).median_screening_meV_per_atom.rank(method="min")
    return summary


def bias_groups(paired):
    # Element groups are overlapping marginal descriptions, with explicit sample sizes.
    elements = paired.chemical_system.str.split("-")
    counts = Counter(element for row in elements for element in row)
    groups = [("all", "all", paired)]
    for column, label in ((FAMILY, "generator"), (COHORT, "cohort"), ("n_elements", "chemical_order"),
                          ("chemical_system", "chemical_system")):
        groups += [(label, key, group) for key, group in paired.groupby(column) if label != "chemical_system" or len(group) >= 20]
    groups += [("element_present", key, paired.loc[elements.map(lambda values: key in values)])
               for key, count in sorted(counts.items()) if count >= 50]
    rows = []
    for category, group, data in groups:
        delta = 1000 * (data[signed("b")] - data[signed("a")])
        rows.append({"category": category, "group": group, "n": len(data), "systems": data.chemical_system.nunique(),
                     "mean_b_minus_a_meV_per_atom": delta.mean(), "median_b_minus_a_meV_per_atom": delta.median(),
                     "q25_meV_per_atom": delta.quantile(.25), "q75_meV_per_atom": delta.quantile(.75)})
    return pd.DataFrame(rows)


def matched_distributions(paired):
    distributions = []
    selection = []
    for cohort, rows in [("all", paired), *paired.groupby(COHORT)]:
        for mode in MODES:
            for variant, column in (("signed", signed(mode)), ("screening", screen(mode))):
                distributions.append({COHORT: cohort, "mode": mode, "variant": variant, "n": len(rows),
                                      **quantiles((1000 * rows[column]).tolist())})
        for policy in ("include", "exclude"):
            a, b = (yield_masks(rows, mode, policy == "exclude")[0] for mode in MODES)
            selection.append({COHORT: cohort, "negative_signed_policy": policy, "n": len(rows),
                              "both": int((a & b).sum()), "only_a": int((a & ~b).sum()),
                              "only_b": int((b & ~a).sum()), "neither": int((~a & ~b).sum())})
    return pd.DataFrame(distributions), pd.DataFrame(selection)


def weighted_medians(weights, values):
    order = np.argsort(values, kind="stable")
    cumulative = weights[:, order].cumsum(axis=1)
    total = cumulative[:, -1]
    lower = (cumulative > ((total - 1) // 2)[:, None]).argmax(axis=1)
    upper = (cumulative > (total // 2)[:, None]).argmax(axis=1)
    return (values[order[lower]] + values[order[upper]]) / 2


def bootstrap_shifts(paired, resamples=1000, seed=1984):
    rng = np.random.default_rng(seed)
    results = []
    for name, family in paired.groupby(FAMILY):
        codes, systems = pd.factorize(family.chemical_system, sort=True)
        adapted = family[COHORT].str.endswith(("_finetuned", "_refined")).to_numpy()
        counts = rng.multinomial(len(systems), np.full(len(systems), 1 / len(systems)), size=resamples)
        weights = counts[:, codes]
        weights = weights[(weights[:, adapted].sum(axis=1) > 0) & (weights[:, ~adapted].sum(axis=1) > 0)]
        series = [("moment_muB_per_formula_unit", family[MOMENT], "median"),
                  ("magnetization_kA_per_m", family[VOLUME], "median")]
        for mode in MODES:
            screening = 1000 * family[screen(mode)]
            series.append((f"{mode}_screening_meV_per_atom", screening, "median"))
            series.append((f"{mode}_below_50meV_fraction", screening < 50, "mean"))
            for policy in ("include", "exclude"):
                passes = yield_masks(family, mode, policy == "exclude")[0]
                series.append((f"{mode}_joint_fraction_{policy}_negative", passes, "mean"))
        for metric, values, statistic in series:
            values = values.to_numpy(dtype=float)
            point = np.median if statistic == "median" else np.mean
            if statistic == "median":
                draw = weighted_medians(weights[:, adapted], values[adapted]) - weighted_medians(weights[:, ~adapted], values[~adapted])
            else:
                draw = ((weights[:, adapted] @ values[adapted]) / weights[:, adapted].sum(axis=1)
                        - (weights[:, ~adapted] @ values[~adapted]) / weights[:, ~adapted].sum(axis=1))
            lo, hi = np.quantile(draw, [.025, .975])
            results.append({"generator": name, "metric": metric, "base_n": int((~adapted).sum()),
                            "adapted_n": int(adapted.sum()), "systems": len(systems), "seed": seed,
                            "resamples": len(draw), "shift_adapted_minus_base": point(values[adapted]) - point(values[~adapted]),
                            "ci95_lower": lo, "ci95_upper": hi})
    return pd.DataFrame(results)


def overlap_comparison(paired):
    spaces = [np.column_stack((np.log1p(1000 * paired[screen(mode)]), paired[POL])) for mode in MODES]
    _, mean, sd = standardize(np.vstack(spaces))
    spaces = [(xy - mean) / sd for xy in spaces]
    pooled = np.vstack(spaces)
    directions = fixed_directions()
    rows = []
    families = sorted(paired[FAMILY].unique())
    for mode, xy in zip(MODES, spaces, strict=True):
        for a, b in combinations(families, 2):
            x, y = xy[paired[FAMILY].eq(a)], xy[paired[FAMILY].eq(b)]
            row = {"mode": mode, "generator_a": a, "generator_b": b, "n_a": len(x), "n_b": len(y),
                   "swd1": SlicedW1(x, y, directions)()}
            for bins in (10, 15, 20):
                edges = common_edges(pooled, bins)
                row[f"ovl_{bins}"] = overlap(histogram_mass(bin_indices(x, edges), bins**2),
                                            histogram_mass(bin_indices(y, edges), bins**2))
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    path = STAGE / "physical_properties_full.csv"
    raw = read_csv(path)[1]
    data = pd.read_csv(path)
    validation = json.loads((STAGE / "validation_report.json").read_bytes())
    budgets = pd.DataFrame(generation_budgets(ROOT, raw)).set_index(COHORT)
    save(pd.DataFrame(audit(data, budgets, validation)), "scientific_checks")
    paired = data.loc[data[field("a", "calculation_status")].eq("ok") &
                      data[field("b", "calculation_status")].eq("ok")].copy()
    check(len(paired) == 11211 and paired[POL].notna().all(), "Unexpected common complete population")
    save(joint_comparison(data, paired, budgets), "joint_complete_comparison")
    distributions, selection = matched_distributions(paired)
    save(distributions, "matched_hull_distributions_meV_per_atom")
    save(selection, "matched_joint_selection")
    save(bias_groups(paired), "signed_bias_strata")
    save(bootstrap_shifts(paired), "population_shift_confidence")
    save(overlap_comparison(paired), "figure5_physical_overlap")
    pd.testing.assert_frame_equal(
        budgets.reset_index(),
        pd.read_csv(BASE / "stage4/generation_budget.csv"),
    )
    print(f"Validated {len(data):,} frozen rows and analyzed {len(paired):,} common complete rows.")


if __name__ == "__main__":
    main()

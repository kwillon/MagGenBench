"""Adopt the audited periodic-QC change using frozen candidate properties."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from audit_periodic_geometry import OUT as AUDIT, CO, STAGE, ID, COHORT, POL
from plot_final_figure5_polish import B_SCREEN, PA, PB, evaluator, figure5, style
from mvpipeline.analysis.manuscript_figure2_v2 import build_structural_qc_tables, save_manuscript_figure2
from mvpipeline.analysis.publication_style import GENERATOR_COLORS
from mvpipeline.enrichment.standardized import STANDARDIZED_COHORTS, sha256_file
from mvpipeline.thermodynamics.stage4_statistics import (
    MAGNETIC_COLUMNS, VARIANTS, generation_budgets, hull_value, is_complete, paired_confidence,
    pareto_front, per_cohort_statistics, rankings, population_shifts,
)
from mvpipeline.utils.constants import RejectionReason

OUT = AUDIT.parent / "publication_release"
QC = Path("tables/03_features/phase5b_crystalformer_finetuned_with_classes.csv")
INPUTS = {"crystalformer_finetuned": QC,
          "crystallm_finetuned": Path("tables/03_features/phase5b_crystallm_finetuned_with_classes.csv")}


def save(frame, folder, name, *, index=False):
    frame.to_csv(folder / f"{name}.csv", index=index, lineterminator="\n")


def candidate_snapshot():
    frozen = STAGE / "physical_properties_full.csv"
    verification = json.loads((STAGE / "validation_report.json").read_bytes())
    if sha256_file(frozen) != verification["combined_sha256"]:
        raise ValueError("The frozen Stage 4 properties changed")
    archived = pd.read_csv(frozen, dtype=str, keep_default_na=False)
    audit = pd.read_csv(AUDIT / "periodic_distances_all_qc.csv")
    pd.testing.assert_series_equal(archived[ID], audit[ID])
    rejected = audit.loc[audit.periodic_reject]
    if rejected[ID].tolist() != [CO] or float(rejected.periodic_min_distance_A.iloc[0]) >= .7:
        raise ValueError("Unexpected result of independent periodic QC")
    pd.testing.assert_series_equal(archived.cif_sha256, audit.cif_sha256)
    keep = ~archived[ID].eq(CO)
    current = archived.loc[keep]
    required = (len(current), current[COHORT].eq("crystalformer_finetuned").sum(),
                current.mode_a_calculation_status.eq("ok").sum(), current.mode_b_calculation_status.eq("ok").sum())
    if required != (12280, 1379, 12137, 11210):
        raise ValueError(f"Incorrect release population: {required}")
    qc = archived[[ID, "sample_uid", COHORT, "generator", "cif_path", "cif_sha256"]].copy()
    qc["historical_qc_status"] = "validated"
    qc["release_qc_status"] = np.where(keep, "validated", "rejected")
    qc["release_rejection_reason"] = np.where(keep, "", RejectionReason.PHYS_IMPOSSIBLE_DISTANCE.value)
    qc["periodic_min_distance_A"] = audit.periodic_min_distance_A
    qc["minimum_distance_reject_A"] = .7
    save(qc, OUT, "corrected_population_manifest")
    save(current, OUT, "physical_properties_release")
    before_after = pd.read_csv(AUDIT / "periodic_qc_before_after.csv")
    save(before_after, OUT, "periodic_qc_before_after")
    return archived, current


def structure_retention(budgets, sources):
    # These are the full harmonized generation manifests. Their denominators
    # and reason categories include the historically rejected structures.
    parts = []
    for flags in budgets:
        key = flags["analysis_cohort"]
        path = Path(flags["manifest"])
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        sample_ids = sources.loc[sources[COHORT].eq(key), "sample_uid"]
        model_name = next(c.model_name for c in STANDARDIZED_COHORTS if c.key == key)
        df = df.loc[df.model_name.str.strip().eq(model_name)].copy()
        assert set(df.loc[df.status.eq("validated"), "sample_uid"]) == set(sample_ids)
        df[COHORT] = key
        parts.append(df[["sample_uid", COHORT, "status", "rejection_reason"]])
    events = pd.concat(parts, ignore_index=True).rename(columns={"status": "historical_qc_status",
                                                                 "rejection_reason": "historical_qc_reason"})
    removed = events.sample_uid.eq(CO)
    assert len(events) == 20000 and removed.sum() == 1
    events["release_qc_status"] = events.historical_qc_status.mask(removed, "rejected")
    events["release_qc_reason"] = events.historical_qc_reason.mask(removed, RejectionReason.PHYS_IMPOSSIBLE_DISTANCE.value)
    save(events, OUT, "generation_qc_release_manifest")
    reasons = []
    for scope in ("historical", "release"):
        c = events.loc[events[f"{scope}_qc_status"].eq("rejected")].groupby([COHORT, f"{scope}_qc_reason"]).size()
        reasons.append(c.rename("n").rename_axis([COHORT, "rejection_reason"]).reset_index().assign(population=scope))
    save(pd.concat(reasons), OUT, "structural_rejection_reasons")


def structural_figure(folder):
    qc = pd.read_csv(QC, dtype=str, keep_default_na=False)
    target = qc.sample_uid.eq(CO)
    assert target.sum() == 1 and qc.loc[target, "status"].item() == "validated"
    qc.loc[target, ["status", "rejection_reason", "mvp_min_distance"]] = [
        "rejected", RejectionReason.PHYS_IMPOSSIBLE_DISTANCE.value, ".45054079"]
    updated = folder / "crystalformer_finetuned_qc.csv"
    qc.to_csv(updated, index=False, lineterminator="\n")
    summary, reasons, missing = build_structural_qc_tables(qc_inputs={**INPUTS, "crystalformer_finetuned": updated})
    assert not missing and summary.loc["crystalformer_finetuned", "n_validated"] == 1379
    summary["matches_release"] = summary.n_validated.eq(summary.expected_retained -
                                                        summary.index.to_series().eq("crystalformer_finetuned").astype(int))
    assert summary.matches_release.all()
    save(summary, folder, "figure2_structural_qc", index=True)
    save(reasons, folder, "figure2_primary_rejection_percent", index=True)
    save_manuscript_figure2(summary, reasons, output_dir=folder.parent)


def physical_figures(folder):
    frozen = AUDIT / "source_tables"
    paired = pd.read_csv(frozen / "figure5_plot_points.csv")
    assert len(paired) == 11211 and paired[ID].eq(CO).sum() == 1
    paired = paired.loc[~paired[ID].eq(CO)]
    assert (~paired.shown_in_focus).sum() == 931
    save(paired, folder, "figure5_plot_points")
    flags = paired.assign(outside_hull_only=~paired.in_focus_hull & paired.in_focus_polarization,
                          outside_polarization_only=paired.in_focus_hull & ~paired.in_focus_polarization,
                          outside_both=~paired.in_focus_hull & ~paired.in_focus_polarization)
    groups = flags.groupby(COHORT)
    counts = groups[["outside_hull_only", "outside_polarization_only", "outside_both", "shown_in_focus"]].sum()
    counts["outside_focus"] = groups.size() - counts.shown_in_focus
    counts["complete_count"] = groups.size()
    save(counts, folder, "figure5_display_counts", index=True)
    save(groups[[B_SCREEN, PA, PB, POL]].median(), folder, "figure5_medians", index=True)
    previous = {key: pd.read_csv(frozen / f"evaluator_{key}.csv") for key in
                ("a_mass", "a_full_mass", "b_mass", "ab_points", "c_threshold_agreement", "d_coverage")}
    prev_pair = previous["ab_points"]
    sample = prev_pair.loc[prev_pair[ID].eq(CO)].iloc[0]
    previous["ab_points"] = prev_pair.loc[~prev_pair[ID].eq(CO)]
    for key, x, y in (("a_mass", PA, PB), ("a_full_mass", PA, PB),
                      ("b_mass", "mean_meV_per_atom", "b_minus_a_meV_per_atom")):
        table = previous[key]
        bin_hit = (table.x_lower.le(sample[x]) & table.x_upper.gt(sample[x]) &
                   table.y_lower.le(sample[y]) & table.y_upper.gt(sample[y]))
        assert int(bin_hit.sum()) == (0 if key == "a_mass" else 1)
        table["count"] -= bin_hit.astype(int)
        table["denominator"] -= 1
        table["fraction_of_population"] = table["count"] / table.denominator
    thresholds = previous["c_threshold_agreement"]
    assert min(sample[PA], sample[PB]) > thresholds.threshold_meV_per_atom.max()
    thresholds["count"] -= thresholds.classification.eq("Neither").astype(int)
    thresholds["all_complete"] -= 1
    thresholds["fraction_all"] = thresholds["count"] / thresholds.all_complete
    coverage = previous["d_coverage"]
    changed = coverage[COHORT].eq("crystalformer_finetuned")
    for key in ("qc", "valid_hulls", "successful_magnetization", "complete", "matched_complete_both_modes"):
        coverage.loc[changed, key] -= 1
    coverage["fraction"] = coverage.complete / coverage.qc
    for key, table in previous.items():
        save(table, folder, f"evaluator_{key}")


def render_physical_figures(folder):
    paired = pd.read_csv(folder / "figure5_plot_points.csv")
    previous = {key: pd.read_csv(folder / f"evaluator_{key}.csv") for key in
                ("a_mass", "a_full_mass", "b_mass", "ab_points", "c_threshold_agreement", "d_coverage")}
    style()
    figure5(folder.parent, paired, shade=True, release_labels=True)
    figure5(folder.parent, paired, focused=False, release_labels=True)
    evaluator(folder.parent, previous, model_colors=GENERATOR_COLORS)
    evaluator(folder.parent, previous, full_range=True, model_colors=GENERATOR_COLORS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tables-only", action="store_true")
    mode.add_argument("--physical-figures-only", action="store_true",
                      help="Render Figure 5 and evaluator PDFs/PNGs from existing release source CSVs")
    args = parser.parse_args()
    folder = OUT / "source_tables"
    if args.physical_figures_only:
        render_physical_figures(folder)
        return
    folder.mkdir(parents=True, exist_ok=True)
    historical, corrected = candidate_snapshot()
    budget = generation_budgets(Path("."), historical.to_dict("records"))
    structure_retention(budget, historical)
    counts = corrected[COHORT].value_counts()
    budget = [dict(row, qc_candidates=int(counts.loc[row["analysis_cohort"]])) for row in budget]
    rows = corrected.to_dict("records")
    coverage, statistics, yields = per_cohort_statistics(rows, budget)
    rank_rows, agreement = rankings(rows, budget)
    for key, table in (("generation_budget", budget), ("physical_coverage_by_cohort", coverage),
                       ("physical_statistics_by_cohort", statistics), ("joint_candidate_yield", yields),
                       ("ranking_sensitivity", rank_rows), ("evaluator_rank_agreement", agreement),
                       ("base_vs_adapted_shifts", population_shifts(rows, budget, yields))):
        save(pd.DataFrame(table), OUT, key)
    comparisons = pd.read_csv(STAGE / "hull_evaluator_comparison.csv").set_index(COHORT)
    affected = ("all", "crystalformer_finetuned")
    pareto = pd.read_csv(STAGE / "pareto_candidates.csv")
    front = []
    for name in affected:
        group = rows if name == "all" else [r for r in rows if r[COHORT] == name]
        comparison = paired_confidence(group)
        assert set(comparison) == set(comparisons.columns)
        comparisons.loc[name] = pd.Series(comparison)
        paired = [r for r in group if all(is_complete(r, m) for m in "ab")]
        for mode in "ab":
            for variant, suffix in VARIANTS.items():
                values = [(hull_value(r, mode), float(r[MAGNETIC_COLUMNS["polarization_T"] + suffix]), r) for r in paired]
                front.extend({"front_group": name, COHORT: r[COHORT], ID: r[ID], "mode": mode, "variant": variant,
                              "screening_eV_per_atom": energy, "polarization_T": pol}
                             for energy, pol, r in pareto_front(values))
    save(comparisons, OUT, "hull_evaluator_comparison", index=True)
    save(pd.concat([pareto.loc[~pareto.front_group.isin(affected)], pd.DataFrame(front)]), OUT, "pareto_candidates")
    if not args.tables_only:
        structural_figure(folder)
        physical_figures(folder)
        render_physical_figures(folder)


if __name__ == "__main__":
    main()

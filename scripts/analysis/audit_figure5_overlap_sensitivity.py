"""Verify the previous physical-space overlap and test controlled alternatives."""

import argparse
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from plot_final_figure5_polish import GROUPS, OUT, PA, PB, POL, REDESIGN, SIGNED, STAGE
from plot_publication_physical_redesign import sym_transform
from mvpipeline.analysis.figure5_overlap import (
    SlicedW1, bin_indices, common_edges, fixed_directions, histogram_mass, overlap, standardize,
)

METRICS = ("ovl_10", "ovl_15", "ovl_20", "swd1")
SCENARIOS = (
    ("signed_common", "common_complete", "signed", "symlog25", "zscore", None, "signed_common"),
    ("signed_all_mode_complete", "all_mode_complete", "signed", "symlog25", "zscore", None, "signed_common"),
    ("screening_common", "common_complete", "screening", "symlog25", "zscore", None, "signed_common"),
    ("screening_all_mode_complete", "all_mode_complete", "screening", "symlog25", "zscore", None, "screening_common"),
    ("screening_display_transform", "common_complete", "screening", "symlog50", "zscore", None, "screening_common"),
    ("screening_linear", "common_complete", "screening", "linear", "zscore", None, "screening_common"),
    ("screening_robust", "common_complete", "screening", "symlog25", "median_iqr", None, "screening_common"),
    *[(f"{kind}_exclude_above_{cut}T", "common_complete", kind, "symlog25", "zscore", cut, f"{kind}_common")
      for kind in ("signed", "screening") for cut in (3, 5, 10)],
)


def space(data, mode, hull_kind, transform):
    distance = data[PA if mode == "a" else PB].to_numpy()
    if hull_kind == "screening":
        distance = distance.clip(min=0)
    if transform.startswith("symlog"):
        distance = sym_transform(int(transform.removeprefix("symlog"))).transform(distance)
    return np.column_stack([distance, data[POL]])


def compare(data, expected_common=11211):
    complete = {m: data.loc[data[f"mode_{m}_calculation_status"].eq("ok")] for m in "ab"}
    paired = complete["a"].loc[complete["a"].index.isin(complete["b"].index)]
    if len(paired) != expected_common or not paired[POL].notna().all():
        raise ValueError("The common complete reference population changed")
    domains = {}
    rows = []
    directions = fixed_directions(n=128, seed=1984)
    for scenario, population, kind, transform, normalization, cut, comparator in SCENARIOS:
        key = kind, transform, normalization
        if key not in domains:
            anchors = np.vstack([space(paired, m, kind, transform) for m in "ab"])
            if normalization == "zscore":
                _, center, scale = standardize(anchors)
            else:
                q25, center, q75 = np.quantile(anchors, [.25, .5, .75], axis=0)
                scale = q75 - q25
            pooled = np.vstack([(space(complete[m], m, kind, transform) - center) / scale for m in "ab"])
            domains[key] = center, scale, {bins: common_edges(pooled, bins) for bins in (10, 15, 20)}
        center, scale, histogram_edges = domains[key]
        for mode in "ab":
            frame = paired if population == "common_complete" else complete[mode]
            if cut is not None:
                frame = frame.loc[frame[POL].le(cut)]
            coordinates = (space(frame, mode, kind, transform) - center) / scale
            for a, b in combinations(GROUPS, 2):
                left = coordinates[frame.generator.eq(a)]
                right = coordinates[frame.generator.eq(b)]
                record = {"scenario": scenario, "reference_scenario": comparator, "population": population,
                          "mode": mode, "hull_representation": kind, "hull_transform": transform,
                          "normalization": normalization, "exclude_above_T": cut, "generator_a": a,
                          "generator_b": b, "n_a": len(left), "n_b": len(right),
                          "swd1": SlicedW1(left, right, directions)()}
                for bins, bounds in histogram_edges.items():
                    record[f"ovl_{bins}"] = overlap(histogram_mass(bin_indices(left, bounds), bins**2),
                                                    histogram_mass(bin_indices(right, bounds), bins**2))
                rows.append(record)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    parser.add_argument("--population-csv", type=Path, help="Corrected release candidate table")
    args = parser.parse_args()
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    data = pd.read_csv(args.population_csv or STAGE / "physical_properties_full.csv")
    for m, col in (("a", PA), ("b", PB)):
        data[col] = 1000 * data[f"mode_{m}_{SIGNED}"]
    result = compare(data, expected_common=11210 if args.population_csv else 11211)
    keys = ["mode", "generator_a", "generator_b"]
    legacy = pd.read_csv(REDESIGN / "source_tables/figure5_physical_ovl_swd1.csv")
    previous_scenarios = ["signed_common", "signed_all_mode_complete"]
    same = result.loc[result.scenario.isin(previous_scenarios)].merge(
        legacy, on=["population", *keys], suffixes=("_new", "_previous"), validate="one_to_one")
    if len(same) != 40:
        raise ValueError("Legacy overlap was not reconciled on all expected generator pairs")
    max_error = {}
    for col in (*METRICS, "n_a", "n_b"):
        if args.population_csv is None:
            np.testing.assert_allclose(same[f"{col}_new"], same[f"{col}_previous"], atol=1e-12, rtol=0)
        max_error[col] = float((same[f"{col}_new"] - same[f"{col}_previous"]).abs().max())
    result.to_csv(out / "figure5_ovl_swd1_sensitivity.csv", index=False, lineterminator="\n")
    if args.population_csv:
        same.to_csv(out / "figure5_overlap_historical_vs_release.csv", index=False, lineterminator="\n")
    each = result.merge(result[["scenario", *keys, *METRICS]].rename(columns={"scenario": "reference_scenario"}),
                        on=["reference_scenario", *keys], suffixes=("", "_reference"), validate="many_to_one")
    for m in METRICS:
        each[f"delta_{m}"] = each[m] - each[f"{m}_reference"]
    shifts = each[["scenario", "reference_scenario", *keys, *[f"delta_{m}" for m in METRICS]]]
    shifts.to_csv(out / "figure5_ovl_swd1_changes.csv", index=False, lineterminator="\n")
    extrema = shifts.groupby(["scenario", "mode"])[[f"delta_{m}" for m in METRICS]].agg(lambda values: values.abs().max())
    extrema.to_csv(out / "figure5_ovl_swd1_max_changes.csv", lineterminator="\n")
    lines = [
        "# Figure 5 overlap sensitivity", "",
        ("Compared all 40 corrected-population signed results to the frozen analysis. The maximum change "
         if args.population_csv else "All 40 results from the previous signed physical-space analysis were reproduced. The maximum numerical difference ")
        + f"across overlap metrics was {max(max_error[key] for key in METRICS):.3g}. Historical absolute-energy OVL and SWD1 and "
        "the previous signed analysis remain at their original paths.", "",
        "Each analysis pools Base and FT/Refined by generator. The anchor contains the common complete population in both modes. "
        "Z-score standardization is fitted jointly to the two mode coordinates. A sensitivity variant uses the pooled median and IQR. "
        "Equal-width histogram edges in the transformed and standardized space cover all complete rows of both modes and stay fixed "
        "when changing coverage or applying diagnostic magnetic cuts. OVL uses 10×10, 15×15 and 20×20 bins. "
        "SWD1 uses 128 fixed directions with seed 1984 and exact empirical distribution distances.", "",
        "The earlier signed version uses symlog with a linear threshold of 25 meV/atom. Sensitivities include clipping at zero, "
        "linear hull coordinates, the new display's 50 meV/atom symlog threshold, robust scaling, mode-specific complete sets, "
        "and removal above 3, 5 or 10 T. Polarization remains signed and linear before normalization. "
        "Figure display-window limits are not data filters for these metrics. The results are descriptive and depend on the coordinate "
        "system and histogram resolution.", "",
        "| Scenario | Mode | Max absolute change in OVL 15×15 | Max absolute change in SWD1 |", "| --- | --- | ---: | ---: |",
    ]
    for (scenario, mode), row in extrema.iterrows():
        lines.append(f"| {scenario} | {mode.upper()} | {row.delta_ovl_15:.4f} | {row.delta_swd1:.4f} |")
    (out / "figure5_ovl_swd1_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

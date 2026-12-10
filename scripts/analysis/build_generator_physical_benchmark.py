"""Summarize frozen physical predictions by cohort and export the benchmark supplement."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
import pandas as pd

from build_candidate_publication import BASE, OUT as CANDIDATES, RELEASE, sha256_file
from mvpipeline.analysis.publication_style import GENERATOR_COLORS
from mvpipeline.thermodynamics.stage4_statistics import RELEASE_SCREENS as SCREENS
from mvpipeline.analysis.typography import apply_ebrima_typography
from mvpipeline.thermodynamics.stage4_statistics import joint_counts

OUT = RELEASE / "generator_benchmark"
MASTER = CANDIDATES / "physical_candidate_master.csv"
BUDGET = RELEASE / "generation_budget.csv"
GRID = RELEASE / "joint_candidate_yield.csv"
AUDIT = BASE / "publication_typography/screening_sensitivity.csv"
COHORT = "analysis_cohort"
POL = "predicted_magnetic_polarization_T"
MAG = "predicted_volumetric_magnetization_kA_m"
ENERGY = "mode_b_screening_hull_distance_eV_per_atom"
SIGNED = "mode_b_signed_hull_distance_eV_per_atom"
ORDER = {
    "mattergen_baseline": "MatterGen Base", "mattergen_finetuned": "MatterGen FT",
    "concdvae_baseline": "Con-CDVAE Base", "concdvae_finetuned": "Con-CDVAE FT",
    "crystalformer_baseline": "CrystalFormer Base", "crystalformer_finetuned": "CrystalFormer FT",
    "crystallm_baseline": "CrystaLLM Base", "crystallm_finetuned": "CrystaLLM FT",
    "crysjepa_base": "Crys-JEPA Base", "crysjepa_refined": "Crys-JEPA Refined",
}
QUADRANTS = ("I", "II", "III", "IV")


def rates(record, key, count, denominators):
    record[f"n_{key}"] = int(count)
    for denominator, n in denominators.items():
        record[f"{key}_per_{denominator}"] = count / n if n else np.nan


def quantiles(record, key, series):
    q25, median, q75 = series.quantile([.25, .5, .75])
    record.update({f"{key}_q25": q25, f"{key}_median": median,
                   f"{key}_q75": q75, f"{key}_iqr": q75 - q25})


def screening_masks(frame, energy, polarization, strict, maximum=None, exclude_negative=False):
    low = frame[ENERGY].le(energy / 1000)
    high = frame[POL].gt(polarization) if strict else frame[POL].ge(polarization)
    if maximum is not None:
        high &= frame[POL].le(maximum)
    definite = frame.complete_mode_b & low & high
    if exclude_negative:
        definite &= frame[SIGNED].ge(0)
    # A partial reference pool can only lower the screening distance. Its
    # negative sign may change when competing phases are added.
    possible = ~frame.complete_mode_b & high & (low | frame[ENERGY].isna())
    return definite, possible


def rank(frame, by, ascending=False):
    return frame[by].rank(method="min", ascending=ascending).astype(int)


def build_tables(data, budget, archived, audit):
    summaries, scenarios, quadrants, coverage_grid, grid_differences = [], [], [], [], []
    assert data.structure_id.is_unique and len(data) == 12280 and data.complete_mode_b.sum() == 11210
    assert data[POL].notna().all() and data[MAG].notna().all()
    assert set(data[COHORT]) == set(ORDER)
    archive = archived.query("mode == 'b' and magnetization_variant == 'signed' and denominator_type == 'generated'")
    for key, label in ORDER.items():
        group = data.loc[data[COHORT].eq(key)]
        evaluated = group.loc[group.complete_mode_b]
        n_generated = int(budget.loc[key, "generated_candidates"])
        assert len(group) == budget.loc[key, "qc_candidates"] and n_generated == 2000
        den = {"generated": n_generated, "qc": len(group), "complete": len(evaluated)}
        metadata = {COHORT: key, "cohort_label": label, "generator": group.generator.iat[0],
                    **{f"n_{k}": n for k, n in den.items()}}
        row = dict(metadata, n_hull_unresolved=den["qc"] - den["complete"],
                   structural_retention=den["qc"]/n_generated, complete_hull_coverage=den["complete"]/den["qc"],
                   complete_hull_per_generated=den["complete"]/n_generated)
        for status in ("approximate", "missing_elemental_reference", "missing_candidate_energy"):
            row[f"n_{status}"] = int(group.mode_b_calculation_status.eq(status).sum())
        quantiles(row, "energy_above_hull_meV", evaluated[ENERGY] * 1000)
        for field, name in ((MAG, "magnetization_kA_m"), (POL, "polarization_T")):
            quantiles(row, f"{name}_qc", group[field])
            quantiles(row, f"{name}_complete", evaluated[field])
        rates(row, "energy_le100_confirmed", evaluated[ENERGY].le(.100).sum(), den)
        rates(row, "polarization_ge05_complete", evaluated[POL].ge(.5).sum(), den)
        rates(row, "polarization_ge05_qc", group[POL].ge(.5).sum(), {k: den[k] for k in ("generated", "qc")})
        low, high = evaluated[ENERGY].le(.100), evaluated[POL].ge(.5)
        for q, mask in zip(QUADRANTS, (low & high, ~low & high, low & ~high, ~low & ~high), strict=True):
            quadrants.append(dict(metadata, quadrant=q, n=int(mask.sum()), fraction_complete=mask.mean()))
            row[f"quadrant_{q}_fraction_complete"] = mask.mean()
        for screen, (energy, pol, strict) in SCREENS.items():
            for maximum in (None, 3, 5, 10):
                for exclude in (False, True):
                    passed, possible = screening_masks(group, energy, pol, strict, maximum, exclude)
                    rec = dict(metadata, screen=screen, hull_threshold_meV=energy, polarization_threshold_T=pol,
                               polarization_operator=">" if strict else ">=", maximum_polarization_T=maximum,
                               exclude_negative_signed_hull=exclude, n_unresolved_possible=int(possible.sum()))
                    rates(rec, "qualified", passed.sum(), den)
                    rec["upper_yield_per_generated"] = (passed.sum() + possible.sum()) / n_generated
                    rec["upper_yield_per_qc"] = (passed.sum() + possible.sum()) / den["qc"]
                    previous = audit.loc[audit.level.eq("cohort") & audit.group.eq(key)
                        & audit.screen.eq({"primary": "figure5", "strict": "supp_strict_screening"}[screen])
                        & (audit.maximum_polarization_T.isna() if maximum is None else audit.maximum_polarization_T.eq(maximum))
                        & audit.exclude_negative_signed_hull.eq(exclude)]
                    assert len(previous) == 1 and previous.n_qualified.item() == rec["n_qualified"], rec
                    scenarios.append(rec)
                    if maximum is None and not exclude:
                        rates(row, f"{screen}_qualified", passed.sum(), den)
                        row[f"n_{screen}_unresolved_possible"] = rec["n_unresolved_possible"]
                        row[f"{screen}_upper_yield_generated"] = rec["upper_yield_per_generated"]
                        row[f"{screen}_upper_yield_qc"] = rec["upper_yield_per_qc"]
        summaries.append(row)
        source = archive.loc[archive[COHORT].eq(key)]
        records = group[["mode_b_calculation_status", ENERGY, SIGNED, POL]].astype(object).fillna("").to_dict("records")
        for item in source.itertuples(index=False):
            # Independently verify the archived inclusive grid using its original
            # solver tolerance. The strict >1.5 T rule is in the scenarios table.
            counts = joint_counts(records, "b", "signed", item.negative_signed_policy,
                                  item.hull_threshold_meV, item.polarization_threshold_T)
            current = (int(item.qualified), int(item.unresolved_possible_qualifiers),
                       int(item.known_negative_excluded))
            if (counts[0], counts[1], counts[3]) != current:
                grid_differences.append({COHORT: key, "hull_threshold_meV": item.hull_threshold_meV,
                    "polarization_threshold_T": item.polarization_threshold_T, "policy": item.negative_signed_policy,
                    "archived_qualified": current[0], "verified_qualified": counts[0],
                    "archived_possible": current[1], "verified_possible": counts[1]})
            coverage_grid.append(dict(metadata, hull_threshold_meV=item.hull_threshold_meV,
                polarization_threshold_T=item.polarization_threshold_T, negative_signed_policy=item.negative_signed_policy,
                n_qualified=int(item.qualified), n_unresolved_possible=int(item.unresolved_possible_qualifiers),
                yield_generated=item.yield_lower, upper_yield_generated=item.yield_upper))
    assert not grid_differences, grid_differences[:3]
    summary, scenario, quadrant, grid = map(pd.DataFrame, (summaries, scenarios, quadrants, coverage_grid))
    scenario["rank"] = scenario.groupby(
        ["screen", "maximum_polarization_T", "exclude_negative_signed_hull"], dropna=False
    )["n_qualified"].rank(method="min", ascending=False).astype(int)
    grid["rank"] = grid.groupby(
        ["hull_threshold_meV", "polarization_threshold_T", "negative_signed_policy"]
    )["n_qualified"].rank(method="min", ascending=False).astype(int)
    rankings = []
    for field in ("polarization_T_qc_median", "polarization_T_complete_median", "energy_above_hull_meV_median"):
        rankings.append(summary[[COHORT, "cohort_label"]].assign(criterion=field, value=summary[field],
                        rank=rank(summary, field, ascending=field.startswith("energy"))))
    for (screen, maximum, exclude), selected in scenario.groupby(
            ["screen", "maximum_polarization_T", "exclude_negative_signed_hull"], dropna=False, sort=False):
        label = screen + ("_le" + str(int(maximum)) + "T" if pd.notna(maximum) else "")
        label += "_nonnegative_signed" if exclude else ""
        rankings.append(selected[[COHORT, "cohort_label", "rank"]].assign(
            criterion=label, value=selected.qualified_per_generated))
    comparisons = []
    for model, pair in summary.groupby("generator", sort=False):
        base, adapted = list(pair.itertuples(index=False))
        record = {"generator": model, "base": base.cohort_label, "adapted": adapted.cohort_label,
                  "n_qc_base": base.n_qc, "n_qc_adapted": adapted.n_qc,
                  "n_complete_base": base.n_complete, "n_complete_adapted": adapted.n_complete}
        fields = ["magnetization_kA_m_qc_median", "magnetization_kA_m_complete_median",
                  "polarization_T_qc_median", "polarization_T_complete_median", "energy_above_hull_meV_median",
                  "n_primary_qualified", "n_strict_qualified", "primary_qualified_per_generated",
                  "strict_qualified_per_generated", *[f"quadrant_{q}_fraction_complete" for q in QUADRANTS]]
        for field in fields:
            start, end = getattr(base, field), getattr(adapted, field)
            record.update({field+"_base": start, field+"_adapted": end,
                           field+"_delta"+("_pp" if "per_generated" in field or "fraction" in field else ""):
                               (end-start)*(100 if "per_generated" in field or "fraction" in field else 1)})
        comparisons.append(record)
    assert summary.n_primary_qualified.sum() == 1223 and summary.n_strict_qualified.sum() == 87
    return summary, pd.DataFrame(comparisons), pd.concat(rankings, ignore_index=True), scenario, quadrant, grid


def plot(summary, quadrant, grid, rankings, output, *, publication_layout=False, supervisor_revision=False,
         output_stem=None):
    apply_ebrima_typography()
    plt.rcParams.update({"font.size": 13, "axes.labelsize": 15, "axes.titlesize": 17,
                         "xtick.labelsize": 12, "ytick.labelsize": 12, "legend.fontsize": 12})
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.4), layout="constrained")
    fig.get_layout_engine().set(rect=(.022, 0, .978, 1), wspace=.075)
    if publication_layout:
        fig.get_layout_engine().set(rect=(.015, .015, .97, .97), h_pad=.12, hspace=.045)
    a, b, c, d = axes.flat
    labels = summary.cohort_label.to_list()
    colors = [GENERATOR_COLORS[g] for g in summary.generator]
    y = np.arange(len(labels))
    left = np.zeros(len(labels))
    for q, color in zip(QUADRANTS, ("#7D9279", "#DDAA4F", "#738BA1", "#D4D4D4"), strict=True):
        counts = quadrant.loc[quadrant.quadrant.eq(q), "fraction_complete"].to_numpy()*100
        a.barh(y, counts, left=left, color=color, height=.72, label=q)
        left += counts
    a.legend(ncols=4, frameon=False, loc="lower center", bbox_to_anchor=(.5, 1), borderaxespad=0)
    a.set(xlim=(0, 100), xlabel="Complete Mode B candidates (%)")
    a.set_title("A  Population by quadrant", loc="left", pad=29)
    for i, row in enumerate(summary.itertuples(index=False)):
        hatch = "//" if row.cohort_label.endswith(" Base") else None
        color = colors[i]
        edge = "white" if supervisor_revision and hatch else color
        b.barh(i-.16, 100*row.primary_qualified_per_generated, height=.28,
               edgecolor=edge, color=color, hatch=hatch, alpha=.68)
        b.barh(i+.16, 100*row.strict_qualified_per_generated, height=.28,
               edgecolor=edge, color=color, hatch=hatch)
    from matplotlib.patches import Patch
    b.legend(handles=[Patch(color=".50", alpha=.68, label="Primary"), Patch(color=".25", label="Strict")],
             ncols=2, loc="lower right", frameon=False)
    b.set(xlabel="Qualified / generated (%)")
    b.set_title("B  Screening yield", loc="left")
    for ax in (a, b):
        ax.set_yticks(y, labels)
        ax.invert_yaxis()
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", alpha=.19)
        ax.set_axisbelow(True)
    sliced = grid.query("negative_signed_policy == 'include' and polarization_threshold_T == 0.5")
    for i, (key, label) in enumerate(ORDER.items()):
        subset = sliced.loc[sliced[COHORT].eq(key)].sort_values("hull_threshold_meV")
        c.plot(subset.hull_threshold_meV, subset.yield_generated*100,
               linestyle="--" if i % 2 == 0 else "-", color=colors[i], marker="o", markersize=3, label=label)
    c.set_title("C  Energy threshold at J ≥ 0.5 T", loc="left")
    c.set(xlabel="Energy above hull limit (meV/atom)", ylabel="Qualified / generated (%)")
    c.grid(alpha=.2)
    from matplotlib.lines import Line2D
    c.legend(handles=[Line2D([], [], color=GENERATOR_COLORS[g], label=g) for g in GENERATOR_COLORS] +
             [Line2D([], [], color=".2", ls="--", label="Base"), Line2D([], [], color=".2", label="FT / Refined")],
             ncols=2, frameon=False, loc="center right",
             bbox_to_anchor=(.98, .55) if publication_layout else (.97, .51),
             **({"handlelength": 1.35, "columnspacing": .95, "borderpad": .15}
                if publication_layout else {}))
    protocols = ["primary", "strict", "primary_le3T", "strict_le3T",
                 "primary_nonnegative_signed", "strict_nonnegative_signed"]
    ticks = ["Primary", "Strict", "Primary\n≤3 T", "Strict\n≤3 T", "Primary\nE ≥0", "Strict\nE ≥0"]
    values = rankings.pivot(index=COHORT, columns="criterion", values="rank").loc[list(ORDER), protocols].to_numpy()
    cmap = LinearSegmentedColormap.from_list("rank", ["#507568", "#C5D1C9", "#F8F5EC"])
    d.pcolormesh(np.arange(values.shape[1]+1)-.5, np.arange(values.shape[0]+1)-.5,
                 values, cmap=cmap, vmin=1, vmax=10, shading="flat")
    d.invert_yaxis()
    for (i, j), value in np.ndenumerate(values):
        d.text(j, i, f"{value}", ha="center", va="center", color="white" if value <= 2 else "#253831", fontsize=13)
    d.set_xticks(np.arange(len(ticks)), ticks)
    d.tick_params(length=0)
    d.set_yticks(y, labels)
    d.set_title("D  Rank by generated-normalized yield", loc="left")
    if supervisor_revision:
        yield_label = "Generated structures meeting both criteria (%)"
        a.set_xlabel("Fraction of evaluated structures (%)")
        b.set_xlabel(yield_label)
        c.set_ylabel("Generated structures\nmeeting both criteria (%)")
        a.set_title("A  Distribution across property regions", loc="left", pad=29)
        b.set_title("B  Physical screening yield", loc="left")
        c.set_title("C  Screening yield vs energy threshold\nJ ≥ 0.5 T", loc="left")
        d.set_title("D  Generator ranking by screening yield", loc="left")
        b.legend(handles=[
            Patch(color=".50", alpha=.68, label="Standard"),
            Patch(color=".25", label="High magnetization"),
            Patch(facecolor=".50", edgecolor="white", hatch="//", label="Base"),
        ], ncols=3, loc="lower right", frameon=False, handlelength=1.05,
                 columnspacing=.7, handletextpad=.45)
        d.set_xticks(np.arange(len(ticks)), (
            "Std.", "High", "Std.\nJ ≤ 3 T", "High\nJ ≤ 3 T",
            "Std.\nExclude\nnegative\nΔE", "High\nExclude\nnegative\nΔE",
        ))
    if publication_layout:
        for ax in axes.flat:
            ax.tick_params(axis="y", pad=6)
            ax.xaxis.labelpad = 6
            title = ax._left_title
            label = title.get_text()
            title.set_text(label[:1])
            title.set_size(18.5)
            ax.set_title(label[1:].strip(), fontsize=16.5, pad=29 if ax is a else 6)
    stem = output_stem or ("supp07_generator_physical_benchmark" if supervisor_revision
                           else "supp_generator_physical_benchmark")
    fig.savefig(output / f"{stem}.pdf", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(output / f"{stem}.png", dpi=450)
    plt.close(fig)


def main(output):
    paths = (MASTER, BUDGET, GRID, AUDIT)
    before = {p: sha256_file(p) for p in paths}
    data = pd.read_csv(MASTER, low_memory=False)
    tables = build_tables(data, pd.read_csv(BUDGET).set_index(COHORT), pd.read_csv(GRID), pd.read_csv(AUDIT))
    output.mkdir(parents=True, exist_ok=True)
    names = ("generator_physical_summary", "base_vs_adapted_physical_comparison", "physical_generator_rankings",
             "physical_rank_sensitivity", "source_quadrants", "source_threshold_grid")
    for name, table in zip(names, tables, strict=True):
        table.to_csv(output / f"{name}.csv", index=False, lineterminator="\n")
    plot(tables[0], tables[4], tables[5], tables[2], output)
    after = {p: sha256_file(p) for p in paths}
    assert before == after
    pd.DataFrame([{"input": p.as_posix(), "before_sha256": before[p], "after_sha256": after[p]}
                  for p in paths]).to_csv(output / "benchmark_input_integrity.csv", index=False, lineterminator="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--figure-only", action="store_true", help="Render from the existing benchmark CSVs")
    args = parser.parse_args()
    if args.figure_only:
        names = ("generator_physical_summary", "source_quadrants", "source_threshold_grid", "physical_generator_rankings")
        plot(*(pd.read_csv(args.output / f"{name}.csv") for name in names), args.output)
    else:
        main(args.output)

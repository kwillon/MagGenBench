"""Draw new Stage 4 research PDFs and export the data behind each panel."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter

from mvpipeline.analysis.manuscript_figure3_v2 import COHORT_LABELS, COHORT_ORDER
from mvpipeline.analysis.publication_style import ADAPTED_HATCH, apply_publication_style, cohort_color, is_adapted
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR
from mvpipeline.thermodynamics.stage4_statistics import JOINT_THRESHOLDS, POLARIZATION_THRESHOLDS, THRESHOLDS

COLORS = {"a": "#537286", "b": "#BD6C56"}
MODE = {"a": "Mode A", "b": "Mode B"}
LABELS = [COHORT_LABELS[key].replace("\n", " ") for key in COHORT_ORDER]
POS = np.arange(len(COHORT_ORDER))
MOMENT = "predicted_volumetric_magnetization_kA_m"
POLARIZATION = "predicted_magnetic_polarization_T"
STATUSES = {"ok": "Complete", "approximate": "Approximate", "missing_elemental_reference": "Missing elemental",
            "missing_candidate_energy": "Missing candidate energy", "unsupported_composition": "Unsupported composition",
            "phase_diagram_error": "Solver error", "energy_unit_mismatch": "Energy unit error",
            "incomplete_reference": "Incomplete without score"}
STATUS_COLORS = dict(zip(STATUSES, ("#537286", "#DDAA4F", "#A94F4B", "#666666", "#89A08A",
                                    "#896F9D", "#CD8B61", "#758695"), strict=True))


def distance(mode, kind="screening"):
    return f"mode_{mode}_{kind}_hull_distance_eV_per_atom"


def status(mode):
    return f"mode_{mode}_calculation_status"


def cdf(values):
    x, counts = np.unique(np.asarray(values), return_counts=True)
    return pd.DataFrame({"x": x, "cdf": np.cumsum(counts) / len(values)})


def save(output, name, fig, panels):
    for panel, values in panels.items():
        values.to_csv(output / "source_tables" / f"{name}_{panel}.csv", index=False, lineterminator="\n")
    fig.savefig(output / f"{name}.pdf", dpi=300, metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(output / f"{name}.png", dpi=150)
    plt.close(fig)


def box_by_cohort(ax, data, field, xlabel):
    plot = ax.boxplot([data.loc[data.analysis_cohort.eq(key), field].dropna() for key in COHORT_ORDER],
                      orientation="horizontal", tick_labels=LABELS, showfliers=False,
                      patch_artist=True, medianprops={"color": "#292D31", "linewidth": 1.2})
    for box, cohort in zip(plot["boxes"], COHORT_ORDER, strict=True):
        box.set_facecolor(cohort_color(cohort))
        box.set_alpha(.72)
        if is_adapted(cohort):
            box.set_hatch(ADAPTED_HATCH)
    ax.invert_yaxis()
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", alpha=.2)


def primary_yield(joint):
    return joint.loc[joint.magnetization_variant.eq("signed") & joint.negative_signed_policy.eq("include")
                     & joint.hull_threshold_meV.eq(50) & joint.polarization_threshold_T.eq(.5)
                     & joint.denominator_type.eq("generated")]


def physical_figure(output, data, paired, joint):
    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(13.2, 9.1), layout="constrained")
    tables = []
    for mode in MODE:
        values = cdf(1000 * paired[distance(mode)])
        a.step(values.x, values.cdf, where="post", color=COLORS[mode], lw=1.9, label=MODE[mode])
        tables.append(values.assign(mode=mode, n=len(paired)).rename(columns={"x": "screening_meV_per_atom"}))
    a.set(xscale="symlog", title="A  Screening distance distributions",
          xlabel="Screening distance (meV/atom)", ylabel="Cumulative fraction")
    a.set_xscale("symlog", linthresh=25)
    a.set_xlim(left=0)
    a.legend(title="Matched complete rows", loc="lower right")
    box_by_cohort(b, data, MOMENT, "Signed volumetric magnetization (kA/m)")
    b.set_title("B  Predicted volumetric magnetization")
    x = 1000 * paired[distance("b")]
    c.scatter(x, paired[POLARIZATION], c=[cohort_color(key) for key in paired.analysis_cohort],
              s=6, alpha=.23, linewidths=0, rasterized=True)
    c.axvline(50, color=".4", linestyle=":", linewidth=1)
    c.axhline(.5, color=".4", linestyle=":", linewidth=1)
    c.set_xscale("symlog", linthresh=25)
    c.set_xlim(left=0)
    c.set(title="C  Energy and magnetic polarization", xlabel="Mode B screening distance (meV/atom)",
          ylabel="Signed magnetic polarization (T)")
    yields = primary_yield(joint)
    for mode, offset in (("a", -.18), ("b", .18)):
        group = yields.loc[yields["mode"].eq(mode)].set_index("analysis_cohort").loc[list(COHORT_ORDER)]
        lo, hi = group.yield_lower.to_numpy(), group.yield_upper.to_numpy()
        d.barh(POS + offset, lo, height=.34, color=COLORS[mode], label=MODE[mode])
        d.errorbar(lo, POS + offset, xerr=np.array([np.zeros(len(lo)), hi - lo]), fmt="none", ecolor=".28",
                   elinewidth=.8, capsize=2)
    d.set_yticks(POS, LABELS)
    d.invert_yaxis()
    d.xaxis.set_major_formatter(PercentFormatter(xmax=1))
    d.set(title="D  Qualified yield at 50 meV/atom and 0.5 T", xlabel="Fraction of generated candidates")
    d.legend(loc="lower right")
    save(output, "physical_evaluation", fig, {
        "a_cdf": pd.concat(tables),
        "b_magnetization": data[["structure_id", "analysis_cohort", MOMENT]],
        "c_joint": paired[["structure_id", "analysis_cohort", distance("b"), POLARIZATION]],
        "d_yield": yields,
    })


def evaluator_figure(output, paired, coverage, rankings):
    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(13.2, 9.1), layout="constrained")
    pair = paired[["structure_id", "analysis_cohort", "chemical_system", distance("a", "signed"),
                   distance("b", "signed"), distance("a"), distance("b")]].copy()
    x, y = 1000 * pair[distance("a", "signed")], 1000 * pair[distance("b", "signed")]
    extent = [min(x.min(), y.min()), max(x.max(), y.max())]
    a.plot(extent, extent, color=".4", ls=":", linewidth=1)
    a.scatter(x, y, s=6, color=COLORS["a"], alpha=.22, linewidths=0, rasterized=True)
    a.set(xlabel="Mode A signed distance (meV/atom)", ylabel="Mode B signed distance (meV/atom)",
          title="A  Paired hull evaluators")
    a.set_xscale("symlog", linthresh=25)
    a.set_yscale("symlog", linthresh=25)
    pair["signed_b_minus_a_meV_per_atom"] = y - x
    box_by_cohort(b, pair, "signed_b_minus_a_meV_per_atom", "Signed distance difference B minus A (meV/atom)")
    b.axvline(0, ls=":", color=".4", linewidth=1)
    b.set_title("B  Signed difference by cohort")
    legend = ("Both qualify", "A only", "B only", "Neither qualifies")
    colors = ("#7D9279", COLORS["a"], COLORS["b"], "#C6C8CA")
    confusion = []
    for t in THRESHOLDS:
        aa, bb = pair[distance("a")].lt(t / 1000), pair[distance("b")].lt(t / 1000)
        for name, mask in zip(legend, (aa & bb, aa & ~bb, ~aa & bb, ~aa & ~bb), strict=True):
            confusion.append({"threshold_meV_per_atom": t, "classification": name, "n": int(mask.sum()),
                              "fraction": float(mask.mean())})
    confusion = pd.DataFrame(confusion)
    bottom = np.zeros(len(THRESHOLDS))
    for name, color in zip(legend, colors, strict=True):
        fraction = confusion.loc[confusion.classification.eq(name), "fraction"].to_numpy()
        c.bar([str(t) for t in THRESHOLDS], fraction, bottom=bottom, label=name, color=color, width=.62)
        bottom += fraction
    c.set(title="C  Threshold classification", xlabel="Strict screening threshold (meV/atom)", ylabel="Matched fraction")
    c.yaxis.set_major_formatter(PercentFormatter(xmax=1))
    c.legend(loc="upper center", bbox_to_anchor=(.5, -.15), ncols=2)
    ranks = rankings.loc[rankings.level.eq("cohort")
                         & rankings.metric.eq("matched_median_screening_eV_per_atom")].pivot(
                             index="group", columns="mode", values="rank"
                         ).rename(columns={"a": "rank_a", "b": "rank_b"})
    matrix = coverage.pivot(index="analysis_cohort", columns="mode", values="complete")
    qc = coverage.loc[coverage["mode"].eq("a")].set_index("analysis_cohort").qc
    fractions = matrix.div(qc, axis=0).loc[list(COHORT_ORDER)].join(ranks)
    for mode, marker in (("a", "o"), ("b", "s")):
        d.scatter(fractions[mode], POS, color=COLORS[mode], s=30, marker=marker, label=MODE[mode])
    for i, row in enumerate(fractions.itertuples()):
        labels = [str(int(rank)) if np.isfinite(rank) else "n/a" for rank in (row.rank_a, row.rank_b)]
        d.text(1.03, i, " to ".join(labels), va="center", fontsize=9)
    d.text(1.03, -.85, "Rank A to B", fontsize=9, va="center")
    d.set_yticks(POS, LABELS)
    d.set_ylim(len(POS) - .4, -1.25)
    d.set_xlim(0, 1.22)
    d.set_xticks([0, .25, .5, .75, 1])
    d.xaxis.set_major_formatter(PercentFormatter(xmax=1))
    d.legend(loc="lower left")
    d.set(title="D  Coverage and matched median rank", xlabel="Complete fraction of QC candidates")
    save(output, "hull_evaluator_comparison", fig, {"a_pairs": pair, "b_differences": pair[
        ["structure_id", "analysis_cohort", "signed_b_minus_a_meV_per_atom"]], "c_confusion": confusion,
        "d_coverage_ranks": fractions.rename(columns={"a": "complete_fraction_a", "b": "complete_fraction_b"}).reset_index()})


def complexity_figure(output, data):
    complexity = []
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.3), layout="constrained")
    for ax, mode in zip(axes, MODE):
        counts = pd.crosstab(data.n_elements, data[status(mode)]).sort_index()
        for el, row in counts.iterrows():
            complexity.extend({"n_elements": el, "mode": mode, "status": column, "n": int(value),
                               "fraction": value / row.sum()} for column, value in row.items())
        bottom = np.zeros(len(counts))
        for column in STATUSES:
            if column not in counts:
                continue
            fraction = counts[column] / counts.sum(axis=1)
            ax.bar(counts.index, fraction, bottom=bottom, color=STATUS_COLORS[column], label=STATUSES[column])
            bottom += fraction
        ax.set(title=MODE[mode], xlabel="Elements in candidate", ylabel="Fraction of QC candidates",
               xticks=counts.index)
        ax.yaxis.set_major_formatter(PercentFormatter(xmax=1))
    axes[1].legend(loc="upper center", bbox_to_anchor=(.5, -.18), ncols=2)
    save(output, "reference_coverage_by_complexity", fig, {"coverage": pd.DataFrame(complexity)})


def magnetization_figure(output, statistics):
    fig, axes = plt.subplots(1, 3, figsize=(14.3, 5.5), layout="constrained")
    mag = statistics.loc[statistics.metric.isin(("volumetric_magnetization_kA_m", "mass_magnetization_A_m2_kg",
                                                "polarization_T"))]
    variants = {"signed": ("Signed", "o", "#537286"), "magnitude": ("Magnitude", "^", "#A94F4B"),
                "clipped": ("Clipped at zero", "s", "#DDAA4F")}
    for (metric, label), ax in zip((
        ("volumetric_magnetization_kA_m", "Volume (kA/m)"),
        ("mass_magnetization_A_m2_kg", "Mass (A m²/kg)"), ("polarization_T", "Polarization (T)"),
    ), axes):
        for j, (variant, item) in enumerate(variants.items()):
            group = mag.loc[mag.metric.eq(metric) & mag.variant.eq(variant)].set_index("analysis_cohort").loc[list(COHORT_ORDER)]
            ax.errorbar(group["median"], POS + (j - 1) * .19,
                        xerr=[group["median"] - group.q25, group.q75 - group["median"]],
                        color=item[2], fmt=item[1], linestyle="none", markersize=4, label=item[0])
        ax.set_yticks(POS, LABELS if ax is axes[0] else [""] * len(POS))
        ax.invert_yaxis()
        ax.set_xlabel(label)
    axes[-1].legend(loc="lower right")
    save(output, "magnetization_sign_sensitivity", fig, {"quartiles": mag})


def supplemental(output, data, joint, statistics, pareto):
    complexity_figure(output, data)
    magnetization_figure(output, statistics)
    fig, ax = plt.subplots(figsize=(7.6, 4.8), layout="constrained")
    cdf_rows = []
    for tag, label, col in (("ok", "Complete", COLORS["a"]), ("approximate", "Approximate", COLORS["b"])):
        values = 1000 * data.loc[data[status("b")].eq(tag), distance("b")].dropna()
        if len(values):
            table = cdf(values).assign(pool=tag, n=len(values)).rename(columns={"x": "screening_meV_per_atom"})
            ax.step(table.screening_meV_per_atom, table.cdf, where="post", color=col, label=f"{label} (n={len(values):,})")
            cdf_rows.append(table)
    ax.set_xscale("symlog", linthresh=25)
    ax.set_xlim(left=0)
    ax.set(title="Mode B reference coverage", xlabel="Screening distance (meV/atom)", ylabel="Cumulative fraction")
    ax.legend()
    save(output, "complete_and_incomplete_pools", fig, {"cdf": pd.concat(cdf_rows)})

    grid = joint.loc[joint.magnetization_variant.eq("signed") & joint.negative_signed_policy.eq("include")
                     & joint.denominator_type.eq("generated")].groupby(
                         ["mode", "hull_threshold_meV", "polarization_threshold_T"], as_index=False
                     )[["qualified", "denominator", "unresolved_possible_qualifiers"]].sum()
    grid["yield_lower_percent"] = 100 * grid.qualified / grid.denominator
    grid["yield_upper_percent"] = 100 * (grid.qualified + grid.unresolved_possible_qualifiers) / grid.denominator
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4), layout="constrained")
    vmax = grid.yield_lower_percent.max()
    for ax, mode in zip(axes, MODE):
        tab = grid.loc[grid["mode"].eq(mode)].pivot(index="polarization_threshold_T",
             columns="hull_threshold_meV", values="yield_lower_percent").loc[list(POLARIZATION_THRESHOLDS), list(JOINT_THRESHOLDS)]
        im = ax.imshow(tab, cmap="YlGnBu", vmin=0, vmax=vmax, aspect="auto")
        for i, j in np.ndindex(tab.shape):
            value = tab.iloc[i, j]
            ax.text(j, i, f"{value:.2f}", ha="center", va="center", color="white" if value > .55 * vmax else "#252A2D")
        ax.set(xticks=range(len(JOINT_THRESHOLDS)), xticklabels=JOINT_THRESHOLDS,
               yticks=range(len(POLARIZATION_THRESHOLDS)), yticklabels=POLARIZATION_THRESHOLDS,
               title=MODE[mode], xlabel="Screening threshold (meV/atom)", ylabel="Polarization threshold (T)")
    fig.colorbar(im, ax=axes, label="Lower qualified yield (% generated)")
    save(output, "joint_threshold_sensitivity", fig, {"thresholds": grid})

    fig, ax = plt.subplots(figsize=(7.6, 4.8), layout="constrained")
    frontier = pareto.loc[pareto.front_group.eq("all") & pareto.variant.eq("signed")]
    for mode in MODE:
        values = frontier.loc[frontier["mode"].eq(mode)].sort_values("screening_eV_per_atom")
        ax.plot(1000 * values.screening_eV_per_atom, values.polarization_T, marker="o", color=COLORS[mode],
                label=MODE[mode], linewidth=1.4)
    ax.set(title="Matched complete Pareto fronts", xlabel="Screening distance (meV/atom)",
           ylabel="Signed magnetic polarization (T)")
    ax.set_xscale("symlog", linthresh=25)
    ax.set_xlim(left=0)
    ax.legend()
    save(output, "stability_magnetization_pareto", fig, {"frontier": frontier})


def population_shift_figure(output, shifts):
    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(12, 7.5), layout="constrained")
    generators = list(dict.fromkeys(shifts.generator))
    positions = np.arange(len(generators))
    panels = {}
    for panel, ax, metric, label, title in (
        ("a", a, "dxmag_moment_muB_per_formula_unit", "Median change (μB/f.u.)", "A  Predicted moment"),
        ("b", b, "volumetric_magnetization_kA_m", "Median change (kA/m)", "B  Volumetric magnetization"),
    ):
        selected = shifts.loc[shifts.metric.eq(metric)].set_index("generator").loc[generators]
        ax.barh(positions, selected.adapted_minus_base, height=.55,
                color=[cohort_color(cohort) for cohort in selected.base_cohort])
        ax.set(xlabel=label, title=title)
        panels[panel] = selected.reset_index()
    for panel, ax, mask, label, title, scale in (
        ("c", c, shifts.metric.eq("screening_meV_per_atom"), "Median change (meV/atom)",
         "C  Matched complete screening distance", 1),
        ("d", d, shifts.metric.eq("joint_yield_50meV_0p5T") & shifts.scope.eq("generated"),
         "Change in lower yield (percentage points)", "D  Qualified yield per generated candidate", 100),
    ):
        panels[panel] = shifts.loc[mask]
        for mode, offset in (("a", -.19), ("b", .19)):
            selected = panels[panel].loc[panels[panel]["mode"].eq(mode)].set_index("generator").loc[generators]
            ax.barh(positions + offset, scale * selected.adapted_minus_base, height=.34,
                    color=COLORS[mode], label=MODE[mode])
        ax.set(xlabel=label, title=title)
        ax.legend()
        if panel == "c":
            ax.set_xscale("symlog", linthresh=25)
    for ax in (a, b, c, d):
        ax.axvline(0, linestyle=":", color=".4", linewidth=1)
        ax.set_yticks(positions, generators)
        ax.invert_yaxis()
    save(output, "base_vs_adapted_physical_changes", fig, panels)


def main():
    apply_publication_style()
    stage = OUTPUT_DIR / "stage4"
    output = stage / "figures"
    (output / "source_tables").mkdir(parents=True, exist_ok=True)
    data = pd.read_csv(stage / "physical_properties_full.csv", low_memory=False)
    paired = data.loc[data[status("a")].eq("ok") & data[status("b")].eq("ok")]
    coverage, joint, stats, ranking, pareto = (pd.read_csv(stage / f"{name}.csv") for name in (
        "physical_coverage_by_cohort", "joint_candidate_yield", "physical_statistics_by_cohort",
        "ranking_sensitivity", "pareto_candidates",
    ))
    physical_figure(output, data, paired, joint)
    evaluator_figure(output, paired, coverage, ranking)
    supplemental(output, data, joint, stats, pareto)
    population_shift_figure(output, pd.read_csv(stage / "base_vs_adapted_shifts.csv"))


if __name__ == "__main__":
    main()

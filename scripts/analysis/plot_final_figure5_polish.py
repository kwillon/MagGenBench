"""Polish the minimal Figure 5 and reuse the audited evaluator panel tables."""

import argparse
from pathlib import Path
from shutil import copyfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter
import numpy as np
import pandas as pd

from mvpipeline.analysis.publication_style import GENERATOR_COLORS

from plot_publication_physical_redesign import (
    BASE, COHORT, COHORT_ORDER, COHORTS, COLORS, FAMILY, GROUPS, ID, OUT as REDESIGN, PA, PB, POL, SCREEN,
    SIGNED, STAGE, export, grid, panel, span, style,
)

OUT = BASE / "publication_polish"
B_SCREEN = "screening_b_meV_per_atom"
FOCUS_X = (0, 7000)
FOCUS_Y = (-.05, 3)
SCREEN_THRESHOLD = 50
POL_THRESHOLD = .5
REF_CMAP = LinearSegmentedColormap.from_list(
    # Exact reference palette from the selected S3 renderer.
    "paper_reference", ["#F5F6F4", "#CAD3CB", "#7C9F90", "#3F6A5A"])
SUPP = "hull_evaluator_comparison_redesign"


def paired_points():
    df = pd.read_csv(STAGE / "physical_properties_full.csv")
    paired = df.loc[df.mode_a_calculation_status.eq("ok") & df.mode_b_calculation_status.eq("ok"),
                    [ID, COHORT, "generator", "chemical_system", POL, *[
                        f"mode_{m}_{key}" for m in "ab" for key in (SIGNED, SCREEN, "reference_coverage")]]].copy()
    if len(paired) != 11211 or not paired[ID].is_unique or not paired[COHORT].map(FAMILY).eq(paired.generator).all():
        raise ValueError("Figure 5 requires the frozen paired complete population")
    for mode, signed in (("a", PA), ("b", PB)):
        paired[signed] = paired[f"mode_{mode}_{SIGNED}"] * 1000
        paired[f"screening_{mode}_meV_per_atom"] = paired[f"mode_{mode}_{SCREEN}"] * 1000
        np.testing.assert_allclose(paired[signed].clip(lower=0), paired[f"screening_{mode}_meV_per_atom"], atol=1e-9)
    paired["in_focus_hull"] = paired[B_SCREEN].between(*FOCUS_X)
    paired["in_focus_polarization"] = paired[POL].between(*FOCUS_Y)
    paired["shown_in_focus"] = paired.in_focus_hull & paired.in_focus_polarization
    return paired


def draw_cloud(ax, source, x, visible, *, family=None, model_colors=COLORS, clip_shift=False):
    model = source if family is None else source.loc[source.generator.eq(family)]
    medians = []
    for key, cohort in model.groupby(COHORT, sort=False):
        ft = COHORT_ORDER.index(key) % 2
        color = model_colors[FAMILY[key]]
        points = cohort.loc[visible.reindex(cohort.index)]
        sparse = family == "CrystaLLM"
        ax.scatter(points[x], points[POL], s=12 if sparse else 8,
                   marker="^" if ft else "o", color=color, alpha=.68 if sparse else .47,
                   linewidths=0, rasterized=True, zorder=2)
        median = (cohort[x].median(), cohort[POL].median())
        ax.scatter(*median, s=65, marker="D", zorder=5, facecolor=color if ft else "white",
                   edgecolor="black" if ft else color, linewidth=.6 if ft else 1.5)
        medians.append((ft, median))
    if family:
        medians.sort(key=lambda row: row[0])
        shift = ax.annotate("", xy=medians[1][1], xytext=medians[0][1], zorder=4,
                            arrowprops={"arrowstyle": "->", "lw": 1.8, "color": "black", "clip_on": True})
        if clip_shift:
            shift.arrow_patch.set_clip_path(ax.patch)


def figure5(folder, paired, *, focused=True, shade=False, release_labels=False, quadrants=None,
            full_screening=False, view_bounds=None, screening_guides=None, name=None,
            publication_layout=False):
    model_colors = GENERATOR_COLORS if release_labels else COLORS
    fig = plt.figure(figsize=(16, 11.5))
    spec = fig.add_gridspec(3, 12, height_ratios=(1.16, 1, 1), left=.075, right=.982, bottom=.073, top=.912,
                           hspace=.29, wspace=.26)
    a = fig.add_subplot(spec[0, :])
    sub = [fig.add_subplot(spec[1, 4*i:4*i+4]) for i in range(3)]
    sub += [fig.add_subplot(spec[2, j:j+4]) for j in (2, 6)]
    panel(a, "A")
    for axs, group, letter in zip(sub, GROUPS, "BCDEF", strict=True):
        panel(axs, f"{letter}  {group}")

    x = B_SCREEN if focused else PB
    windowed = focused and not full_screening
    visible = paired.shown_in_focus if windowed else pd.Series(True, index=paired.index)
    xlim = FOCUS_X if windowed else span(paired[x], .025)
    if full_screening:
        xlim = (0, xlim[1])
    ylim = FOCUS_Y if windowed else span(paired[POL], .035)
    if view_bounds:
        xlim, ylim = view_bounds
        visible = paired[x].between(*xlim) & paired[POL].between(*ylim)
    hull_threshold, pol_threshold = quadrants or screening_guides or (SCREEN_THRESHOLD, POL_THRESHOLD)
    for ax, family in zip([a, *sub], [None, *GROUPS], strict=True):
        ax.set_xscale("symlog", base=10, linthresh=50 if focused else 25, linscale=1)
        ax.set(xlim=xlim, ylim=ylim)
        if focused:
            ticks = sorted({0, 50, 100, 500, 1000, 5000, hull_threshold})
            if not windowed:
                ticks = [0, 25, 100, 500, 1000, 5000]
            ticks = [tick for tick in ticks if xlim[0] <= tick <= xlim[1]]
            ax.set_xticks(ticks, [f"{x:,}" for x in ticks])
            yticks = [0, .5, 1, 2, 3] if windowed else [0, 1.5, 3, 5, 10]
            if view_bounds:
                yticks = sorted(set(yticks) | {pol_threshold})
            ax.set_yticks([tick for tick in yticks if ylim[0] <= tick <= ylim[1]])
        if quadrants:
            draw_quadrants(ax, xlim, ylim, hull_threshold, pol_threshold,
                           fontsize=(12.5 if view_bounds or not full_screening else 11)
                           if publication_layout else 9,
                           fourth_offset=16 if publication_layout and family == "Con-CDVAE"
                           and pol_threshold == .5 else 5)
        elif shade:
            ax.fill_between([0, hull_threshold], pol_threshold, ylim[1], color=".35", alpha=.095, lw=0, zorder=0)
        ax.axvline(hull_threshold, color=".32", ls=":", lw=.95, zorder=1)
        ax.axhline(pol_threshold, color=".32", ls=":", lw=.95, zorder=1)
        if not focused:
            ax.axvline(0, color=".40", lw=.7, zorder=1)
        draw_cloud(ax, paired, x, visible, family=family, model_colors=model_colors,
                   clip_shift=publication_layout)
        grid(ax)
    for ax in (sub[1], sub[2], sub[4]):
        ax.tick_params(axis="y", labelleft=False)
    for ax in sub[:3]:
        ax.tick_params(axis="x", labelbottom=False)
    handles = [Line2D([], [], ls="", marker="o", color=model_colors[g], label=g) for g in GROUPS]
    handles += [Line2D([], [], ls="", marker="o", color=".2", label="Base"),
                Line2D([], [], ls="", marker="^", color=".2", label="FT / Refined"),
                Line2D([], [], ls="", marker="D", color=".2", markerfacecolor="white", label="Base median"),
                Line2D([], [], ls="", marker="D", color=".2", label="FT / Refined median")]
    fig.legend(handles=handles, ncols=len(handles), frameon=False, loc="upper center",
               bbox_to_anchor=(.5, .981), **({"fontsize": 13.5, "columnspacing": 1.0,
                                             "handletextpad": .32} if publication_layout else {}))
    xlabel = fig.supxlabel("Predicted energy above hull (meV/atom)" if focused and release_labels else
                           ("Screening" if focused else "Signed hull") + " distance (meV/atom)", y=.023)
    ylabel = fig.supylabel("Predicted magnetic polarization (T)" if release_labels else
                           "Signed magnetic polarization (T)", x=.02)
    # Figure-level shared axis text has the same size as canonical Figure 5 axes.
    export_figure5(fig, folder, xlabel, ylabel, name or (
        "figure5_final" if shade else "figure5_final_unshaded" if focused else "figure5_full_range"),
                  publication_layout=publication_layout)


def draw_quadrants(ax, xlim, ylim, hull, polarization, *, fontsize=9, fourth_offset=5):
    for label, x, y, color in (
        ("I", (xlim[0], hull), (polarization, ylim[1]), GENERATOR_COLORS["MatterGen"]),
        ("II", (hull, xlim[1]), (polarization, ylim[1]), GENERATOR_COLORS["Con-CDVAE"]),
        ("III", (xlim[0], hull), (ylim[0], polarization), GENERATOR_COLORS["Crys-JEPA"]),
        ("IV", (hull, xlim[1]), (ylim[0], polarization), "#777777"),
    ):
        ax.fill_between(x, *y, color=color, alpha=.12, lw=0, zorder=0)
        boundary = ax.transData.transform((x[0], y[1]))
        fx, fy = ax.transAxes.inverted().transform(boundary)
        ax.annotate(label, (fx, fy), xycoords="axes fraction",
                    xytext=(fourth_offset if label == "IV" else 5, -4), textcoords="offset points",
                    va="top", fontsize=fontsize, color=".27", zorder=6)


def export_figure5(fig, folder, xlabel, ylabel, name, *, publication_layout=False):
    from mvpipeline.analysis.typography import apply_ebrima_typography, prepare_figure_typography

    if publication_layout:
        apply_ebrima_typography()
        for ax in fig.axes:
            ax.tick_params(labelsize=12)
            title = ax._left_title
            label = title.get_text()
            if label:
                title.set_text(label[:1])
                title.set_size(18.5)
                ax.set_title(label[1:].strip(), loc="center", fontsize=17)
    else:
        prepare_figure_typography(fig)
    for artist in (xlabel, ylabel):
        artist.set_fontsize(15.5 if publication_layout else 11.5)
    fig.savefig(folder / f"{name}.pdf", dpi=450, metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(folder / f"{name}.png", dpi=450)
    plt.close(fig)


def render_density(ax, table, norm):
    z = table.pivot(index="y_lower", columns="x_lower", values="fraction_of_population").sort_index()
    xedges = np.r_[z.columns.to_numpy(), table.x_upper.max()]
    yedges = np.r_[z.index.to_numpy(), table.y_upper.max()]
    return ax.pcolormesh(xedges, yedges, np.ma.masked_equal(z.to_numpy(), 0), cmap=REF_CMAP, norm=norm,
                         shading="flat", rasterized=True)


def evaluator(folder, previous, full_range=False, *, model_colors=COLORS, publication_layout=False):
    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(13.2, 10.1 if publication_layout else 9.2),
                                        layout="constrained")
    a_bins = previous["a_full_mass" if full_range else "a_mass"]
    if full_range:
        a.set_xscale("symlog", linthresh=25)
        a.set_yscale("symlog", linthresh=25)
    b_bins = previous["b_mass"]
    all_bins = [previous[k] for k in ("a_mass", "a_full_mass", "b_mass")]
    denominators = {n for table in all_bins for n in table.denominator.unique()}
    if len(denominators) != 1:
        raise ValueError("Evaluator density denominators differ")
    denominator, = denominators
    for table in all_bins:
        np.testing.assert_allclose(table.fraction_of_population, table["count"]/denominator, rtol=0, atol=1e-14)
    norm = LogNorm(vmin=1/denominator, vmax=max(table.fraction_of_population.max() for table in all_bins))
    render_density(a, a_bins, norm)
    image = render_density(b, b_bins, norm)
    ax_limits = [a_bins.x_lower.min(), a_bins.x_upper.max()]
    a.plot(ax_limits, ax_limits, ls=":", lw=.8, color=".4")
    a.set(xlim=ax_limits, ylim=ax_limits, xlabel="Mode A (meV/atom)", ylabel="Mode B (meV/atom)")
    panel(a, "A  Paired signed distances")
    b.set_xscale("symlog", linthresh=25)
    b.axhline(0, color=".2", lw=.8)
    b.axhline(previous["ab_points"].b_minus_a_meV_per_atom.median(), color=".25", lw=.9, ls="--", label="Median B − A")
    b.legend(loc="lower right", frameon=False, borderaxespad=1 if publication_layout else .5)
    b.set(xlabel="Mean of A and B (meV/atom)", ylabel="B − A (meV/atom)")
    panel(b, "B  Signed difference")
    scale = fig.colorbar(image, ax=[a, b], fraction=.04, pad=.03, format=PercentFormatter(1, decimals=2))
    scale.set_label("Fraction per bin")

    thresholds = (25, 50, 100)
    base = np.zeros(3)
    for category, color, hatch in (("Both pass", "#3F6A5A", None), ("A only", "#F5F6F4", "///"), ("B only", "#CAD3CB", None)):
        values = previous["c_threshold_agreement"].loc[
            lambda v: v.classification.eq(category)].set_index("threshold_meV_per_atom").loc[list(thresholds), "fraction_any_pass"]
        c.bar(range(3), values, bottom=base, color=color, edgecolor=".27", lw=.6, width=.66, hatch=hatch, label=category)
        base += values.to_numpy()
    denominators = previous["c_threshold_agreement"].groupby("threshold_meV_per_atom").any_pass.first()
    ticks = [f"{threshold}\n(n = {denominators[threshold]:,})" for threshold in thresholds]
    c.set(xticks=range(3), xticklabels=ticks, ylim=(0, 1), xlabel="Strict threshold (meV/atom)",
          ylabel="Fraction passing either mode")
    c.yaxis.set_major_formatter(PercentFormatter(1))
    c.legend(ncols=3, loc="upper center",
             bbox_to_anchor=(.5, -.20 if publication_layout else -.18), frameon=False)
    panel(c, "C  Threshold agreement")
    coverage = previous["d_coverage"]
    for i, key in enumerate(COHORT_ORDER):
        row = coverage.loc[coverage[COHORT].eq(key)].set_index("mode").fraction
        color = model_colors[FAMILY[key]]
        d.plot([row.a, row.b], [i, i], color=color, lw=1)
        d.scatter(row.a, i, s=41, facecolors="white", edgecolors=color, lw=1.05, zorder=3)
        d.scatter(row.b, i, s=20, color=color, zorder=4)
    d.set(xlim=(0, 1.04), ylim=(9.6, -.6), xlabel="Complete fraction of QC", yticks=range(10), yticklabels=COHORTS.values())
    d.xaxis.set_major_formatter(PercentFormatter(1))
    d.legend(handles=[Line2D([], [], marker="o", mfc="white", color=".25", ls="", label="Mode A"),
                      Line2D([], [], marker="o", color=".25", ls="", label="Mode B")], loc="lower left", frameon=False)
    grid(d)
    panel(d, "D  Reference coverage")
    name = "hull_evaluator_polished_full_range" if full_range else "hull_evaluator_polished"
    if publication_layout:
        from mvpipeline.analysis.typography import apply_ebrima_typography
        apply_ebrima_typography()
        fig.get_layout_engine().set(w_pad=.16, h_pad=.12, wspace=.06, hspace=.06)
        for ax in (a, b, c, d):
            ax.tick_params(labelsize=12, pad=5)
            ax.xaxis.label.set_size(15)
            ax.yaxis.label.set_size(15)
            ax.xaxis.labelpad = ax.yaxis.labelpad = 7
            title = ax._left_title
            title.set_size(17)
            title.set_fontweight("normal")
            if ax.get_legend():
                for artist in ax.get_legend().get_texts():
                    artist.set_size(13)
        d.tick_params(axis="y", labelsize=11.5, pad=7)
        scale.ax.tick_params(labelsize=12, pad=5)
        scale.ax.yaxis.label.set_size(15)
        with plt.rc_context({"savefig.bbox": None}):
            fig.savefig(folder / f"{name}.pdf", dpi=450,
                        metadata={"CreationDate": None, "ModDate": None})
        plt.close(fig)
    else:
        export(fig, folder, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    parser.add_argument("--publication-review", action="store_true", help="Export the selected shaded and full-range editions")
    args = parser.parse_args()
    folder = args.output_dir
    sources = folder / "source_tables"
    sources.mkdir(parents=True, exist_ok=True)
    style()
    paired = paired_points()
    paired.to_csv(sources / "figure5_plot_points.csv", index=False, lineterminator="\n")
    fields = ["shown_in_focus", "in_focus_hull", "in_focus_polarization"]
    summary = paired.groupby([COHORT, "generator"])[fields].sum()
    summary["complete_count"] = paired.groupby([COHORT, "generator"]).size()
    summary["outside_focus"] = summary.complete_count - summary.shown_in_focus
    flags = paired.assign(outside_hull_only=~paired.in_focus_hull & paired.in_focus_polarization,
                          outside_polarization_only=paired.in_focus_hull & ~paired.in_focus_polarization,
                          outside_both=~paired.in_focus_hull & ~paired.in_focus_polarization)
    summary = summary.join(flags.groupby([COHORT, "generator"])[
        ["outside_hull_only", "outside_polarization_only", "outside_both"]].sum())
    summary.to_csv(sources / "figure5_display_counts.csv", lineterminator="\n")
    medians = paired.groupby([COHORT, "generator"])[[PA, PB, B_SCREEN, POL]].median()
    medians.to_csv(sources / "figure5_medians.csv", lineterminator="\n")
    editions = [(True, True), (False, False)]
    if not args.publication_review:
        editions.insert(1, (True, False))
    for focus, shade in editions:
        figure5(folder, paired, focused=focus, shade=shade)
    prev = {}
    for part in ("a_mass", "b_mass", "ab_points", "c_threshold_agreement", "d_coverage"):
        path = REDESIGN / "source_tables" / f"{SUPP}_{part}.csv"
        copyfile(path, sources / f"evaluator_{part}.csv")
        prev[part] = pd.read_csv(path)
    full = REDESIGN / "source_tables/hull_pattern_diagnostics_d_mass.csv"
    copyfile(full, sources / "evaluator_a_full_mass.csv")
    prev["a_full_mass"] = pd.read_csv(full)
    evaluator(folder, prev)
    evaluator(folder, prev, full_range=True)


if __name__ == "__main__":
    main()

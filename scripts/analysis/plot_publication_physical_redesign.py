"""Render the two Figure 5 alternatives, evaluator supplement and hull diagnostics."""

import argparse
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, LogNorm
from matplotlib.lines import Line2D
from matplotlib.scale import SymmetricalLogTransform
from matplotlib.ticker import PercentFormatter
import numpy as np
import pandas as pd

from audit_publication_hull_patterns import BASE, STAGE, OUT, ID, COHORT, SIGNED, SCREEN
from mvpipeline.analysis.figure5_overlap import (
    SlicedW1, bin_indices, common_edges, fixed_directions, histogram_mass, overlap, standardize,
)
from mvpipeline.analysis.manuscript_figure3_v2 import COHORT_ORDER
from mvpipeline.analysis.manuscript_figure5_v2 import HISTORICAL_COLORS
from mvpipeline.analysis.typography import prepare_figure_typography

COLORS = HISTORICAL_COLORS
GROUPS = list(COLORS)
COHORTS = dict(zip(COHORT_ORDER, (label for group in GROUPS
              for label in (group + " Base", group + (" Refined" if group == "Crys-JEPA" else " FT"))), strict=True))
FAMILY = dict(zip(COHORT_ORDER, np.repeat(GROUPS, 2), strict=True))
PA = "d_a_meV_per_atom"
PB = "d_b_meV_per_atom"
POL = "predicted_magnetic_polarization_T"
HULL_LINEAR = 25
POL_LINEAR = .25
FOCUS = (-100, 250)
DENSITY_GRAYS = ListedColormap(matplotlib.colormaps["Greys"](np.linspace(.24, .95, 256)))


def style():
    plt.rcdefaults()
    plt.rcParams.update({"font.size": 10, "axes.linewidth": .8, "axes.axisbelow": True,
                         "figure.dpi": 160, "savefig.dpi": 450, "figure.facecolor": "white",
                         "axes.facecolor": "white", "svg.fonttype": "none", "pdf.fonttype": 42})


def export(fig, folder, name, source=None):
    if source:
        for panel, frame in source.items():
            frame.to_csv(folder / "source_tables" / f"{name}_{panel}.csv", index=False, lineterminator="\n")
    prepare_figure_typography(fig)
    fig.savefig(folder / f"{name}.pdf", dpi=450, bbox_inches="tight", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(folder / f"{name}.png", dpi=450, bbox_inches="tight")
    plt.close(fig)


def sym_transform(linthresh):
    return SymmetricalLogTransform(10, linthresh, 1)


def edges(values, size, linthresh=None, limits=None):
    lo, hi = limits if limits is not None else span(values, .015)
    if linthresh is None:
        return np.linspace(lo, hi, size + 1)
    transform = sym_transform(linthresh)
    return transform.inverted().transform(np.linspace(*transform.transform([lo, hi]), size + 1))


def span(values, margin):
    lo, hi = float(np.min(values)), float(np.max(values))
    padding = margin * (hi - lo)
    return lo - padding, hi + padding


def grid(ax):
    ax.grid(alpha=.15, linewidth=.6)


def panel(ax, title):
    ax.set_title(title, loc="left")


def histmass(ax, x, y, xedges, yedges):
    counts = np.histogram2d(x, y, bins=(xedges, yedges))[0]
    data = counts / len(x)
    image = ax.pcolormesh(xedges, yedges, np.ma.masked_equal(data.T, 0), cmap=DENSITY_GRAYS,
                          norm=LogNorm(vmin=1 / len(x), vmax=data.max()), shading="flat", rasterized=True)
    ix, iy = np.indices(counts.shape)
    table = pd.DataFrame({
        "x_lower": xedges[ix.ravel()], "x_upper": xedges[ix.ravel() + 1],
        "y_lower": yedges[iy.ravel()], "y_upper": yedges[iy.ravel() + 1],
        "count": counts.ravel().astype(int), "fraction_of_population": data.ravel(), "denominator": len(x),
    })
    return image, table


def joint_axes(ax, xbounds, ybounds, *, symlog_y=False, guides=True):
    ax.set_xscale("symlog", linthresh=HULL_LINEAR)
    if symlog_y:
        ax.set_yscale("symlog", linthresh=POL_LINEAR)
    ax.set(xlim=xbounds, ylim=ybounds, xlabel="Signed hull distance (meV/atom)", ylabel="Signed polarization (T)")
    if guides:
        ax.axvline(0, lw=.7, color=".5")
        ax.axvline(50, lw=.8, ls=":", color=".35")
        ax.axhline(.5, lw=.8, ls=":", color=".35")


def clouds(ax, rows, x=PB, *, median=True, marker_size=8, labels=False):
    for i, key in enumerate(COHORT_ORDER):
        subset = rows.loc[rows[COHORT].eq(key)]
        if subset.empty:
            continue
        color = COLORS[FAMILY[key]]
        ax.scatter(subset[x], subset[POL], s=marker_size, marker="^" if i % 2 else "o", color=color,
                   linewidths=0, alpha=.18, rasterized=True, label=COHORTS[key] if labels else None)
        if median:
            ax.scatter(subset[x].median(), subset[POL].median(), s=65, marker="D", zorder=5,
                       facecolor=color if i % 2 else "white", edgecolor="black" if i % 2 else color,
                       linewidth=.6 if i % 2 else 1.5)


def figure5_minimal(folder, paired):
    fig = plt.figure(figsize=(16, 13), layout="constrained")
    spec = fig.add_gridspec(3, 6, height_ratios=[1.5, 1, 1])
    axes = [fig.add_subplot(spec[0, :]), *[fig.add_subplot(spec[1, 2*i:2*i+2]) for i in range(3)],
            *[fig.add_subplot(spec[2, 3*i:3*i+3]) for i in range(2)]]
    bounds = (span(paired[PB], .04), span(paired[POL], .05))
    panel(axes[0], "A  Predicted stability and magnetism")
    clouds(axes[0], paired)
    axes[0].legend(handles=[Line2D([], [], ls="", marker="o", color=COLORS[g], label=g) for g in GROUPS],
                   loc="upper center", ncol=5, frameon=True)
    median_rows = []
    for index, (group, ax) in enumerate(zip(GROUPS, axes[1:], strict=True)):
        subset = paired.loc[paired.generator.eq(group)]
        pair = subset.groupby(COHORT)[[PB, POL]].median().loc[list(COHORT_ORDER[2*index:2*index+2])]
        median_rows.append(pair.reset_index())
        clouds(ax, subset)
        ax.annotate("", xy=pair.iloc[1], xytext=pair.iloc[0],
                    arrowprops={"arrowstyle": "->", "color": "black", "lw": 1.8}, zorder=4)
        panel(ax, f"{'BCDEF'[index]}  {group}")
    for ax in axes:
        joint_axes(ax, *bounds, guides=False)
        grid(ax)
    export(fig, folder, "figure5_alternative1_minimal", {"points": paired[[ID, COHORT, "generator", PB, POL]],
                                                        "medians": pd.concat(median_rows)})


def ecdf_axes(spec, fig, paired):
    figs = spec.subgridspec(2, 3, wspace=.17, hspace=.35)
    tables = []
    for i, group in enumerate(GROUPS):
        ax = fig.add_subplot(figs[i // 3, i % 3])
        for j, key in enumerate(COHORT_ORDER[2*i:2*i+2]):
            selected = paired.loc[paired[COHORT].eq(key)]
            for mode, variable in (("A", PA), ("B", PB)):
                x, counts = np.unique(selected[variable].clip(lower=0), return_counts=True)
                y = np.cumsum(counts) / len(selected)
                # Plot the right-continuous CDF through the focus boundary.
                interior = x <= 250
                after = (y[interior][-1] if interior.any() else 0)
                xx = np.r_[0, x[interior], 250]
                yy = np.r_[0, y[interior], after]
                ax.step(xx, yy, where="post", color=COLORS[group], lw=1.7 if j else 1.05,
                        linestyle="-" if mode == "B" else "--", alpha=1 if j else .68)
                boundary = np.searchsorted(x, 50, side="right")
                ax.scatter([50], [y[boundary - 1] if boundary else 0],
                           marker="D", s=12, color=COLORS[group], facecolor=COLORS[group] if j else "white",
                           linewidth=.75, zorder=4)
                tables.append(pd.DataFrame({COHORT: key, "mode": mode, "screening_meV_per_atom": x, "cdf": y,
                                            "denominator": len(selected)}))
        ax.set_title(group, fontsize=9)
        ax.set(xlim=(0, 250), ylim=(0, 1.04), xticks=[0, 50, 150, 250], yticks=[0, .5, 1])
        if i % 3:
            ax.set_yticklabels([])
        else:
            ax.set_ylabel("CDF")
        if i >= 3:
            ax.set_xlabel("Screening (meV/atom)")
        ax.axvline(50, ls=":", color=".55", linewidth=.6)
    legend = fig.add_subplot(figs[1, 2]); legend.set_axis_off()
    handles = [Line2D([], [], color=".25", lw=1.4, label="Mode B"),
               Line2D([], [], color=".25", lw=1.4, ls="--", label="Mode A"),
               Line2D([], [], color=".25", marker="D", mfc="white", ls="", label="Base"),
               Line2D([], [], color=".25", marker="D", ls="", label="FT / Refined")]
    legend.legend(handles=handles, loc="center", frameon=False, labelspacing=.8)
    return pd.concat(tables)


def magnetization(ax, data):
    quantiles = data.groupby(COHORT)[POL].quantile([.05, .25, .5, .75, .95]).unstack().loc[list(COHORT_ORDER)]
    for i, (key, row) in enumerate(quantiles.iterrows()):
        color = COLORS[FAMILY[key]]
        ax.hlines(i, row[.05], row[.95], color=color, linewidth=.9)
        ax.hlines(i, row[.25], row[.75], color=color, linewidth=3)
        ax.scatter(row[.5], i, marker="D", s=31, facecolor=color if i % 2 else "white",
                   edgecolor=color, linewidth=.9, zorder=3)
    ax.set(yticks=range(10), yticklabels=COHORTS.values(), ylim=(9.6, -.6),
           xlim=span(quantiles.to_numpy(), .045), xlabel="Signed polarization (T)")
    grid(ax)
    quantiles.columns = ["p05_T", "q25_T", "median_T", "q75_T", "p95_T"]
    return quantiles.assign(n=data[COHORT].value_counts()).reset_index()


def yield_matrix(ax, joint):
    selected = joint.loc[joint.level.eq("cohort") & joint.negative_signed_policy.eq("include") &
                         joint.population.eq("all_mode_complete")].copy()
    matrix = selected.pivot(index="group", columns="mode", values="confirmed_per_generated").loc[list(COHORT_ORDER)]
    ax.imshow(matrix, aspect="auto", vmin=0, vmax=.25, cmap="Greys", alpha=.39)
    for i, key in enumerate(COHORT_ORDER):
        for j, mode in enumerate(("a", "b")):
            row = selected.loc[selected.group.eq(key) & selected["mode"].eq(mode)].iloc[0]
            lo, hi = int(row.qualified), int(row.qualified + row.possible_unresolved)
            low, high = row.confirmed_per_generated, row.upper_per_generated
            count = str(lo) if lo == hi else f"{lo}–{hi}"
            percentage = f"{low:.2%}" if lo == hi else f"{low:.2%}–{high:.2%}"
            ax.text(j, i, f"{count} / {row.generated:,}   ({percentage})", ha="center", va="center", fontsize=9)
    ax.set(yticks=range(10), yticklabels=COHORTS.values(), xticks=[0, 1], xticklabels=["Mode A", "Mode B"])
    ax.tick_params(axis="both", length=0)
    return joint.loc[joint.level.eq("cohort")].copy()


def figure5_integrated(folder, data, paired, joint):
    fig = plt.figure(figsize=(16, 13))
    spec = fig.add_gridspec(2, 2, left=.10, right=.97, bottom=.077, top=.90, hspace=.40, wspace=.43)
    a = fig.add_subplot(spec[0, 0]); a.set_axis_off()
    a.set_title("A  Predicted thermodynamic stability", loc="left", pad=33)
    ecdf = ecdf_axes(spec[0, 0], fig, paired)
    b = fig.add_subplot(spec[0, 1]); panel(b, "B  Predicted magnetic polarization")
    intervals = magnetization(b, data)
    c = fig.add_subplot(spec[1, 0]); panel(c, "C  Joint property space")
    xedges, yedges = edges(paired[PB], 64, HULL_LINEAR), edges(paired[POL], 48, POL_LINEAR)
    image, mass = histmass(c, paired[PB], paired[POL], xedges, yedges)
    joint_axes(c, (xedges[0], xedges[-1]), (yedges[0], yedges[-1]), symlog_y=True)
    colorbar = fig.colorbar(image, ax=c, pad=.025, format=PercentFormatter(xmax=1, decimals=2), fraction=.048)
    colorbar.set_label("Fraction per bin")
    d = fig.add_subplot(spec[1, 1]); panel(d, "D  Qualified candidate yield")
    d_data = yield_matrix(d, joint)
    export(fig, folder, "figure5_alternative2_integrated",
           {"a_ecdf": ecdf, "b_intervals": intervals, "b_qc_points": data[[ID, COHORT, POL]], "c_mass": mass,
            "c_points": paired[[ID, COHORT, PB, POL]], "d_yield": d_data})


def diagnostic(folder, paired):
    x, y = paired[PA], paired[PB]
    bounds = span(np.r_[x, y], .02)
    fig, axes = plt.subplots(2, 2, figsize=(14, 10), layout="constrained")
    mass = None
    for ax, title, limit, scale in zip(
        axes.flat, ("A  Full range, linear", "B  Full range, symlog", "C  Near-hull focus, linear", "D  Full range, binned"),
        (bounds, bounds, FOCUS, bounds), ("linear", "symlog", "linear", "symlog"), strict=True,
    ):
        if ax is axes[1, 1]:
            xy = edges(np.r_[x, y], 90, HULL_LINEAR, bounds)
            image, mass = histmass(ax, x, y, xy, xy)
            fig.colorbar(image, ax=ax, format=PercentFormatter(xmax=1, decimals=2), label="Fraction per bin")
        else:
            for name in GROUPS:
                group = paired.loc[paired.generator.eq(name)]
                ax.scatter(group[PA], group[PB], s=6, color=COLORS[name], alpha=.28, linewidths=0, rasterized=True)
        ax.plot(limit, limit, lw=.7, color=".42", ls=":")
        if scale == "symlog":
            ax.set_xscale(scale, linthresh=HULL_LINEAR)
            ax.set_yscale(scale, linthresh=HULL_LINEAR)
        ax.set(xlim=limit, ylim=limit, xlabel="Mode A (meV/atom)", ylabel="Mode B (meV/atom)")
        panel(ax, title)
    export(fig, folder, "hull_pattern_diagnostics", {"points": paired[[ID, COHORT, "generator", PA, PB]],
                                                      "d_mass": mass})

    fig, axes = plt.subplots(2, 3, figsize=(15, 9), layout="constrained", sharex=True, sharey=True)
    for name, ax in zip(GROUPS, axes.flat):
        group = paired.loc[paired.generator.eq(name)]
        ax.scatter(group[PA], group[PB], s=7, alpha=.35, c=COLORS[name], linewidths=0, rasterized=True)
        ax.plot(FOCUS, FOCUS, lw=.7, color=".42", ls=":")
        ax.set(xlim=FOCUS, ylim=FOCUS, xlabel="Mode A (meV/atom)", ylabel="Mode B (meV/atom)")
        ax.set_title(name, loc="left")
    axes[1, 2].set_axis_off()
    export(fig, folder, "hull_pattern_by_generator", {"points": paired[[ID, COHORT, "generator", PA, PB]]})


def joint_representation_review(folder, paired):
    x, y = paired[PB], paired[POL]
    xf, yf = edges(x, 64, HULL_LINEAR), edges(y, 48, POL_LINEAR)
    bounds = ((xf[0], xf[-1]), (yf[0], yf[-1]))
    fig = plt.figure(figsize=(16, 12), layout="constrained")
    spec = fig.add_gridspec(3, 10, height_ratios=[1.35, 1, 1])
    contour, hist = fig.add_subplot(spec[0, :5]), fig.add_subplot(spec[0, 5:])
    image, mass = histmass(hist, x, y, xf, yf)
    fig.colorbar(image, ax=hist, label="Fraction per bin", format=PercentFormatter(1, decimals=2))
    counts = np.histogram2d(x, y, bins=(xf, yf))[0]
    centers = [(v[:-1] + v[1:]) / 2 for v in (xf, yf)]
    levels = [2, 5, 12, 35, 100]
    contour.contour(*centers, counts.T, levels=[v for v in levels if v < counts.max()],
                    colors=".32", linewidths=.75)
    for ax, title in ((contour, "A  Discrete bin contours"), (hist, "B  Binned probability mass")):
        joint_axes(ax, *bounds, symlog_y=True)
        panel(ax, title)
    for index, key in enumerate(COHORT_ORDER):
        column, version = divmod(index, 2)
        ax = fig.add_subplot(spec[version+1, 2*column:2*column+2])
        clouds(ax, paired.loc[paired[COHORT].eq(key)], median=False, marker_size=5)
        joint_axes(ax, *bounds, symlog_y=True)
        ax.set_title(COHORTS[key], fontsize=10)
        ax.set_xticks([-1000, 0, 50, 1000])
        if column:
            ax.set_ylabel("")
        if not version:
            ax.set_xlabel("")
    export(fig, folder, "joint_density_design_comparison", {"bin_mass": mass, "points": paired[[ID, COHORT, PB, POL]]})


def supplement(folder, paired, coverage):
    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(13.2, 9.1), layout="constrained")
    limits = np.linspace(*FOCUS, 57)
    aimage, amass = histmass(a, paired[PA], paired[PB], limits, limits)
    a.plot(FOCUS, FOCUS, color=".4", lw=.7, ls=":")
    a.set(xlim=FOCUS, ylim=FOCUS, xlabel="Mode A signed distance (meV/atom)", ylabel="Mode B signed distance (meV/atom)")
    panel(a, "A  Paired hull distances")

    mean = (paired[PA] + paired[PB]) / 2
    delta = paired[PB] - paired[PA]
    bimage, bmass = histmass(b, mean, delta, edges(mean, 75, HULL_LINEAR), edges(delta, 60))
    upper = max(amass.fraction_of_population.max(), bmass.fraction_of_population.max())
    for image in (aimage, bimage):
        image.set_clim(1 / len(paired), upper)
    fig.colorbar(bimage, ax=[a, b], pad=.02, fraction=.04, label="Fraction per bin",
                 format=PercentFormatter(xmax=1, decimals=2))
    b.set_xscale("symlog", linthresh=HULL_LINEAR)
    b.axhline(0, color="black", lw=.8)
    b.axhline(delta.median(), color=".35", lw=.9, ls="--", label="Median")
    b.legend(loc="lower right", frameon=False)
    b.set(xlabel="Mean signed distance (meV/atom)", ylabel="B − A (meV/atom)", ylim=span(delta, .035))
    panel(b, "B  Difference versus mean")

    categories = ("Both pass", "A only", "B only", "Neither")
    confusion = []
    for t in (25, 50, 100):
        xa, xb = paired[PA].lt(t), paired[PB].lt(t)
        n = (xa | xb).sum()
        for k, flags in zip(categories, (xa & xb, xa & ~xb, xb & ~xa, ~xa & ~xb), strict=True):
            count = int(flags.sum())
            confusion.append({"threshold_meV_per_atom": t, "classification": k, "count": count,
                              "all_complete": len(paired), "any_pass": n, "fraction_all": count / len(paired),
                              "fraction_any_pass": count / n if k != "Neither" else None})
    table = pd.DataFrame(confusion)
    base = np.zeros(3)
    for k, color, hatch in zip(categories[:3], (".28", ".85", ".6"), (None, "///", None), strict=True):
        frac = table.loc[table.classification.eq(k), "fraction_any_pass"].to_numpy()
        c.bar([25, 50, 100], frac, bottom=base, width=14, color=color, edgecolor=".25", hatch=hatch,
              linewidth=.5, label=k)
        base += frac
    c.set(xlabel="Strict screening threshold (meV/atom)", ylabel="Fraction passing either mode", xticks=[25, 50, 100], ylim=(0, 1))
    c.yaxis.set_major_formatter(PercentFormatter(1))
    c.legend(loc="upper center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(.5, -.22))
    panel(c, "C  Threshold agreement")

    fractions = coverage.assign(fraction=coverage.complete / coverage.qc)
    for i, key in enumerate(COHORT_ORDER):
        row = fractions.loc[fractions[COHORT].eq(key)].set_index("mode")
        color = COLORS[FAMILY[key]]
        xx = row.loc[["b", "a"], "fraction"]
        d.plot(xx, [i, i], color=color, lw=.9)
        d.scatter(xx.iloc[0], i, color=color, s=30, zorder=4)
        d.scatter(xx.iloc[1], i, facecolors="none", edgecolors=color, s=44, lw=1, zorder=5)
    d.set(xlim=(0, 1.025), ylim=(9.6, -.6), yticks=range(10), yticklabels=COHORTS.values(), xlabel="Complete fraction of QC cohort")
    d.xaxis.set_major_formatter(PercentFormatter(1))
    d.legend(handles=[Line2D([], [], marker="o", mfc="white", color=".3", ls="", label="Mode A"),
                      Line2D([], [], marker="o", color=".3", ls="", label="Mode B")], loc="lower left", frameon=False)
    grid(d)
    panel(d, "D  Complete reference coverage")
    export(fig, folder, "hull_evaluator_comparison_redesign",
           {"a_mass": amass, "b_mass": bmass, "ab_points": paired[[ID, COHORT, PA, PB]].assign(
               mean_meV_per_atom=mean, b_minus_a_meV_per_atom=delta),
            "c_threshold_agreement": table, "d_coverage": fractions})


def compare_overlap(data, paired):
    shared_refs = data[[f"mode_{m}_calculation_status" for m in ("a", "b")]].eq("ok").all(axis=1)
    transform = sym_transform(HULL_LINEAR)
    groups = []
    for mode in ("a", "b"):
        selection = data.loc[data[f"mode_{mode}_calculation_status"].eq("ok")]
        groups.extend((
            ("common_complete", mode, selection.loc[shared_refs], PA if mode == "a" else PB),
            ("all_mode_complete", mode, selection, PA if mode == "a" else PB),
        ))
    to_space = lambda df, name: np.column_stack([transform.transform(df[name].to_numpy()), df[POL]])
    _, center, std = standardize(np.vstack([to_space(paired, PA), to_space(paired, PB)]))
    spaces = [(to_space(df, name) - center) / std for _, _, df, name in groups]
    pooled = np.vstack(spaces)
    directions = fixed_directions()
    rows = []
    for (population, mode, frame, _), xy in zip(groups, spaces, strict=True):
        for f1, f2 in combinations(GROUPS, 2):
            x, y = xy[frame.generator.eq(f1)], xy[frame.generator.eq(f2)]
            row = {"population": population, "mode": mode, "generator_a": f1, "generator_b": f2,
                   "n_a": len(x), "n_b": len(y), "swd1": SlicedW1(x, y, directions)()}
            for bins in (10, 15, 20):
                e = common_edges(pooled, bins)
                row[f"ovl_{bins}"] = overlap(histogram_mass(bin_indices(x, e), bins**2),
                                            histogram_mass(bin_indices(y, e), bins**2))
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output-dir", type=Path, default=OUT)
    folder = cli.parse_args().output_dir
    (folder / "source_tables").mkdir(parents=True, exist_ok=True)
    style()
    data = pd.read_csv(STAGE / "physical_properties_full.csv")
    for mode, name in (("a", PA), ("b", PB)):
        data[name] = 1000 * data[f"mode_{mode}_{SIGNED}"]
        np.testing.assert_allclose(data[name].clip(lower=0), 1000 * data[f"mode_{mode}_{SCREEN}"], equal_nan=True)
    paired = data.loc[data[[f"mode_{m}_calculation_status" for m in ("a", "b")]].eq("ok").all(axis=1)].copy()
    recorded = pd.read_csv(OUT / "hull_distance_identity_check.csv")
    if not data[ID].is_unique or len(data) != 12281 or not data[POL].notna().all() or len(paired) != 11211:
        raise ValueError("Unexpected source populations")
    if paired[ID].tolist() != recorded[ID].tolist():
        raise ValueError("The figure population differs from the hull audit")
    np.testing.assert_allclose(paired[[PA, PB]], recorded[[PA, PB]], atol=1e-8, rtol=0)
    if set(data[COHORT]) != set(COHORTS) or not data[COHORT].map(FAMILY).eq(data.generator).all():
        raise ValueError("Generator colors and cohort identities disagree")
    joint = pd.read_csv(BASE / "final_validation/joint_complete_comparison.csv")
    coverage = pd.read_csv(STAGE / "physical_coverage_by_cohort.csv")
    compare_overlap(data, paired).to_csv(folder / "source_tables/figure5_physical_ovl_swd1.csv",
                                         index=False, lineterminator="\n")
    diagnostic(folder, paired)
    joint_representation_review(folder, paired)
    figure5_minimal(folder, paired)
    figure5_integrated(folder, data, paired, joint)
    supplement(folder, paired, coverage)


if __name__ == "__main__":
    main()

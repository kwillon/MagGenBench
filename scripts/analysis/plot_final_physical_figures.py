"""Publication previews built from frozen Stage 4 data and the selected Figure 1 artwork."""

import argparse
from pathlib import Path
from shutil import copy2

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter

from plot_stage4_physical_evaluation import apply_publication_style, distance, save
from validate_final_physical_evaluation import COHORT, FAMILY, ID, MODES, OUT, POL, STAGE, VOLUME, field, signed
from mvpipeline.analysis.manuscript_figure3_v2 import COHORT_ORDER
from mvpipeline.analysis.manuscript_figure5_v2 import HISTORICAL_COLORS
from mvpipeline.analysis.typography import ebrima_font_path

PREVIEW = OUT / "publication_preview"
COHORT_LABELS = [f"{generator} {variant}" for generator in HISTORICAL_COLORS
                 for variant in ("Base", "Refined" if generator == "Crys-JEPA" else "FT")]


def figure1(output):
    import pymupdf

    width, height, extension = 1440, 705.3, 193
    font_path = ebrima_font_path()
    font = pymupdf.Font(fontfile=str(font_path))
    dark = (.14, .26, .20)
    paper = (.99, .98, .96)
    blue = (.85, .91, .94)
    green = (.85, .90, .82)
    with pymupdf.open("paper/figures/fig01_pipeline.pdf") as original, pymupdf.open() as doc:
        page = doc.new_page(width=width, height=height + extension)
        # Preserve the source page aspect ratio and embed its supplied artwork as a PDF object.
        page.show_pdf_page(pymupdf.Rect(0, 0, width, height), original, 0)
        page.insert_font(fontname="Ebrima", fontfile=str(font_path))
        manifest = []

        def label(node, lines, box, size=13, fill=paper, border=None):
            rect = pymupdf.Rect(*box)
            page.draw_rect(rect, color=border, fill=fill, overlay=True, width=1)
            contents = lines.split("\n")
            spacing = size * 1.18
            baseline = rect.y0 + (rect.height - (len(contents) - 1) * spacing) / 2 + size * .34
            for i, line in enumerate(contents):
                text_width = font.text_length(line, fontsize=size)
                if text_width > rect.width - 5 or len(contents) * spacing > rect.height + 1:
                    raise ValueError(f"Figure 1 text does not fit: {node}")
                page.insert_text((rect.x0 + (rect.width - text_width) / 2, baseline + i * spacing),
                                 line, fontname="Ebrima", fontsize=size, color=dark)
            manifest.append({"node": node, "label": lines.replace("\n", " / "),
                             "left_pt": rect.x0, "top_pt": rect.y0, "right_pt": rect.x1, "bottom_pt": rect.y1})

        def relabel(node, lines, box, **kwargs):
            x0, y0, x1, y1 = box
            label(node, lines, (x0 * width, y0 * height, x1 * width, y1 * height), **kwargs)

        def arrow(x, y, x_next, y_next):
            page.draw_line((x, y), (x_next, y_next), color=dark, width=1.1)
            angle = np.arctan2(y_next - y, x_next - x)
            for spread in (-.48, .48):
                point = (x_next - 6 * np.cos(angle + spread), y_next - 6 * np.sin(angle + spread))
                page.draw_line((x_next, y_next), point, color=dark, width=1.1)

        relabel("property_header", "Physical property evaluation", (.605, .298, .743, .334), size=15, fill=blue)
        relabel("dft_header", "Candidate-level\nmagnetic DFT validation", (.609, .750, .743, .807),
                size=13, fill=(.97, .95, .98))
        relabel("dft_output", "Magnetic state and moment", (.606, .889, .746, .911), size=12, fill=(.97, .95, .98))
        relabel("integrated_output", "Joint physical\nscreening", (.859, .708, .965, .758), size=14)

        page.draw_rect((26, 713, 1414, 877), color=dark, fill=paper, width=1.4)
        label("physical_workflow", "Physical property evaluation", (37, 720, 1403, 746), size=16, fill=green)
        for y, title, entries, color in (
            (753, "Energy", ("CHGNet candidate\nenergy", "MP reference phases\nA: MP  |  B: CHGNet energies",
                             "Phase diagram\nLP decomposition", "Energy above hull\n(eV/atom)"), blue),
            (814, "Magnetism", ("DXMag moment\n(μB/f.u.)", "Formula units and\nunit-cell volume",
                                "Volumetric\nmagnetization (A/m)", "Magnetic polarization\nμ₀M (T)"), green),
        ):
            label(title, title, (45, y, 155, y + 49), size=15, fill=color)
            for i, entry in enumerate(entries):
                left = 179 + 242 * i
                label(f"{title.lower()}_{i + 1}", entry, (left, y, left + 211, y + 49), fill=color, border=dark)
                if i >= 2:
                    arrow(left - 24, y + 24.5, left - 5, y + 24.5)
            # The candidate energy is compared with the energy of the computed hull.
            if title == "Energy":
                page.draw_line((390, y + 12), (404, y + 12), color=dark)
                page.draw_line((404, y + 12), (404, y - 4), color=dark)
                page.draw_line((404, y - 4), (918, y - 4), color=dark)
                arrow(918, y - 4, 918, y)
            else:
                arrow(394, y + 24.5, 416, y + 24.5)
            arrow(1120, y + 24.5, 1166, y + 24.5)
        label("joint_screen", "Joint physical screening\nHull distance and magnetic\npolarization thresholds",
              (1170, 753, 1393, 863), size=14, fill=(.96, .90, .79), border=dark)
        doc.subset_fonts()
        doc.save(output / "figure1_physical_workflow.pdf", garbage=4, deflate=True, no_new_id=True)
        page.get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6), alpha=False).save(output / "figure1_physical_workflow.png")
        pd.DataFrame(manifest).to_csv(output / "source_tables/figure1_physical_workflow_nodes.csv",
                                      index=False, lineterminator="\n")


def draw_intervals(ax, data, field_name):
    values = data.groupby(COHORT)[field_name].quantile([.05, .25, .5, .75, .95]).unstack().loc[list(COHORT_ORDER)]
    for i, (key, row) in enumerate(values.iterrows()):
        color = HISTORICAL_COLORS[data.loc[data[COHORT].eq(key), FAMILY].iloc[0]]
        ax.hlines(i, row[.05], row[.95], color=color, linewidth=.9)
        ax.hlines(i, row[.25], row[.75], color=color, linewidth=4)
        ax.scatter(row[.5], i, marker="D", s=31, facecolor=color if i % 2 else "white", edgecolor=color, zorder=3)
    labels = values.index.map(data[COHORT].value_counts())
    ax.set_yticks(range(10), [f"{name} ({n:,})" for name, n in zip(COHORT_LABELS, labels, strict=True)])
    ax.set_ylim(9.6, -.6)
    ax.grid(axis="x", alpha=.16)


def figure5(output, data, joint, mode):
    selection = data.loc[data[field(mode, "calculation_status")].eq("ok")].copy()
    selection["screening_meV_per_atom"] = 1000 * selection[distance(mode)]
    selection["signed_meV_per_atom"] = 1000 * selection[signed(mode)]
    paired = selection[field("b" if mode == "a" else "a", "calculation_status")].eq("ok")
    selection["common_complete"] = paired
    complete = len(selection)
    all_yields = joint.loc[joint.level.eq("cohort") & joint["mode"].eq(mode) &
                            joint.negative_signed_policy.eq("include")].copy()
    yields = all_yields.loc[all_yields.population.eq("all_mode_complete")].set_index("group").loc[list(COHORT_ORDER)]
    matched = all_yields.loc[all_yields.population.eq("common_complete")].set_index("group").loc[list(COHORT_ORDER)]

    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(14.4, 9.3))
    fig.subplots_adjust(left=.125, right=.98, bottom=.14, top=.875, hspace=.36, wspace=.45)
    fig.suptitle(f"Physical evaluation · Mode {mode.upper()}", fontsize=16, y=.978)
    fig.text(.5, .924, f"{complete:,} / {len(data):,} QC structures with complete references  ·  "
             f"{paired.sum():,} common to both modes  ·  {(selection.signed_meV_per_atom < 0).sum():,} negative signed distances",
             ha="center", fontsize=10)

    draw_intervals(a, selection, "screening_meV_per_atom")
    a.set(title="A  Energy above hull", xlabel="Nonnegative screening distance (meV/atom)")
    a.set_xscale("symlog", linthresh=25)
    a.set_xlim(left=0, right=20000)
    draw_intervals(b, selection, VOLUME)
    b.set(title="B  Predicted volumetric magnetization", xlabel="Signed volumetric magnetization (kA/m)")
    b.set_xscale("symlog", linthresh=100)
    b.set_xlim(-40, 10000)

    for i, key in enumerate(COHORT_ORDER):
        subset = selection.loc[selection[COHORT].eq(key)]
        color = HISTORICAL_COLORS[subset[FAMILY].iloc[0]]
        c.scatter(subset.screening_meV_per_atom, subset[POL], s=8, color=color, alpha=.21,
                  marker="^" if i % 2 else "o", linewidths=0, rasterized=True)
        c.scatter(subset.screening_meV_per_atom.median(), subset[POL].median(), marker="D",
                  s=27, facecolor=color if i % 2 else "white", edgecolor=color, zorder=4)
        row, shared = yields.loc[key], matched.loc[key]
        lo, hi = row.confirmed_per_generated, row.upper_per_generated
        d.barh(i, lo, height=.52, color=color, alpha=.84 if i % 2 else .52)
        d.hlines(i, lo, hi, color="#333333", linewidth=1.2)
        d.vlines(hi, i - .11, i + .11, color="#333333", linewidth=.8)
        d.scatter(shared.confirmed_per_generated, i, s=24, color=color, marker="D",
                  facecolor="white", edgecolor=color, zorder=5)
    c.set(title="C  Stability and magnetic polarization", xlabel="Nonnegative screening distance (meV/atom)",
          ylabel="Signed magnetic polarization (T)")
    c.axvline(50, ls=":", color=".35", linewidth=.9)
    c.axhline(.5, ls=":", color=".35", linewidth=.9)
    c.set_xscale("symlog", linthresh=25)
    c.set_yscale("symlog", linthresh=.25)
    c.set(xlim=(0, 20000), ylim=(-.08, 15), yticks=[0, .25, .5, 1, 2, 5, 10],
          yticklabels=["0", "0.25", "0.5", "1", "2", "5", "10"])
    d.set(title="D  Qualified candidate yield", xlabel="Percentage of all generated candidates",
          yticks=range(10), yticklabels=COHORT_LABELS, ylim=(9.6, -.6), xlim=(-.006, .22))
    d.xaxis.set_major_formatter(PercentFormatter(xmax=1))
    d.set_xticks([0, .05, .10, .15, .20])
    d.grid(axis="x", alpha=.16)
    d.legend(handles=[Line2D([], [], color=".35", label="Upper bound"),
                      Line2D([], [], color=".35", marker="D", markerfacecolor="white", ls="",
                             label="Common-set contribution")], loc="lower right", fontsize=8)

    handles = [Line2D([], [], color=color, marker="o", ls="", label=name) for name, color in HISTORICAL_COLORS.items()]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, .038), ncol=5, frameon=False)
    fig.text(.5, .016, "A/B intervals are 5th–95th percentiles and IQRs. Open diamonds are Base medians. "
             "In C, circles are Base and triangles are FT/Refined. D uses ≤50 meV/atom and ≥0.5 T.",
             ha="center", fontsize=8.5)
    save(output, f"figure5_physical_mode_{mode}", fig, {
        "a_hull": selection[[ID, COHORT, "signed_meV_per_atom", "screening_meV_per_atom", "common_complete"]],
        "b_magnetization": selection[[ID, COHORT, VOLUME, "common_complete"]],
        "c_joint": selection[[ID, COHORT, POL, "signed_meV_per_atom", "screening_meV_per_atom", "common_complete"]],
        "d_yield": all_yields,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=PREVIEW)
    output = parser.parse_args().output_dir
    (output / "source_tables").mkdir(parents=True, exist_ok=True)
    apply_publication_style()
    figure1(output)
    data = pd.read_csv(STAGE / "physical_properties_full.csv")
    joint = pd.read_csv(OUT / "joint_complete_comparison.csv")
    for mode in MODES:
        figure5(output, data, joint, mode)
    # Already published by the Stage 4 plotting script from the same frozen common sample.
    for suffix in ("pdf", "png"):
        copy2(STAGE / "figures" / f"hull_evaluator_comparison.{suffix}", output)
    for path in sorted((STAGE / "figures/source_tables").glob("hull_evaluator_comparison_*.csv")):
        copy2(path, output / "source_tables")


if __name__ == "__main__":
    main()

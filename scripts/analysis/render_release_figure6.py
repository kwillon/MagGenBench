"""Compose the existing Figure 6 design using corrected release tables."""

import argparse
from pathlib import Path
import sys

import pymupdf

from build_physical_publication_release import OUT
from build_crystalformer_release_tables import OLD_DIVERSITY, NEW_SOURCES
from mvpipeline.analysis.figure6_layout import polish_figure6_bar_layout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "illustrations"))
from plot_fig06_diversity_adaptation_palette_preview import main as render_top


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    output = parser.parse_args().output_dir
    if output.resolve().is_relative_to(Path("paper").resolve()):
        parser.error("Release output must be separate from canonical artwork")
    work = output / "figure6_components"
    render_top(NEW_SOURCES / "fig06_compound_classes.csv", work)
    figure = output / "fig06_diversity_adaptation_release.pdf"
    audit = polish_figure6_bar_layout("paper/figures/fig06_diversity_adaptation.pdf", figure,
                                     summary_path=NEW_SOURCES / "fig06_diversity_summary.csv",
                                     reference_summary_path=OLD_DIVERSITY,
                                     top_preview_path=work / "fig06_diversity_adaptation_palette_preview.pdf")
    assert len(audit["panels"]) == 2
    with pymupdf.open(figure) as document:
        page, = document
        pix = page.get_pixmap(dpi=300, alpha=False)
        pix.save(figure.with_suffix(".png"))


if __name__ == "__main__":
    main()

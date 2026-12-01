"""Compose the existing Figure 6 design using corrected release tables."""

import argparse
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import pymupdf

from build_physical_publication_release import OUT
from build_crystalformer_release_tables import OLD_DIVERSITY, NEW_SOURCES
from mvpipeline.analysis.figure6_layout import polish_figure6_bar_layout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "illustrations"))
from plot_fig06_diversity_adaptation_palette_preview import main as render_top


@contextmanager
def historical_figure6():
    """Provide the pinned PDF whose bar geometry matches the historical source CSV."""
    root = Path(__file__).resolve().parents[2]
    revision = "fe8ad55e3f772f5c8b1ea400f0dfc00c6afb4ecd"
    path = "paper/figures/fig06_diversity_adaptation.pdf"
    data = subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=root)
    with TemporaryDirectory() as temp:
        source = Path(temp) / Path(path).name
        source.write_bytes(data)
        yield source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    output = parser.parse_args().output_dir
    if output.resolve().is_relative_to(Path("paper").resolve()):
        parser.error("Release output must be separate from canonical artwork")
    work = output / "figure6_components"
    render_top(NEW_SOURCES / "fig06_compound_classes.csv", work)
    figure = output / "fig06_diversity_adaptation_release.pdf"
    with historical_figure6() as source:
        audit = polish_figure6_bar_layout(source, figure,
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

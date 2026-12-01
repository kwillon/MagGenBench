"""Export only the three screening figure updates for the candidate package."""

import argparse
from collections import Counter
import csv
import math
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import pandas as pd
import pymupdf as fitz

from build_candidate_publication import BASE, OUT, RELEASE, sha256_file
from build_publication_typography_previews import (
    _drawing_signature, _image_signature, characters, ebrima_font_path, extract_lines, fix_ebrima_to_unicode,
    render, strip_text,
)
from plot_final_figure5_polish import B_SCREEN, POL, figure5, style

APPROVED = BASE / "publication_typography"
ROMAN = {"I", "II", "III", "IV"}
BOUNDS = ((0, 100), (0, 3))


def enlarge_quadrants(source, target):
    with fitz.open(source) as doc:
        page, = doc
        before = _drawing_signature(page), _image_signature(page), page.rect
        original = characters(page.get_text())
        labels = [(line["dir"], s) for line in extract_lines(page) for s in line["spans"] if s["text"].strip()]
        assert Counter(s["text"].strip() for _, s in labels if s["text"].strip() in ROMAN) == dict.fromkeys(ROMAN, 6)
        strip_text(doc)
        assert not page.get_text().strip()
        page.insert_font(fontname="CandidateEbrima", fontfile=str(ebrima_font_path()))
        expected = []
        for (dx, dy), span in labels:
            text = span["text"]
            size = span["size"] + (2 if text.strip() in ROMAN else 0)
            origin = fitz.Point(span["origin"])
            direction = fitz.Matrix(math.degrees(math.atan2(-dy, dx)))
            page.insert_text(origin, text, fontsize=size, fontname="CandidateEbrima",
                             color=fitz.sRGB_to_pdf(span["color"]), morph=(origin, direction))
            expected.extend(size for c in text if not c.isspace())
        doc.subset_fonts()
        fix_ebrima_to_unicode(doc)
        doc.save(target, garbage=4, deflate=True)
    with fitz.open(target) as doc:
        page, = doc
        assert (_drawing_signature(page), _image_signature(page), page.rect) == before
        chars = characters(page.get_text())
        assert chars == original, (chars - original, original - chars)
        observed = sorted(s["size"] for line in extract_lines(page) for s in line["spans"]
                          for c in s["text"] if not c.isspace())
        assert all(abs(a - b) < .02 for a, b in zip(sorted(expected), observed, strict=True))
        page.get_pixmap(dpi=450, alpha=False).save(target.with_suffix(".png"))


def plot(output):
    output.mkdir(parents=True, exist_ok=True)
    points_source = RELEASE / "source_tables/figure5_plot_points.csv"
    prior = sorted(APPROVED.glob("*.pdf")) + sorted(Path("paper/figures").glob("*.pdf")) + [points_source]
    before = {path: sha256_file(path) for path in prior}
    points = pd.read_csv(points_source)
    assert len(points) == 11210 and points.structure_id.is_unique
    in_hull = points[B_SCREEN].between(*BOUNDS[0])
    in_pol = points[POL].between(*BOUNDS[1])
    strict = points[B_SCREEN].le(25) & points[POL].gt(1.5)
    assert strict.sum() == 87
    categories = {
        "total": len(points), "visible": int((in_hull & in_pol).sum()),
        "outside": int((~(in_hull & in_pol)).sum()),
        "energy_only": int((~in_hull & in_pol).sum()), "polarization_only": int((in_hull & ~in_pol).sum()),
        "both": int((~in_hull & ~in_pol).sum()), "polarization_below_zero": int(points[POL].lt(0).sum()),
        "polarization_above_three": int(points[POL].gt(3).sum()),
        "strict_qualified_outside": int((strict & ~(in_hull & in_pol)).sum()),
    }
    with (output / "strict_zoom_window_counts.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(categories), lineterminator="\n")
        writer.writeheader()
        writer.writerow(categories)
    style()
    with TemporaryDirectory(dir=output) as temp:
        temp = Path(temp)
        figure5(temp, points, quadrants=(25, 1.5), view_bounds=BOUNDS, release_labels=True, name="zoom_base")
        figure5(temp, points, focused=False, screening_guides=(100, .5), release_labels=True, name="signed_base")
        (temp / "preview_178mm").mkdir()
        render("supp_strict_screening", temp / "zoom_base.pdf", temp)
        enlarge_quadrants(temp / "supp_strict_screening.pdf", output / "strict_screening_zoom.pdf")
        render("supp_figure5_full_range", temp / "signed_base.pdf", temp)
        for ext in ("pdf", "png"):
            copyfile(temp / f"supp_figure5_full_range.{ext}", output / f"signed_full_range_100meV.{ext}")
            copyfile(APPROVED / f"supp_strict_screening.{ext}", output / f"strict_screening_full_range.{ext}")
            copyfile(APPROVED / f"supp_figure5_full_range.{ext}", output / f"signed_full_range_50meV_historical.{ext}")
    enlarge_quadrants(APPROVED / "figure5.pdf", output / "figure5.pdf")
    after = {path: sha256_file(path) for path in prior}
    assert before == after
    pd.DataFrame([{"input": path.as_posix(), "before_sha256": before[path], "after_sha256": after[path]}
                  for path in prior]).to_csv(output / "candidate_figure_input_integrity.csv", index=False, lineterminator="\n")
    print(categories)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    plot(parser.parse_args().output)

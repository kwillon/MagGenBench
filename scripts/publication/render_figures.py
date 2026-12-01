"""Render final publication layouts from frozen plotting inputs."""

import argparse
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from fontTools.ttLib import TTFont
import pandas as pd
from PIL import Image, ImageDraw, ImageOps
import pymupdf as fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))

from build_generator_publication_typography import FINAL, SOURCES
from build_publication_typography_previews import FIGURES, PAPER, RELEASE
from plot_figure4_publication import combined_figure
from build_generator_physical_benchmark import plot as plot_benchmark
from build_paper_multiobjective_figure import main as plot_multiobjective
from build_release_magnetization import plot_summary
from plot_final_figure5_polish import evaluator, figure5, style
from render_release_figure6 import (
    NEW_SOURCES, OLD_DIVERSITY, historical_figure6, polish_figure6_bar_layout, render_top,
)
from mvpipeline.analysis.manuscript_figure3_v2 import save_manuscript_figure3
from mvpipeline.analysis.artifact_paths import resolve_artifact_path
from mvpipeline.analysis.publication_style import GENERATOR_COLORS
from mvpipeline.analysis.typography import _numeric_tokens, ebrima_font_path
from mvpipeline.enrichment.standardized import sha256_file as sha
from mvpipeline.thermodynamics.stage4_statistics import RELEASE_SCREENS

OUT = FINAL.parent / "layout_final"
ANALYSIS = Path("scripts/analysis")
ILLUSTRATIONS = Path("scripts/illustrations")
TABLES = Path("tables/figure_sources")
SOURCE = RELEASE / "source_tables"
CANDIDATES = RELEASE / "candidate_characterization"
MAGNETIZATION = RELEASE / "magnetization_supplement"
EVALUATOR = RELEASE.parent / "publication_redesign/source_tables"
PCA = RELEASE / "supplementary_1_preview"
F3_PLOTS = SOURCE / "figure3_release_plot_inputs.csv"
F3_COUNTS = SOURCE / "figure3_release_availability.csv"
F4_STATISTICS = RELEASE / "figure4_unified_archive/figure4_unified_statistics.csv"
SCREENING = {
    "figure5": {"quadrants": RELEASE_SCREENS["primary"][:2]},
    "supp_figure5_full_range": {"focused": False, "screening_guides": RELEASE_SCREENS["primary"][:2]},
    "supp_strict_screening": {"quadrants": RELEASE_SCREENS["strict"][:2], "full_screening": True},
    "supp_strict_screening_zoom": {"quadrants": RELEASE_SCREENS["strict"][:2], "view_bounds": ((0, 100), (0, 3))},
}
EVALUATOR_KEYS = {
    "supp_evaluator_near_hull": "hull_evaluator_polished",
    "supp_evaluator_full_range": "hull_evaluator_polished_full_range",
}
CORRECTED = ("figure3", "figure4", "figure6", "figure7", "supp01", "supp_magnetization",
             "supp_generator_physical_benchmark", *SCREENING, *EVALUATOR_KEYS)
DETAIL = ("figure3", "figure4", "figure6")
CANONICAL = dict(zip(
    ("figure1", "figure2", *[f"figure{i}" for i in range(3, 8)], *[f"supp{i:02}" for i in range(1, 5)]),
    ("fig01_pipeline.pdf", "fig02_structural_overview.pdf", "fig03_magnetic_domain.pdf",
     "fig04_magnetic_reference_dft.pdf", "fig05_energy_magnetism.pdf",
     "fig06_diversity_adaptation.pdf", "fig07_multiobjective.pdf",
     "supp01_descriptor_space_ten_sets.pdf", "supp02_descriptor_space.pdf",
     "supp03_reference_space_validation.pdf", "supp04_magnetic_branch_agreement.pdf"),
))

# Each row identifies the current preview's plotting source and frozen data.
PROVENANCE = {
    "figure1": (ILLUSTRATIONS / "plot_paper_pipeline_v3.py", ()),
    "figure2": (ILLUSTRATIONS / "plot_manuscript_figure2_v2.py", (
        Path("tables/03_features/master_structures_with_classes.csv"),
        RELEASE / "corrected_population_manifest.csv",
    )),
    "figure3": (Path("src/mvpipeline/analysis/manuscript_figure3_v2.py"), (F3_PLOTS, F3_COUNTS)),
    "figure4": (ANALYSIS / "plot_figure4_publication.py", (
        F4_STATISTICS, TABLES / "figure4/Figure4D_summary.csv",
    )),
    "figure6": (ILLUSTRATIONS / "plot_fig06_diversity_adaptation_palette_preview.py", (
        NEW_SOURCES / "fig06_compound_classes.csv", NEW_SOURCES / "fig06_diversity_summary.csv",
    )),
    "figure7": (ANALYSIS / "build_paper_multiobjective_figure.py", tuple(
        resolve_artifact_path(SOURCE / f"figure08_scenario_{metric}_v2.csv")
        for metric in ("metrics", "rankings", "pareto")
    )),
    "supp01": (ILLUSTRATIONS / "plot_paper_pca.py", (
        PCA / "composition_scores.csv", PCA / "magnetic_geometry_scores.csv",
        PCA / "composition_centroids.csv", PCA / "pca_audit.json",
    )),
    "supp02": (ANALYSIS / "build_figure4_supp_publication.py", (PAPER / "legacy/descriptor_space_pca.pdf",)),
    "supp03": (ANALYSIS / "build_figure4_supp_publication.py", (TABLES / "figure4/reference_confusion_counts.csv",)),
    "supp04": (ANALYSIS / "build_figure4_supp_publication.py", (TABLES / "figure4/branch_confusion_counts.csv",)),
    "supp_magnetization": (ANALYSIS / "build_release_magnetization.py", (
        MAGNETIZATION / "magnetization_candidates.csv", MAGNETIZATION / "magnetization_cohort_summary.csv",
    )),
    "supp_generator_physical_benchmark": (ANALYSIS / "build_generator_physical_benchmark.py", (
        FINAL.parent / "source_quadrants.csv", FINAL.parent / "source_threshold_grid.csv",
        FINAL.parent / "generator_physical_summary.csv", FINAL.parent / "physical_generator_rankings.csv",
    )),
    "supp_generator_structure_preview": (ANALYSIS / "build_generator_structure_preview.py", (
        FINAL.parent / "source_structure_preview.csv",
    )),
}
for key in EVALUATOR_KEYS:
    PROVENANCE[key] = (ANALYSIS / "plot_final_figure5_polish.py", tuple(sorted(
        SOURCE.glob("evaluator_*.csv")
    )))
for key in SCREENING:
    PROVENANCE[key] = (ANALYSIS / "plot_final_figure5_polish.py", (
        SOURCE / "figure5_plot_points.csv",
        CANDIDATES / ("strict_qualified_candidates.csv" if "strict" in key else "primary_qualified_candidates.csv"),
        *((CANDIDATES / "strict_zoom_window_counts.csv",) if key.endswith("zoom") else ()),
    ))


def write_csv(path, rows, *, fieldnames=None):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def render_figure6(temp):
    top, bottom = 650, 400
    with historical_figure6() as reference:
        with fitz.open(reference) as pdf:
            width = pdf[0].rect.width
        render_top(NEW_SOURCES / "fig06_compound_classes.csv", temp, layout_points=(width, top))
        audit = polish_figure6_bar_layout(
            reference, temp / "figure6.pdf", summary_path=NEW_SOURCES / "fig06_diversity_summary.csv",
            reference_summary_path=OLD_DIVERSITY, layout_points=(top, bottom),
            top_preview_path=temp / "fig06_diversity_adaptation_palette_preview.pdf",
        )
    shutil.copyfile(temp / "figure6.pdf", OUT / "figure6.pdf")
    (OUT / "figure6_annotation_clearance.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")


def render_native(temp, selected):
    if "figure3" in selected:
        save_manuscript_figure3(pd.read_csv(F3_PLOTS), audit=pd.read_csv(F3_COUNTS).set_index("analysis_cohort"),
                                layout_pdf=OUT / "figure3.pdf")
    if "figure4" in selected:
        combined_figure(temp, preview_statistics=F4_STATISTICS, publication_layout=True)
        shutil.copyfile(temp / CANONICAL["figure4"], OUT / "figure4.pdf")
    if "figure6" in selected:
        render_figure6(temp)
    if "figure7" in selected:
        plot_multiobjective(["--source-dir", str(SOURCE), "--output-dir", str(temp),
                             "--audit-dir", str(temp / "figure7_audit"), "--publication-layout"])
        shutil.copyfile(temp / CANONICAL["figure7"], OUT / "figure7.pdf")
    if "supp01" in selected:
        subprocess.run([sys.executable, str(ILLUSTRATIONS / "plot_paper_pca.py"),
                        "--frozen-preview", str(PCA), "--output-dir", str(temp)], check=True)
        shutil.copyfile(temp / "supp01_descriptor_space_ten_sets_preview.pdf", OUT / "supp01.pdf")
    if "supp_magnetization" in selected:
        plot_summary(pd.read_csv(MAGNETIZATION / "magnetization_cohort_summary.csv"), temp,
                     publication_layout=True)
        shutil.copyfile(temp / "magnetization_supplement.pdf", OUT / "supp_magnetization.pdf")
    if "supp_generator_physical_benchmark" in selected:
        plot_benchmark(*(pd.read_csv(FINAL.parent / filename) for filename in (
            "generator_physical_summary.csv", "source_quadrants.csv", "source_threshold_grid.csv",
            "physical_generator_rankings.csv",
        )), temp, publication_layout=True)
        shutil.copyfile(temp / "supp_generator_physical_benchmark.pdf",
                        OUT / "supp_generator_physical_benchmark.pdf")
    if selected & SCREENING.keys():
        points = pd.read_csv(SOURCE / "figure5_plot_points.csv")
        for key in selected & SCREENING.keys():
            style()
            figure5(OUT, points, name=key, publication_layout=True, release_labels=True, **SCREENING[key])
    if selected & EVALUATOR_KEYS.keys():
        frozen = {path.stem.removeprefix("evaluator_"): pd.read_csv(path)
                  for path in SOURCE.glob("evaluator_*.csv")}
        for key in selected & EVALUATOR_KEYS.keys():
            style()
            evaluator(temp, frozen, full_range=key.endswith("full_range"),
                      model_colors=GENERATOR_COLORS, publication_layout=True)
            shutil.copyfile(temp / f"{EVALUATOR_KEYS[key]}.pdf", OUT / f"{key}.pdf")


def check_pdf(path, previous, key):
    with fitz.open(path) as document, fitz.open(previous) as before:
        page, = document
        spans = [span for block in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
                 for line in block.get("lines", []) for span in line["spans"] if span["text"].strip()]
        outside = [span["text"] for span in spans if not page.rect.contains(fitz.Rect(span["bbox"]))]
        for font in page.get_fonts():
            name, _, _, blob = document.extract_font(font[0])
            assert "Ebrima" in name and blob, (path, name)
            with TTFont(io.BytesIO(blob)) as ttf:
                assert ttf["OS/2"].usWeightClass == 400
        assert spans and page.get_drawings()
        now_numbers = _numeric_tokens(page.get_text())
        previous_numbers = _numeric_tokens(before[0].get_text())
        balanced = now_numbers == previous_numbers
        if key in DETAIL:
            assert balanced and not outside and not page.get_images(), (path, outside, len(page.get_images()))
        colors = {"#" + "".join(f"{round(255 * channel):02X}" for channel in color)
                  for drawing in page.get_drawings() for color in (drawing["fill"], drawing["color"])
                  if color is not None and len(color) == 3}
        colors.update(f"#{span['color']:06X}" for span in spans)
        model_palette = set(GENERATOR_COLORS.values()).issubset(colors)
        if key in {"figure3", "supp_magnetization", "supp_generator_physical_benchmark",
                         "supp_generator_structure_preview", *SCREENING, *EVALUATOR_KEYS}:
            assert model_palette, (path, set(GENERATOR_COLORS.values()) - colors)
        return dict(figure=key, previous_width_pt=round(before[0].rect.width, 2),
                    width_pt=round(page.rect.width, 2), height_pt=round(page.rect.height, 2),
                    text_spans=len(spans), outside_text_spans=" | ".join(outside),
                    embedded_ebrima_regular=True, raster_objects=len(page.get_images()),
                    canonical_model_swatch_fills=model_palette, same_numeric_text=balanced,
                    added_numeric_tokens=dict(now_numbers - previous_numbers),
                    removed_numeric_tokens=dict(previous_numbers - now_numbers))


def ink_alerts(page, glyph_bounds):
    """Find potential collisions using glyph bounds and their rendered baselines."""
    runs = []
    for trace in page.get_texttrace():
        dx, dy = trace["dir"]
        size = trace["size"]
        characters = [(chr(code), x, y) for code, _, (x, y), _ in trace["chars"]
                      if 0 < code <= 0x10ffff]
        label = "".join(c for c, _, _ in characters).strip()
        for character, x, y in characters:
            if character.isspace():
                continue
            extents = glyph_bounds.get(ord(character))
            if not extents:
                continue
            x0, y0, x1, y1 = extents
            corners = [fitz.Point(x + (u * dx + v * dy) * size,
                                  y + (u * dy - v * dx) * size)
                       for u in (x0, x1) for v in (y0, y1)]
            runs.append((label, trace["seqno"], fitz.Rect(
                min(p.x for p in corners), min(p.y for p in corners),
                max(p.x for p in corners), max(p.y for p in corners),
            )))
    clipped = {label for label, _, box in runs if not page.rect.contains(box)}
    collisions = set()
    active = []
    for label, line, box in sorted(runs, key=lambda row: row[2].x0):
        active = [item for item in active if item[2].x1 > box.x0 + .6]
        for other, other_line, other_box in active:
            if line == other_line:
                continue
            overlap = box & other_box
            if overlap.width > .6 and overlap.height > .6:
                collisions.add(tuple(sorted((label, other))))
        active.append((label, line, box))
    return clipped, collisions


def write_ink_review(artwork):
    with TTFont(ebrima_font_path()) as font:
        glyphs = font["glyf"]
        em = font["head"].unitsPerEm
        glyph_bounds = {code: tuple(getattr(glyphs[name], attr) / em for attr in ("xMin", "yMin", "xMax", "yMax"))
                        for code, name in font.getBestCmap().items() if hasattr(glyphs[name], "xMin")}
    rows = []
    for key, current in artwork.items():
        previous = resolve_artifact_path(FINAL / f"{key}.pdf")
        for edition, path in (("previous", previous), ("latest", current)):
            with fitz.open(path) as document:
                clipped, overlaps = ink_alerts(document[0], glyph_bounds)
            rows.append(dict(figure=key, edition=edition,
                             potential_clips=" | ".join(sorted(clipped)),
                             potential_collisions=" | ".join(" / ".join(pair) for pair in sorted(overlaps))))
    write_csv(OUT / "text_bounding_boxes.csv", rows)


def export_pngs(path, key):
    with fitz.open(path) as document:
        page, = document
        if key in CORRECTED:
            page.get_pixmap(dpi=450).save(OUT / f"{key}.png")
        else:
            shutil.copyfile(FINAL / f"{key}.png", OUT / f"{key}.png")
        if key in DETAIL:
            page.get_pixmap(dpi=185).save(OUT / "detail_previews" / f"{key}.png")
        scale = (178 / 25.4 * 300) / page.rect.width
        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
        proof = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        proof.save(OUT / "preview_178mm" / f"{key}.png", dpi=(300, 300))


def contact_sheet():
    keys = sorted(SOURCES)
    sheet = Image.new("RGB", (1480, len(keys) * 405), "#e8ebed")
    draw = ImageDraw.Draw(sheet)
    for row, key in enumerate(keys):
        for col, (directory, label) in enumerate(((FINAL, "previous"), (OUT, "final layout"))):
            with Image.open(directory / "preview_178mm" / f"{key}.png") as image:
                thumb = ImageOps.contain(image, (722, 375))
            draw.text((col * 740 + 12, row * 405 + 7), f"{key} | {label}", fill="#202830")
            sheet.paste(thumb, (col * 740 + (740 - thumb.width) // 2, row * 405 + 23))
    sheet.save(OUT / "contact_sheet.png")


def inventory(artwork, canonical_paths):
    records = []
    for key in ("figure1", "figure2", *sorted(SOURCES)):
        canonical = canonical_paths.get(key)
        old = canonical if key == "figure1" else (
            RELEASE.parent / "publication_typography/figure2.pdf" if key == "figure2"
            else resolve_artifact_path(FINAL / f"{key}.pdf")
        )
        current = artwork.get(key, old)
        plotting, data = PROVENANCE[key]
        assert plotting.is_file() and all(path.is_file() for path in data), (key, plotting, data)
        selected = bool(canonical and sha(current) == sha(canonical))
        fixed = key in CORRECTED
        excluded = key in ("figure1", "figure2")
        records.append(dict(
            figure=key, canonical_pdf=canonical or "", canonical_sha256=sha(canonical) if canonical else "",
            previous_preview=old, previous_sha256=sha(old), latest_preview=current, latest_sha256=sha(current),
            plotting_script=plotting, final_layout_builder=Path(__file__).relative_to(Path.cwd()) if fixed else "",
            source_artifacts=" | ".join(str(path) for path in data),
            source_sha256=" | ".join(sha(path) for path in data),
            installed_latest=selected,
            readiness="author-managed; excluded" if excluded else
            "hold: historical S2 has no native score/plot archive" if key == "supp02" else "preview for approval",
            proposed_paper_pdf="" if excluded or selected or key == "supp02" else canonical or PAPER / f"{key}.pdf",
        ))
    write_csv(OUT / "publication_figure_inventory.csv", records)
    write_csv(OUT / "proposed_promotion.csv", [
        dict(figure=r["figure"], preview=r["latest_preview"], destination=r["proposed_paper_pdf"],
             sha256=r["latest_sha256"])
        for r in records if r["proposed_paper_pdf"]
    ], fieldnames=("figure", "preview", "destination", "sha256"))


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--figures", nargs="+", choices=CORRECTED,
                        help="Render and verify only these figures in the output directory")
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path("paper").resolve()):
        parser.error("Use a separate reproduction directory")
    if args.output.resolve().is_relative_to(OUT.resolve()):
        parser.error("The approved layout is frozen. Pass --output to reproduce into a separate directory.")
    if args.output.resolve().is_relative_to(FINAL.resolve()):
        parser.error("Use a directory outside the approved typography package")
    OUT = args.output
    full_package = args.figures is None
    selected = set(CORRECTED if full_package else args.figures)
    keys = sorted(SOURCES if full_package else selected)
    for key in selected:
        target = OUT / f"{key}.pdf"
        if target.exists() or target.is_symlink():
            parser.error(f"Existing render target {target}; choose a fresh output directory")
    with (PAPER / "promotion_history.csv").open(encoding="utf-8", newline="") as stream:
        canonical_paths = {row["figure"]: Path(row["canonical_path"]) for row in csv.DictReader(stream)}
    protected = set(PAPER.glob("*.pdf")) | set(FINAL.rglob("*.*")) | set(TABLES.rglob("*.csv"))
    protected.add(FIGURES["figure2"])
    protected.add(RELEASE.parent / "publication_typography/figure2.pdf")
    protected.update(path for _, paths in PROVENANCE.values() for path in paths)
    for directory in (SOURCE, CANDIDATES, MAGNETIZATION, FINAL.parent, EVALUATOR):
        protected.update(directory.glob("*.csv"))
    original = {path: sha(path) for path in sorted(protected)}
    saved_integrity = OUT / "input_integrity.csv"
    if saved_integrity.exists():
        with saved_integrity.open(encoding="utf-8", newline="") as stream:
            for record in csv.DictReader(stream):
                path = resolve_artifact_path(record["path"])
                assert sha(path) == record["before_sha256"], f"Protected input changed since prior render: {path}"
    for subdir in ("detail_previews", "preview_178mm"):
        (OUT / subdir).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        render_native(Path(directory), selected)
    rows = []
    artwork = {}
    for key in keys:
        previous = resolve_artifact_path(FINAL / f"{key}.pdf")
        path = OUT / f"{key}.pdf" if key in selected else previous
        result = check_pdf(path, previous, key)
        export_pngs(path, key)
        canonical = canonical_paths.get(key)
        if key in selected and canonical is not None and sha(path) == sha(canonical):
            path.unlink()
            path = canonical
        artwork[key] = path
        rows.append(dict(result, resolved_pdf=path.as_posix()))
        with Image.open(OUT / f"{key}.png") as image, Image.open(OUT / "preview_178mm" / f"{key}.png") as proof:
            assert all(abs(dpi - 450) < .02 for dpi in image.info["dpi"]), key
            assert abs(proof.width / proof.info["dpi"][0] * 25.4 - 178) < .1, key
    write_csv(OUT / "render_checks.csv", rows)
    if full_package:
        write_ink_review(artwork)
        contact_sheet()
        inventory(artwork, canonical_paths)
    integrity = [dict(path=path, before_sha256=before, after_sha256=sha(path))
                 for path, before in original.items()]
    assert all(row["before_sha256"] == row["after_sha256"] for row in integrity)
    write_csv(OUT / "input_integrity.csv", integrity)
    print(f"Verified {len(rows)} PDFs and {len(integrity)} protected inputs.")


if __name__ == "__main__":
    main()

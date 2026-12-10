"""Verify promoted PDFs and the frozen inputs used by their captions."""

import csv
import hashlib
import io
from pathlib import Path
import re
import subprocess

from fontTools.ttLib import TTFont
import pymupdf
from mvpipeline.analysis.artifact_paths import resolve_artifact_path
from mvpipeline.analysis.publication_style import GENERATOR_COLORS
from mvpipeline.enrichment.standardized import sha256_file as digest
from mvpipeline.thermodynamics.stage4_statistics import RELEASE_SCREENS


PAPER = Path("paper/figures")
RELEASE = Path("reproduced/physical_evaluation/publication_release")
LAYOUT = RELEASE / "generator_benchmark/layout_final"
SOURCE = RELEASE / "source_tables"
CANDIDATES = RELEASE / "candidate_characterization"
PALETTE = set(GENERATOR_COLORS.values())


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def verify_artwork():
    actual = {}
    historical_layout = {}
    superseded_layout = {}
    approved = {r["figure"]: r for r in rows(LAYOUT / "render_checks.csv")}
    records = rows(PAPER / "promotion_history.csv")
    for row in records:
        path = Path(row["canonical_path"])
        sha = digest(path)
        assert sha == row["new_sha256"], path
        if row["restore_commit"]:
            previous = Path(row.get("restore_path") or path)
            history = subprocess.check_output(["git", "show", f"{row['restore_commit']}:{previous.as_posix()}"])
            old_sha = hashlib.sha256(history).hexdigest()
            assert old_sha == row["old_sha256"]
            if previous != path:
                historical_layout[previous.name] = old_sha
        if row["approved_preview"]:
            preview = Path(row["approved_preview"])
            assert sha == digest(resolve_artifact_path(preview))
            if preview.is_file():
                assert sha == digest(preview)
            if row["restore_commit"] and previous == path and preview.is_relative_to(LAYOUT):
                superseded_layout[preview.relative_to(LAYOUT).as_posix()] = (path, old_sha)
            with pymupdf.open(path) as document:
                page, = document
                assert page.get_fonts()
                for font in page.get_fonts():
                    base, _, _, blob = document.extract_font(font[0])
                    assert "Ebrima" in base and blob
                    with TTFont(io.BytesIO(blob)) as ttf:
                        assert ttf["OS/2"].usWeightClass == 400
                if approved[row["figure"]]["canonical_model_swatch_fills"] == "True":
                    colors = {"#" + "".join(f"{round(c*255):02X}" for c in color)
                              for drawing in page.get_drawings()
                              for color in (drawing["fill"], drawing["color"])
                              if color is not None and len(color) == 3}
                    colors.update(f"#{span['color']:06X}"
                                  for block in page.get_text("dict")["blocks"]
                                  for line in block.get("lines", []) for span in line["spans"])
                    assert PALETTE <= colors
        actual[path] = sha
    expected = {}
    for line in (PAPER / "SHA256SUMS.txt").read_text().splitlines():
        sha, relative = line.split(maxsplit=1)
        expected[PAPER / relative] = sha
    assert set(expected) == set(PAPER.rglob("*.pdf"))
    mismatches = [path for path, sha in expected.items() if digest(path) != sha]
    assert not set(mismatches) - {PAPER / "fig01_pipeline.pdf"}
    for line in (LAYOUT / "SHA256SUMS.txt").read_text().splitlines():
        sha, relative = line.split("  ", 1)
        layout_path = resolve_artifact_path(LAYOUT / relative)
        observed = digest(layout_path) if layout_path.is_file() else historical_layout.get(relative)
        if relative in superseded_layout:
            canonical, previous_sha = superseded_layout[relative]
            if layout_path == canonical.resolve() and observed == actual[canonical] and sha == previous_sha:
                # The frozen layout hash describes the Git-backed version before the latest promotion.
                observed = previous_sha
        assert observed == sha, relative
    replaced = {Path(r["canonical_path"]) for r in records if r["restore_commit"]}
    frozen = [r for r in rows(LAYOUT / "input_integrity.csv") if Path(r["path"]) not in replaced]
    assert all(digest(resolve_artifact_path(r["path"])) == r["before_sha256"] for r in frozen)
    return len(expected), len(frozen), sum(Path(r["path"]).suffix == ".csv" for r in frozen), mismatches


def verify_numbers():
    qc = rows(RELEASE / "corrected_population_manifest.csv")
    retained = {r["structure_id"] for r in qc if r["release_qc_status"] == "validated"}
    assert len(retained) == 12280
    f3 = rows(SOURCE / "figure3_release_availability.csv")
    assert len(f3) == 10 and sum(int(r["qc_count"]) for r in f3) == len(retained)
    f4 = rows(RELEASE / "figure4_unified_archive/figure4_unified_statistics.csv")
    assert len(f4) == 10 and sum(int(r["n_scored"]) for r in f4) == 18484
    cf = next(r for r in f4 if r["dataset"] == "crystalformer_finetuned")
    assert (cf["n_input"], cf["n_scored"], cf["magnetic_like"]) == ("1999", "1999", "1840")
    budget = rows(RELEASE / "generation_budget.csv")
    assert len(budget) == 10 and all(int(row["generated_candidates"]) == 2000 for row in budget)
    assert abs(float(cf["contrast_q75"]) - 2.490790668) < 1e-9
    assert abs(float(cf["contrast_q95"]) - 3.806195794) < 1e-9
    dft = rows(Path("tables/figure_sources/figure4/Figure4D_summary.csv"))
    assert [(int(r["n_DFT_magnetic"]), int(r["n_magnetic_like"])) for r in dft] == [
        (52, 55), (57, 73), (27, 45), (50, 58),
    ]
    assert sum(int(r["n_DFT_total"]) for r in dft) == 324
    points = rows(SOURCE / "figure5_plot_points.csv")
    assert len(points) == 11210 == len({row["structure_id"] for row in points})
    assert {row["structure_id"] for row in points} <= retained
    expected_counts = {"primary": 1223, "strict": 87}
    for key, (hull, pol, strict) in RELEASE_SCREENS.items():
        ids = {r["structure_id"] for r in points if float(r["screening_b_meV_per_atom"]) <= hull
               and (float(r["predicted_magnetic_polarization_T"]) > pol if strict
                    else float(r["predicted_magnetic_polarization_T"]) >= pol)}
        assert len(ids) == expected_counts[key]
        assert ids == {r["structure_id"] for r in rows(CANDIDATES / f"{key}_qualified_candidates.csv")}
    counts = rows(SOURCE / "figure5_display_counts.csv")
    assert [sum(int(r[field]) for r in counts) for field in
            ("shown_in_focus", "outside_focus", "outside_hull_only", "outside_polarization_only", "outside_both")
            ] == [10279, 931, 655, 214, 62]
    assert list(rows(CANDIDATES / "strict_zoom_window_counts.csv")[0].values()) == [
        "11210", "4323", "6887", "6381", "175", "331", "230", "276", "38",
    ]
    for name in ("a_mass", "a_full_mass", "b_mass"):
        assert {int(r["denominator"]) for r in rows(SOURCE / f"evaluator_{name}.csv")} == {11210}
    agreement = {(int(r["threshold_meV_per_atom"]), int(r["any_pass"]))
                 for r in rows(SOURCE / "evaluator_c_threshold_agreement.csv")}
    assert agreement == {(25, 1878), (50, 2981), (100, 4527)}
    for path in (PAPER / "README.md", PAPER / "figure_captions.md", Path("README.md"), Path("docs/figures/README.md")):
        for target in re.findall(r"\]\(([^ )]+)\)", path.read_text(encoding="utf-8")):
            relative = target.split("#", 1)[0]
            if relative and ":" not in relative:
                assert (path.parent / relative).exists(), (path, target)
    captions = (PAPER / "figure_captions.md").read_text(encoding="utf-8")
    assert set(re.findall(r"^## Figure (S\d+)$", captions, flags=re.M)) == {f"S{i}" for i in range(1, 13) if i != 11}


if __name__ == "__main__":
    pdfs, frozen, csvs, mismatches = verify_artwork()
    verify_numbers()
    print(f"Verified {pdfs} PDF manifest entries, {frozen} immutable inputs including {csvs} CSVs, and cohort counts and thresholds.")
    print(f"Manifest exceptions pending author: {', '.join(path.as_posix() for path in mismatches) or 'none'}")

"""Verify the publication review exports and the frozen-record sensitivity."""

import json
from collections import Counter
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
from PIL import Image, ImageOps
import pymupdf

from audit_periodic_geometry import OUT, STAGE, ID, CO
from mvpipeline.enrichment.standardized import sha256_file
from plot_final_figure5_polish import B_SCREEN, COHORT, COLORS, FOCUS_X, FOCUS_Y, POL, PB, REDESIGN

STEMS = ("figure5_final", "figure5_full_range", "hull_evaluator_polished", "hull_evaluator_polished_full_range")
PALETTE = {"MatterGen": "#527DA3", "Con-CDVAE": "#47A8A0", "CrystalFormer": "#C47B50",
           "CrystaLLM": "#9A5F69", "Crys-JEPA": "#7772A5"}


def verify_sources():
    original = json.loads((STAGE / "validation_report.json").read_bytes())
    assert sha256_file(STAGE / "physical_properties_full.csv") == original["combined_sha256"]
    raw = pd.read_csv(STAGE / "physical_properties_full.csv")
    geometry = pd.read_csv(OUT / "periodic_distances_all_qc.csv")
    pd.testing.assert_series_equal(geometry[ID], raw[ID])
    assert geometry.loc[geometry.periodic_reject, ID].tolist() == [CO]
    np.testing.assert_allclose(geometry.periodic_min_distance_A, geometry.corrected_qc_min_distance_A, atol=1e-7, rtol=0)
    grid = pd.read_csv(OUT / "periodic_qc_yield_and_ranks.csv")
    key = ["level", "group", "mode", "exclude_negative_signed", "threshold_meV", "threshold_T"]
    fields = ["confirmed", "possible", "rank", "generated"]
    pd.testing.assert_frame_equal(grid.loc[grid.snapshot.eq("historical")].set_index(key)[fields],
                                  grid.loc[grid.snapshot.eq("corrected_sensitivity")].set_index(key)[fields])
    source = OUT / "source_tables"
    points = pd.read_csv(source / "figure5_plot_points.csv")
    assert points[ID].tolist() == raw.loc[raw.mode_a_calculation_status.eq("ok") & raw.mode_b_calculation_status.eq("ok"), ID].tolist()
    assert COLORS == PALETTE and points[ID].is_unique and len(points) == 11211
    np.testing.assert_allclose(points[B_SCREEN], points[PB].clip(lower=0), rtol=0, atol=1e-10)
    inside_x, inside_y = points[B_SCREEN].between(*FOCUS_X), points[POL].between(*FOCUS_Y)
    np.testing.assert_array_equal(inside_x & inside_y, points.shown_in_focus)
    assert (points[B_SCREEN].le(50) & points[POL].ge(.5)).sum() == 969
    why = dict(outside_hull_only=~inside_x & inside_y, outside_polarization_only=inside_x & ~inside_y,
               outside_both=~inside_x & ~inside_y)
    counts = pd.read_csv(source / "figure5_display_counts.csv").set_index(COHORT)
    for key, mask in why.items():
        pd.testing.assert_series_equal(
            points.assign(**{key: mask}).groupby(COHORT)[key].sum(), counts[key])
    assert counts.outside_focus.sum() == 932
    review = REDESIGN / "source_tables"
    for part in ("a_mass", "a_full_mass", "b_mass", "ab_points", "c_threshold_agreement", "d_coverage"):
        old = "hull_pattern_diagnostics_d_mass" if part == "a_full_mass" else f"hull_evaluator_comparison_redesign_{part}"
        assert sha256_file(source / f"evaluator_{part}.csv") == sha256_file(review / f"{old}.csv")
    for part, included in (("a_mass", 6480), ("a_full_mass", 11211), ("b_mass", 11211)):
        bins = pd.read_csv(source / f"evaluator_{part}.csv")
        assert bins.denominator.eq(11211).all() and bins["count"].sum() == included
        np.testing.assert_allclose(bins.fraction_of_population, bins["count"]/11211, atol=1e-14, rtol=0)
    return counts


def verify_exports():
    second = OUT / "reproduction_check"
    files = [p.relative_to(second) for p in sorted(second.rglob("*")) if p.is_file()]
    assert {p.stem for p in files if p.suffix == ".pdf"} == set(STEMS)
    assert sum(p.suffix == ".csv" for p in files) == 9
    hashes = {}
    for name in files:
        digest = sha256_file(OUT / name)
        assert digest == sha256_file(second / name), name
        hashes[name.as_posix()] = digest
    (OUT / "publication_reproducibility.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    quality = OUT / "quality_review"
    quality.mkdir(exist_ok=True)
    for format in ("PDF", "PNG"):
        sheet = Image.new("RGB", (1850, 1370), "#e1e6e9")
        for i, stem in enumerate(STEMS):
            if format == "PDF":
                with pymupdf.open(OUT / f"{stem}.pdf") as doc:
                    page, = doc
                    assert {font[3].split("+")[-1] for font in page.get_fonts()} == {"Ebrima"}
                    assert all(page.rect.contains(pymupdf.Rect(word[:4])) for word in page.get_text("words"))
                    content = page.get_text()
                    if stem.startswith("figure5"):
                        assert "Base median" in content and "FT / Refined median" in content
                        colors = {tuple(round(c * 255) for c in drawing[k]) for drawing in page.get_drawings()
                                  for k in ("fill", "color") if drawing.get(k)}
                        for hex in PALETTE.values():
                            assert tuple(bytes.fromhex(hex[1:])) in colors
                    else:
                        for size in ("1,878", "2,981", "4,527"):
                            assert size in content
                    factor = 178 / 25.4 * 300 / page.rect.width
                    pixels = page.get_pixmap(matrix=pymupdf.Matrix(factor, factor), alpha=False)
                    if stem == "figure5_final":
                        pixels.set_dpi(300, 300)
                        pixels.save(quality / "figure5_178mm_at_300dpi.png")
                    picture = Image.frombytes("RGB", (pixels.width, pixels.height), pixels.samples)
            else:
                with Image.open(OUT / f"{stem}.png") as png:
                    assert all(449 < dpi < 451 for dpi in png.info["dpi"])
                    picture = ImageOps.contain(png, (900, 650)).convert("RGB")
            sheet.paste(ImageOps.contain(picture, (900, 650)), ((i % 2) * 925, (i // 2) * 685))
        sheet.save(quality / f"{format.lower()}_contact.png")
    return len(hashes)


def results(path):
    suite = ET.parse(path).find("testsuite")
    failures = sorted((c.get("classname"), c.get("name")) for c in suite.findall("testcase")
                      if c.find("failure") is not None or c.find("error") is not None)
    return int(suite.get("tests")) - len(failures) - int(suite.get("skipped")), failures


def regressions(exact):
    passed, failures = results(OUT / "regression.xml")
    baseline_passed, baseline = results(REDESIGN / "regression_after.xml")
    targeted, targeted_failures = results(OUT / "targeted.xml")
    assert not targeted_failures and failures == baseline and passed == baseline_passed + 3
    classes = Counter(module for module, _ in failures)
    impact = {
        "tests.test_figure4_mp_only_reproduction": "Missing cifmagfilter prevents reproducing the historical external Figure 4 environment comparison.",
        "tests.test_finetuned_annotation_preparation": "Historical test assumes only two FT cohorts. Cohort identity is scientifically significant; the review joins all ten frozen cohort manifests independently.",
        "tests.test_publication_artifacts": "Canonical Figure 1 has a pre-existing manifest digest mismatch. This affects package integrity and requires author reconciliation.",
        "tests.test_reproduction_analysis_v1": "Legacy fixture CSV hash mismatch blocks verification of historical analysis v1. The current review reads frozen Stage 4 values directly.",
        "tests.test_validation_run_config": "One test assumes an older cohort registry. Three compare POSIX paths with Windows wrapper paths, including the output guard message. These affect legacy execution reproducibility.",
    }
    lines = ["# Final regression review", "", f"{targeted} targeted tests passed. Full regression: {passed} passed and "
             f"{len(failures)} pre-existing failures. The failure IDs match exactly. The three new passing tests cover periodic QC.",
             f"The repeated export is byte-identical for {exact} PDFs, PNGs and figure CSVs.", "",
             "| Failing test module | Count | Scientific or operational significance |", "| --- | ---: | --- |",
             *[f"| `{module}` | {n} | {impact[module]} |" for module, n in sorted(classes.items())], "",
             "## Failure IDs", "", *[f"- `{module}::{test}`" for module, test in failures]]
    (OUT / "regression_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{targeted} targeted passes; regression {passed} passes / {len(failures)} unchanged failures; {exact} identical exports")


if __name__ == "__main__":
    verify_sources()
    regressions(verify_exports())

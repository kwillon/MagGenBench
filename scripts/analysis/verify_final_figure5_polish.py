"""Check the frozen inputs, reproduced outputs, and final regression baseline."""

import json
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
from PIL import Image, ImageOps
import pymupdf

from plot_final_figure5_polish import BASE, B_SCREEN, COHORT, FOCUS_X, FOCUS_Y, ID, OUT, PA, PB, POL, REDESIGN, SIGNED, STAGE
from mvpipeline.enrichment.standardized import sha256_file

STEMS = ("figure5_final", "figure5_final_unshaded", "figure5_full_range",
         "hull_evaluator_polished", "hull_evaluator_polished_full_range")


def verify_sources():
    raw = pd.read_csv(STAGE / "physical_properties_full.csv")
    common = raw.loc[raw.mode_a_calculation_status.eq("ok") & raw.mode_b_calculation_status.eq("ok")].set_index(ID)
    plot = pd.read_csv(OUT / "source_tables/figure5_plot_points.csv").set_index(ID)
    pd.testing.assert_index_equal(plot.index, common.index)
    pd.testing.assert_series_equal(plot[POL], common[POL])
    pd.testing.assert_series_equal(plot[COHORT], common[COHORT])
    for mode, col in (("a", PA), ("b", PB)):
        np.testing.assert_allclose(plot[col], 1000 * common[f"mode_{mode}_{SIGNED}"], atol=1e-10, rtol=0)
    visible = plot[B_SCREEN].between(*FOCUS_X) & plot[POL].between(*FOCUS_Y)
    assert visible.sum() == 10279 and len(common) == 11211
    np.testing.assert_array_equal(visible, plot.shown_in_focus)
    np.testing.assert_allclose(plot[B_SCREEN], plot[PB].clip(lower=0), atol=1e-10, rtol=0)
    assert (plot[POL].max() > 12.73 and visible[plot.generator.eq("CrystaLLM")].sum() == 196)
    for part in ("a_mass", "b_mass", "ab_points", "c_threshold_agreement", "d_coverage", "a_full_mass"):
        if part == "a_full_mass":
            old = "hull_pattern_diagnostics_d_mass"
        else:
            old = f"hull_evaluator_comparison_redesign_{part}"
        assert sha256_file(OUT / f"source_tables/evaluator_{part}.csv") == sha256_file(REDESIGN / f"source_tables/{old}.csv")
    candidates = pd.read_csv(OUT / "physical_plausibility_candidates.csv")
    assert len(candidates) == 277 and candidates[ID].is_unique
    expected = raw.loc[raw[POL].gt(3)]
    assert set(candidates[ID]) == set(expected[ID])


def test_summary(path):
    suite = ET.parse(path).find("testsuite")
    ids = sorted((row.get("classname"), row.get("name")) for row in suite.findall("testcase")
                 if row.find("failure") is not None or row.find("error") is not None)
    return int(suite.get("tests")) - len(ids) - int(suite.get("skipped")), ids


def verify_reproduction():
    second = OUT / "reproduction_check"
    files = [p.relative_to(second) for p in sorted(second.rglob("*")) if p.is_file()]
    assert {p.stem for p in files if p.suffix == ".pdf"} == set(STEMS)
    assert sum(p.suffix == ".csv" for p in files) >= 12
    identical = {}
    for path in files:
        digest = sha256_file(OUT / path)
        if digest != sha256_file(second / path):
            raise ValueError(f"Reproduced output differs: {path}")
        identical[path.as_posix()] = digest
    (OUT / "publication_reproducibility.json").write_text(json.dumps(identical, indent=2) + "\n", encoding="utf-8")
    return len(identical)


def verify_rendering():
    quality = OUT / "quality_review"
    quality.mkdir(exist_ok=True)
    for kind in ("pdf", "png"):
        sheet = Image.new("RGB", (1930, 2130), "#e1e6e9")
        for i, stem in enumerate(STEMS):
            path = OUT / f"{stem}.{kind}"
            if kind == "pdf":
                with pymupdf.open(path) as doc:
                    page, = doc
                    assert {f[3].split("+")[-1] for f in page.get_fonts()} == {"Ebrima"}
                    assert all(page.rect.contains(pymupdf.Rect(word[:4])) for word in page.get_text("words"))
                    sizes = {round(item["size"], 1) for block in page.get_text("dict")["blocks"]
                             for line in block.get("lines", ()) for item in line["spans"]}
                    assert {9.5, 11.5, 14.5} <= sizes
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25), alpha=False)
                    source = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                ImageOps.contain(source, (1430, 1000)).save(quality / f"{stem}_pdf.png")
            else:
                with Image.open(path) as png:
                    assert all(449 < val < 451 for val in png.info["dpi"])
                    source = ImageOps.contain(png, (950, 690)).convert("RGB")
            sheet.paste(ImageOps.contain(source, (950, 690)), ((i % 2)*960, (i // 2)*710))
        sheet.save(quality / f"{kind}_contact.png")


def main():
    verify_sources()
    passed, failures = test_summary(OUT / "regression.xml")
    baseline_passed, baseline = test_summary(REDESIGN / "regression_after.xml")
    targeted, targeted_failures = test_summary(OUT / "targeted.xml")
    if passed != baseline_passed or failures != baseline or targeted_failures:
        raise ValueError("Current regression differs from the publication redesign baseline")
    exact = verify_reproduction()
    verify_rendering()
    report = ["# Publication polish verification", "",
              f"Targeted tests: {targeted} passed. Regression: {passed} passed and {len(failures)} pre-existing failures. "
              f"All baseline failure IDs match. New failures: zero.", "",
              f"The second export produced {exact} identical figure, source and overlap files. The separate plausibility "
              "audit was reproduced byte-for-byte. Figure points match the frozen complete-mode CSV. "
              "The evaluator panel inputs match the previous figure source tables exactly.", "",
              "All five PDF pages use embedded Ebrima. The verified type sizes are 14.5 pt for panel titles, "
              "11.5 pt for axis labels and 9.5 pt for ticks. Both PDF renders and 450 dpi PNG previews "
              "are available in quality_review/.", "",
              "## Existing failure IDs", "", *[f"- `{module}::{test}`" for module, test in failures]]
    (OUT / "regression_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"{targeted} targeted tests; {passed} regression passes; {exact} identical outputs")


if __name__ == "__main__":
    main()

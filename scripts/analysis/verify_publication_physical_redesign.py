"""Verify publication panel sources, deterministic exports and regression status."""

import json
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import pymupdf
from PIL import Image, ImageOps

from audit_publication_hull_patterns import BASE, OUT, STAGE, ID, COHORT, SIGNED, SCREEN
from mvpipeline.enrichment.standardized import sha256_file

ALT1 = "figure5_alternative1_minimal"
ALT2 = "figure5_alternative2_integrated"
SUPP = "hull_evaluator_comparison_redesign"
POL = "predicted_magnetic_polarization_T"


def source(name):
    return pd.read_csv(OUT / "source_tables" / f"{name}.csv")


def check_panel_data():
    full = pd.read_csv(STAGE / "physical_properties_full.csv").set_index(ID)
    paired = full.loc[full[["mode_a_calculation_status", "mode_b_calculation_status"]].eq("ok").all(axis=1)]
    if len(full) != 12281 or len(paired) != 11211 or not full.index.is_unique:
        raise ValueError("Unexpected source populations")
    for name, original in ((f"{ALT1}_points", paired), (f"{ALT2}_b_qc_points", full), (f"{ALT2}_c_points", paired),
                           (f"{SUPP}_ab_points", paired)):
        table = source(name).set_index(ID)
        pd.testing.assert_index_equal(table.index, original.index)
        pd.testing.assert_series_equal(table[COHORT], original[COHORT])
        for mode in ("a", "b"):
            col = f"d_{mode}_meV_per_atom"
            if col in table:
                np.testing.assert_allclose(table[col], 1000 * original[f"mode_{mode}_{SIGNED}"], atol=1e-9, rtol=0)
        if POL in table:
            np.testing.assert_allclose(table[POL], original[POL], atol=1e-12, rtol=0)
    moments = source(f"{ALT2}_b_intervals").set_index(COHORT)
    expected = full.groupby(COHORT)[POL].quantile([.05, .25, .5, .75, .95]).unstack().loc[moments.index]
    np.testing.assert_allclose(moments.drop(columns="n"), expected, atol=1e-12, rtol=0)
    ecdf = source(f"{ALT2}_a_ecdf")
    for (key, mode), actual in ecdf.groupby([COHORT, "mode"]):
        values = 1000 * paired.loc[paired[COHORT].eq(key), f"mode_{mode.lower()}_{SCREEN}"]
        xs, counts = np.unique(values, return_counts=True)
        np.testing.assert_allclose(actual.screening_meV_per_atom, xs, atol=1e-9, rtol=0)
        np.testing.assert_allclose(actual.cdf, counts.cumsum() / len(values), atol=1e-12, rtol=0)

    a, b = (paired[f"mode_{m}_{SIGNED}"] for m in ("a", "b"))
    focus_count = (a.between(-.1, .25) & b.between(-.1, .25)).sum()
    for name, expected_count in ((f"{ALT2}_c_mass", len(paired)), (f"{SUPP}_a_mass", focus_count),
                                 (f"{SUPP}_b_mass", len(paired)), ("hull_pattern_diagnostics_d_mass", len(paired)),
                                 ("joint_density_design_comparison_bin_mass", len(paired))):
        table = source(name)
        if table["count"].sum() != expected_count:
            raise ValueError(f"Population is not conserved in {name}")
        np.testing.assert_allclose(table.fraction_of_population, table["count"] / len(paired), atol=1e-12, rtol=0)

    budget = pd.read_csv(BASE / "final_validation/generation_budget_verified.csv").set_index(COHORT)
    y = source(f"{ALT2}_d_yield")
    for row in y.itertuples():
        pool = (paired if row.population == "common_complete" else full)
        pool = pool.loc[pool[COHORT].eq(row.group)]
        valid = pool[f"mode_{row.mode}_calculation_status"].eq("ok")
        energy = pool[f"mode_{row.mode}_{SCREEN}"]
        threshold = energy.le(.05 + 1e-9)
        magnetic = pool[POL].ge(.5)
        qualification = valid & threshold & magnetic
        if row.negative_signed_policy == "exclude":
            qualification &= pool[f"mode_{row.mode}_{SIGNED}"].ge(0)
        unknown = ~valid & magnetic & (threshold | energy.isna())
        assert row.complete == valid.sum() and row.qualified == qualification.sum()
        assert row.generated == budget.at[row.group, "generated_candidates"]
        np.testing.assert_allclose(row.confirmed_per_generated, qualification.sum() / row.generated, atol=1e-12)
        if row.population != "common_complete":
            assert row.possible_unresolved == unknown.sum()
            np.testing.assert_allclose(row.upper_per_generated, (qualification.sum() + unknown.sum()) / row.generated,
                                       atol=1e-12)


def read_regression(name):
    suite = ET.parse(OUT / name).find("testsuite")
    failed = sorted((t.get("classname"), t.get("name")) for t in suite.findall("testcase")
                    if t.find("failure") is not None or t.find("error") is not None)
    passed = int(suite.get("tests")) - len(failed) - int(suite.get("skipped"))
    return passed, failed


def regression():
    before, baseline = read_regression("regression_before.xml")
    after, latest = read_regression("regression_after.xml")
    targeted, failures = read_regression("targeted.xml")
    if baseline != latest or before != after or failures:
        raise ValueError("Regression results differ from the measured baseline")
    lines = ["# Physical publication redesign regression", "",
             f"Baseline and post-change suites both returned {after} passed and {len(latest)} failed. "
             f"The failure identity sets match exactly. New failures 0. Targeted tests {targeted} passed.", "",
             "The existing failures concern Figure 4 environment setup, legacy cohort registries and Windows wrapper paths, "
             "historical CSV fixture hashes, and the pre-existing canonical Figure 1 checksum entry.", "",
             "## Existing failure IDs", "", *[f"- `{cls}::{name}`" for cls, name in latest]]
    (OUT / "regression_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def verify_files():
    repeat = OUT / "reproduction_check"
    hashes = {}
    for expected in sorted(repeat.rglob("*")):
        if expected.is_file():
            rel = expected.relative_to(repeat)
            digest = sha256_file(OUT / rel)
            if sha256_file(expected) != digest:
                raise ValueError(f"Export differs on regeneration: {rel}")
            hashes[rel.as_posix()] = digest
    expected_figures = {ALT1, ALT2, SUPP, "joint_density_design_comparison", "hull_pattern_diagnostics",
                        "hull_pattern_by_generator"}
    if {p.stem for p in repeat.glob("*.pdf")} != expected_figures:
        raise ValueError("Missing publication or diagnostic export")
    (OUT / "reproduction_checksums.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    qa = OUT / "quality_review"
    qa.mkdir(exist_ok=True)
    for ext in ("pdf", "png"):
        sheet = Image.new("RGB", (1940, 1980), "#e3e8eb")
        for i, name in enumerate(sorted(expected_figures)):
            original = OUT / f"{name}.{ext}"
            if ext == "pdf":
                with pymupdf.open(original) as doc:
                    page = doc[0]
                    assert len(doc) == 1 and page.get_fonts() and all("Ebrima" in row[3] for row in page.get_fonts())
                    assert all(page.rect.contains(pymupdf.Rect(word[:4])) for word in page.get_text("words"))
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(1.35, 1.35), alpha=False)
                    picture = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                ImageOps.contain(picture, (1500, 1200)).save(qa / f"{name}_pdf.png")
            else:
                with Image.open(original) as picture:
                    assert 449 < picture.info["dpi"][0] < 451
                    picture = ImageOps.contain(picture, (940, 630)).convert("RGB")
            sheet.paste(ImageOps.contain(picture, (940, 630)), ((i % 2) * 970, (i // 2) * 660))
        sheet.save(qa / f"{ext}_contact.png")
    return len(hashes)


if __name__ == "__main__":
    check_panel_data()
    regression()
    print(f"Panel provenance, test baseline and {verify_files()} byte-identical publication artifacts verified.")

"""Verify released tables, render figure proofs, and inventory output hashes."""

import csv
from io import BytesIO
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image, ImageOps
from fontTools.ttLib import TTFont
import pymupdf

from audit_periodic_geometry import CO, STAGE
from build_physical_publication_release import OUT
from mvpipeline.analysis.publication_style import GENERATOR_COLORS
from mvpipeline.enrichment.standardized import sha256_file


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def verify_tables():
    historical = STAGE / "physical_properties_full.csv"
    old = rows(historical)
    metadata = json.loads((STAGE / "validation_report.json").read_bytes())
    assert sha256_file(historical) == metadata["combined_sha256"]
    active = rows(OUT / "physical_properties_release.csv")
    assert active == [row for row in old if row["structure_id"] != CO]
    assert len(active) == 12280
    assert sum(r["mode_a_calculation_status"] == "ok" for r in active) == 12137
    assert sum(r["mode_b_calculation_status"] == "ok" for r in active) == 11210
    gen = rows(OUT / "generation_qc_release_manifest.csv")
    assert len(gen) == 20000 and sum(r["release_qc_status"] == "validated" for r in gen) == 12280
    changed, = [r for r in gen if r["historical_qc_status"] != r["release_qc_status"]]
    assert changed["sample_uid"] == CO and changed["release_qc_reason"] == "physically_impossible_distance"
    folder = OUT / "source_tables"
    plot = rows(folder / "figure5_plot_points.csv")
    assert len(plot) == 11210 and {r["structure_id"] for r in plot} == {
        r["structure_id"] for r in active if r["mode_a_calculation_status"] == r["mode_b_calculation_status"] == "ok"}
    focus = rows(folder / "figure5_display_counts.csv")
    expected = {"outside_hull_only": 655, "outside_polarization_only": 214, "outside_both": 62, "outside_focus": 931}
    for field, count in expected.items():
        assert sum(int(r[field]) for r in focus) == count
    for name, n in (("a_mass", 6480), ("b_mass", 11210), ("a_full_mass", 11210)):
        bins = rows(folder / f"evaluator_{name}.csv")
        assert {int(r["denominator"]) for r in bins} == {11210} and sum(int(r["count"]) for r in bins) == n
    impact = json.loads((OUT / "composition_release_summary.json").read_bytes())
    assert impact["stoichiometry_corrections"] == 582 and impact["release_crystalformer_base"]["n"] == 1083
    assert impact["dedup_matching_pairs_entered"] == impact["dedup_matching_pairs_left"] == 0


def figure_proofs():
    proofs = OUT / "quality_review"
    proofs.mkdir(exist_ok=True)
    pdfs = sorted(path for path in OUT.rglob("*.pdf") if path.with_suffix(".png").is_file()
                  and "figure6_components" not in path.relative_to(OUT).parts)
    assert len(pdfs) >= 8
    sheet = Image.new("RGB", (1900, 625*((len(pdfs)+1)//2)), "#e2e6e8")
    for index, path in enumerate(pdfs):
        with pymupdf.open(path) as doc:
            page, = doc
            assert any("Ebrima" in item[3] for item in page.get_fonts())
            if path.stem in {"figure5_final", "figure5_full_range", "hull_evaluator_polished",
                             "hull_evaluator_polished_full_range", "magnetization_supplement"}:
                colors = {tuple(round(component * 255) for component in drawing[key])
                          for drawing in page.get_drawings() for key in ("fill", "color")
                          if drawing.get(key) is not None}
                assert {tuple(bytes.fromhex(color[1:])) for color in GENERATOR_COLORS.values()} <= colors, path
                for font in page.get_fonts():
                    assert "Ebrima" in font[3], (path, font)
                    embedded = doc.extract_font(font[0])[3]
                    with TTFont(BytesIO(embedded)) as ttfont:
                        assert ttfont["OS/2"].usWeightClass == 400, (path, font)
            label = page.get_text()
            if path.stem == "figure5_final":
                assert "Predicted energy above hull" in label and "Predicted magnetic polarization" in label
                scale = (178 / 25.4) * 300 / page.rect.width
                proof = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                proof.save(proofs / "figure5_178mm_300dpi.png")
            for word in page.get_text("words"):
                rect = pymupdf.Rect(word[:4])
                if page.rect.contains(rect):
                    continue
                # Font ascender bounds can cross an edge while the ink remains inside.
                pix = page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=rect, alpha=False)
                ink = ImageOps.invert(Image.frombytes("RGB", (pix.width, pix.height), pix.samples)).getbbox()
                assert ink is not None, (path, word[4])
                left, top, right, bottom = ink
                assert (rect.x0 >= 0 or left > 0) and (rect.y0 >= 0 or top > 0), (path, word[4])
                assert (rect.x1 <= page.rect.x1 or right < pix.width), (path, word[4])
                assert (rect.y1 <= page.rect.y1 or bottom < pix.height), (path, word[4])
            pix = page.get_pixmap(matrix=pymupdf.Matrix(1.3, 1.3), alpha=False)
            proof_name = "_".join(path.relative_to(OUT).with_suffix("").parts)
            pix.save(proofs / f"{proof_name}_proof.png")
            plot = ImageOps.contain(Image.frombytes("RGB", (pix.width, pix.height), pix.samples), (920, 600))
            sheet.paste(plot, ((index % 2)*950, (index//2)*625))
        assert path.with_suffix(".png").is_file()
    sheet.save(proofs / "release_contact_sheet.png")
    return pdfs


def write_checksums():
    # The manifest identifies scientific outputs and retained inputs. Transient
    # rendering components, test timing, and caches are excluded.
    files = sorted(p for p in OUT.rglob("*") if p.is_file() and p.suffix in (".csv", ".md", ".pdf", ".png", ".json")
                   and not p.name.endswith(".bars.pdf")
                   and not {"quality_review", "figure6_components"}.intersection(p.relative_to(OUT).parts))
    files += sorted(Path("paper/figures").glob("fig0[1-7]*.pdf"))
    files += [STAGE / "physical_properties_full.csv", STAGE / "validation_report.json"]
    files += [Path("docs") / name for name in ("publication_release_readiness.md", "release_figure1_author_edits.md",
                                               "release_manuscript_map.md", "release_regression.md",
                                               "figures/figure4_release_reconciliation.md", "magnetization_release.md")]
    checksums = [f"{sha256_file(path)}  {path.as_posix()}" for path in files]
    (OUT / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")


def main():
    verify_tables()
    suite = ET.parse(OUT / "regression.xml").find("testsuite")
    assert int(suite.get("tests")) == 481 and int(suite.get("failures")) == 1 and int(suite.get("errors")) == 0
    failing = [r.get("name") for r in suite.findall("testcase") if r.find("failure") is not None]
    assert failing == ["test_all_publication_pdf_checksums"]
    rendered = figure_proofs()
    write_checksums()
    print(f"Release population and preserved predictions verified, {len(rendered)} PDF previews rendered, checksums saved.")


if __name__ == "__main__":
    main()

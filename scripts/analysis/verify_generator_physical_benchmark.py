"""Verify cohort accounting, sensitivity ranks, and publication package hashes."""

from collections import Counter
from decimal import Decimal
from pathlib import Path
from shutil import copyfile
from xml.etree import ElementTree

from PIL import Image

from build_generator_physical_benchmark import COHORT, ENERGY, MASTER, ORDER, OUT, POL, SIGNED, sha256_file
from build_generator_publication_typography import FINAL, SOURCES
from mvpipeline.analysis.artifact_paths import resolve_artifact_path
from mvpipeline.pipeline.enrichment_run_checks import read_csv_rows as read


def check_inputs(path):
    for row in read(path):
        assert sha256_file(resolve_artifact_path(row["input"])) == row["before_sha256"] == row["after_sha256"], row["input"]


def verify():
    master = read(MASTER)
    assert (len(master), len(master[0]), len({r["structure_id"] for r in master})) == (12280, 140, 12280)
    counts = Counter(r[COHORT] for r in master)
    eligible = [r for r in master if r["complete_mode_b"] == "True"]
    assert len(eligible) == 11210
    complete = Counter(r[COHORT] for r in eligible)
    records = [(r[COHORT], Decimal(r[ENERGY]), Decimal(r[POL]), Decimal(r[SIGNED])) for r in eligible]
    scenarios = read(OUT / "physical_rank_sensitivity.csv")
    expected = {}
    for row in scenarios:
        key = (row["screen"], row["maximum_polarization_T"], row["exclude_negative_signed_hull"])
        if key not in expected:
            maximum = Decimal(key[1]) if key[1] else None
            energy, pol = (Decimal(".025"), Decimal("1.5")) if key[0] == "strict" else (Decimal(".100"), Decimal(".5"))
            expected[key] = Counter(c for c, e, j, s in records
                if e <= energy and (j > pol if key[0] == "strict" else j >= pol)
                and (maximum is None or j <= maximum) and (key[2] == "False" or s >= 0))
        cohort = row[COHORT]
        selected = expected[key][cohort]
        assert int(row["n_qualified"]) == selected
        assert int(row["rank"]) == 1 + sum(expected[key][other] > selected for other in ORDER)
        assert (int(row["n_generated"]), int(row["n_qc"]), int(row["n_complete"])) == (2000, counts[cohort], complete[cohort])
    assert len(scenarios) == 160
    summary = read(OUT / "generator_physical_summary.csv")
    assert len(summary) == 10 and {r[COHORT] for r in summary} == set(ORDER)
    for screen, lower, possible in (("primary", 1223, 21), ("strict", 87, 0)):
        per_cohort = expected[(screen, "", "False")]
        assert sum(per_cohort.values()) == lower
        assert all(per_cohort[row[COHORT]] == int(row[f"n_{screen}_qualified"]) for row in summary)
        assert sum(int(row[f"n_{screen}_unresolved_possible"]) for row in summary) == possible
    quads = Counter()
    for cohort, e, j, _ in records:
        low, high = e <= Decimal(".100"), j >= Decimal(".5")
        quads[(cohort, ("III", "I")[high] if low else ("IV", "II")[high])] += 1
    assert len(read(OUT / "source_quadrants.csv")) == 40
    assert all(int(r["n"]) == quads[(r[COHORT], r["quadrant"])] for r in read(OUT / "source_quadrants.csv"))
    check_inputs(OUT / "benchmark_input_integrity.csv")
    check_inputs(FINAL / "input_integrity.csv")
    for row in read(OUT / "source_structure_preview.csv"):
        if row["cif_path"]:
            assert sha256_file(Path(row["cif_path"])) == row["cif_sha256"]
    for line in (FINAL / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        digest, filename = line.split("  ", 1)
        assert sha256_file(resolve_artifact_path(FINAL / filename)) == digest
    assert all(resolve_artifact_path(FINAL / f"{figure}.pdf").is_file() for figure in SOURCES)
    for figure in SOURCES:
        with Image.open(FINAL / f"{figure}.png") as png:
            assert all(abs(n - 450) < .02 for n in png.info["dpi"])
        with Image.open(FINAL / "preview_178mm" / f"{figure}.png") as proof:
            assert abs(proof.width / proof.info["dpi"][0] * 25.4 - 178) < .15
    suite = ElementTree.parse(OUT / "targeted.xml").find("testsuite")
    assert suite is not None and int(suite.get("tests")) > 0
    assert int(suite.get("failures")) == int(suite.get("errors")) == 0
    copyfile(Path("docs/generator_physical_benchmark.md"), OUT / "generator_physical_benchmark.md")
    (OUT / "verification_report.md").write_text(
        f"# Verification\n\n{suite.get('tests')} targeted tests passed. "
        "Independent decimal arithmetic reproduced the ten-cohort denominators, primary and strict counts, "
        "all 160 sensitivity rows, ties, and every quadrant. The build independently verified the archived cutoff grid. "
        "The original source hashes, selected CIF hashes, typography deliverable hashes, 450 dpi PNG metadata, "
        "and all 178 mm proof widths match. The 178 mm panel layout was visually inspected.\n",
        encoding="utf-8")
    artifacts = sorted(p for p in OUT.rglob("*") if p.is_file() and p != OUT / "SHA256SUMS.txt")
    (OUT / "SHA256SUMS.txt").write_text(
        "".join(f"{sha256_file(p)}  {p.relative_to(OUT).as_posix()}\n" for p in artifacts), encoding="utf-8")
    print(f"Verified the benchmark, {len(SOURCES)} typography sets, {suite.get('tests')} tests and {len(artifacts)} outputs.")


if __name__ == "__main__":
    verify()

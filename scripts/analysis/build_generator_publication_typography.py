"""Prepare second-pass previews from the latest publication artwork."""

import argparse
from pathlib import Path

import pandas as pd

from build_candidate_publication import BASE, OUT as CANDIDATES, RELEASE
from build_generator_physical_benchmark import OUT
from build_publication_typography_previews import contact_sheet, render, sha, write_table
from mvpipeline.analysis.typography import PUBLICATION_FINAL_INCREASE_PT

APPROVED = BASE / "publication_typography"
FINAL = OUT / "typography_final"
SOURCES = {name: APPROVED / f"{name}.pdf" for name in (
    "figure3", "figure4", "figure6", "figure7", "supp01", "supp02", "supp03", "supp04",
    "supp_evaluator_near_hull", "supp_evaluator_full_range", "supp_magnetization"
)}
SOURCES.update({"figure5": CANDIDATES / "figure5.pdf",
    "supp_figure5_full_range": CANDIDATES / "signed_full_range_100meV.pdf",
    "supp_strict_screening": CANDIDATES / "strict_screening_full_range.pdf",
    "supp_strict_screening_zoom": CANDIDATES / "strict_screening_zoom.pdf",
    "supp_generator_physical_benchmark": OUT / "supp_generator_physical_benchmark.pdf",
    "supp_generator_structure_preview": OUT / "supp_generator_structure_preview.pdf",
})


def build(output, selection):
    protected = (APPROVED, CANDIDATES, Path("paper"))
    if any(output.resolve().is_relative_to(p.resolve()) for p in protected):
        raise ValueError("Typography previews require a separate output directory")
    sources = {key: SOURCES[key] for key in selection}
    fingerprints = {p: sha(p) for p in sorted(
        set(sources.values()) | set(Path("paper/figures").glob("*.pdf")) | {APPROVED / "figure2.pdf"}
        | set(RELEASE.glob("*.csv")) | set((RELEASE / "source_tables").glob("*.csv"))
        | set(CANDIDATES.glob("*.csv")) | set(APPROVED.glob("*.csv")) | set(OUT.glob("*.csv")))}
    (output / "preview_178mm").mkdir(parents=True, exist_ok=True)
    records = []
    for key, path in sources.items():
        records.extend(render(key, path, output, final=True))
        print(f"{key}: verified and exported", flush=True)
    contact_sheet(output, sources)
    write_table(output / "font_sizes_by_label.csv", records)
    fine = pd.DataFrame(records)
    fine["increase_pt"] = (fine["Updated font size"] - fine["Previous font size"]).round(2)
    roles = fine.groupby(["Figure", "Text element"], sort=False)
    def values(series):
        return " / ".join(f"{size:g}" for size in sorted(set(series)))
    report = roles.agg(**{
        "Previous font size (pt)": ("Previous font size", values),
        "Updated font size (pt)": ("Updated font size", values),
        "Increase (pt)": ("increase_pt", values),
        "Layout changes": ("Layout changes", lambda x: " | ".join(sorted(set(x)))),
        "Labels": ("Text", "size"),
    }).reset_index()
    report["Requested increase (pt)"] = report["Text element"].map(PUBLICATION_FINAL_INCREASE_PT)
    report["Verification status"] = "Measured PDF font sizes, embedded regular weight, fixed page boxes, graphics, and text"
    report.to_csv(output / "typography_report.csv", index=False, lineterminator="\n", encoding="utf-8-sig")
    after = {p: sha(p) for p in fingerprints}
    assert after == fingerprints
    write_table(output / "input_integrity.csv", [
        {"input": path.as_posix(), "before_sha256": digest, "after_sha256": after[path]}
        for path, digest in fingerprints.items()
    ])
    outputs = sorted(p for p in output.rglob("*") if p.is_file() and p.suffix in {".pdf", ".png", ".csv"})
    (output / "SHA256SUMS.txt").write_text(
        "".join(f"{sha(p)}  {p.relative_to(output).as_posix()}\n" for p in outputs), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=FINAL)
    parser.add_argument("figures", nargs="*")
    args = parser.parse_args()
    build(args.output, args.figures or SOURCES)

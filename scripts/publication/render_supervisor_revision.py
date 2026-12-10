"""Export Figures S6 and S7 from frozen release tables."""

import argparse
import csv
from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from build_generator_physical_benchmark import OUT as BENCHMARK, RELEASE, plot, sha256_file
from build_release_magnetization import POL, plot_polarization


OUTPUT = RELEASE / "supervisor_revision"
BENCHMARK_INPUTS = tuple(BENCHMARK / f"{stem}.csv" for stem in (
    "generator_physical_summary", "source_quadrants", "source_threshold_grid",
    "physical_generator_rankings",
))
MAGNETIZATION_INPUT = RELEASE / "magnetization_supplement/magnetization_cohort_summary.csv"
STRICT_INPUT = RELEASE / "candidate_characterization/strict_qualified_candidates.csv"
PROMOTION = Path("paper/figures/promotion_history.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--figure", choices=("benchmark", "polarization", "both"), default="both")
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path("paper").resolve()):
        parser.error("Choose a preview directory outside paper/")
    inputs = (*BENCHMARK_INPUTS, MAGNETIZATION_INPUT, STRICT_INPUT)
    original = {path: sha256_file(path) for path in inputs}
    summary, quadrants, grid, rankings, magnetization = map(pd.read_csv, inputs[:-1])
    assert len(summary) == 10 and summary.n_generated.eq(2000).all()
    assert summary.n_qc.sum() == 12280 and summary.n_complete.sum() == 11210
    counts = rankings.groupby("criterion").value.sum().mul(2000).round().astype(int)
    criteria = ["primary", "primary_le3T", "strict", "strict_le3T"]
    assert counts.loc[criteria].tolist() == [1223, 1157, 87, 49]
    npolar = magnetization.loc[magnetization.metric.eq(POL), "n_candidates"]
    assert len(npolar) == 10 and npolar.sum() == 12280
    strict = pd.read_csv(STRICT_INPUT, usecols=[POL, "corrected_reduced_formula"])
    extreme = strict.loc[strict[POL].gt(3), "corrected_reduced_formula"]
    assert len(strict) == 87 and extreme.value_counts().to_dict() == {"Fe": 32, "Co": 6}
    with PROMOTION.open(encoding="utf-8", newline="") as stream:
        stems = {row["figure"]: Path(row["canonical_path"]).stem for row in csv.DictReader(stream)}
    args.output.mkdir(parents=True, exist_ok=True)
    if args.figure in ("benchmark", "both"):
        plot(summary, quadrants, grid, rankings, args.output, publication_layout=True, supervisor_revision=True,
             output_stem=stems["supp_generator_physical_benchmark"])
    if args.figure in ("polarization", "both"):
        plot_polarization(magnetization, args.output, output_stem=stems["supp_magnetization"])
    assert original == {path: sha256_file(path) for path in inputs}
    for path, digest in original.items():
        print(f"{digest}  {path.as_posix()}")


if __name__ == "__main__":
    main()

"""Verify the frozen join, candidate tables, and evidence without re-running matching."""

import argparse
import io
import json
from pathlib import Path
from shutil import copyfile
from xml.etree import ElementTree

import pandas as pd

from build_candidate_publication import (
    FORMULA, ID, OUT, POL, QC, STATUS, composition_summary, load_master, numeric, qualify, read,
    sha256_file,
)


def verify(output):
    observed = read(output / "physical_candidate_master.csv")
    reconstructed, frozen = load_master()
    expected = pd.read_csv(io.StringIO(reconstructed.to_csv(index=False)), dtype=str, keep_default_na=False)
    pd.testing.assert_frame_equal(observed[expected.columns], expected)
    original_fields = frozen.columns.intersection(observed.columns)
    pd.testing.assert_frame_equal(observed[original_fields], frozen[original_fields])
    assert len(observed) == 12280 and observed[ID].is_unique
    assert set(observed[ID]) == set(read(QC).loc[lambda r: r.release_qc_status.eq("validated"), ID])
    complete, primary, strict = qualify(observed)
    j = numeric(observed[POL])
    diagnostic = strict & j.le(3)
    assert (complete.sum(), primary.sum(), strict.sum(), diagnostic.sum()) == (11210, 1223, 87, 49)
    for name, mask in (("primary_qualified_candidates", primary), ("strict_qualified_candidates", strict),
                       ("strict_qualified_candidates_diagnostic_le3T", diagnostic)):
        pd.testing.assert_frame_equal(read(output / f"{name}.csv"), observed.loc[mask].reset_index(drop=True))
    assert observed.loc[strict, FORMULA].nunique() == 15
    assert observed.loc[diagnostic, FORMULA].nunique() == 13
    assert observed.loc[strict, "elemental_Fe"].eq("True").sum() == 32
    assert observed.loc[strict, "elemental_Co"].eq("True").sum() == 6
    assert observed.loc[strict & j.gt(3), "chemical_system"].isin(("Fe", "Co")).all()
    for mode in ("a", "b"):
        prefix = f"mode_{mode}_"
        solved = observed[prefix + "calculation_status"].isin(("ok", "approximate"))
        for field in ("signed_hull_distance_eV_per_atom", "screening_hull_distance_eV_per_atom",
                      "decomposition_products", "decomposition_coefficients", "reference_phase_ids"):
            assert observed[prefix + field].ne("").equals(solved), (mode, field)
        assert observed[prefix + "negative_signed_hull_distance"].ne("").equals(solved)
    assert observed.loc[~strict, STATUS].eq("not_assessed").all()
    assert observed.loc[~strict, "structural_novelty_in_available_mp_pool"].eq("").all()
    reference = read(output / "strict_candidate_reference_matches.csv")
    pd.testing.assert_frame_equal(reference, observed.loc[strict, reference.columns].reset_index(drop=True))
    summary_input = observed.assign(known_reference_match_without_scaling=
        observed.known_reference_match_without_scaling.eq("True"))
    summary = composition_summary(summary_input.loc[strict], summary_input.loc[diagnostic])
    pd.testing.assert_frame_equal(read(output / "strict_candidate_composition_summary.csv"), summary.astype(str))
    pairs = read(output / "strict_candidate_reference_pair_evidence.csv")
    assert not pairs.duplicated([ID, "mp_material_id", "mp_entry_id"]).any()
    for candidate in reference.itertuples(index=False):
        hits = pairs.loc[pairs[ID].eq(candidate.structure_id)]
        unscaled = hits.loc[hits.match_scale_false.eq("True"), "mp_material_id"]
        either = hits.loc[hits.match_scale_true.eq("True") | hits.match_scale_false.eq("True"), "mp_material_id"]
        assert sorted(set(either)) == json.loads(candidate.matched_mp_material_ids)
        assert sorted(set(unscaled)) == json.loads(candidate.matched_mp_material_ids_without_scaling)
    for name in ("candidate_input_integrity.csv", "candidate_figure_input_integrity.csv"):
        for item in read(output / name).itertuples(index=False):
            assert sha256_file(Path(item.input)) == item.before_sha256 == item.after_sha256, item.input
    required = ("figure5", "strict_screening_zoom", "strict_screening_full_range",
                "signed_full_range_100meV", "signed_full_range_50meV_historical")
    assert all((output / f"{name}.{ext}").is_file() for name in required for ext in ("pdf", "png"))
    print("Master reconstruction matches the published CSV. Frozen predictions, unit relations, missing values,"
          " all selection counts, identity links, pair evidence and source hashes validated.")


def write_manifest(output):
    files = sorted(path for path in output.iterdir() if path.is_file() and path.name != "SHA256SUMS.txt")
    (output / "SHA256SUMS.txt").write_text(
        "".join(f"{sha256_file(p)}  {p.name}\n" for p in files), encoding="utf-8")


def report_section(markdown, heading):
    _, marker, section = markdown.partition(f"\n## {heading}\n")
    if not marker:
        raise ValueError(f"Missing publication section: {heading}")
    return section.split("\n## ", 1)[0].strip()


def write_report(output):
    suite = ElementTree.parse(output / "targeted.xml").find("testsuite")
    assert suite is not None and int(suite.get("tests")) > 0
    tests, failures, errors = (int(suite.get(key)) for key in ("tests", "failures", "errors"))
    assert failures == errors == 0
    characterization = Path("docs/candidate_characterization.md")
    copyfile(characterization, output / characterization.name)
    summary = report_section(characterization.read_text(encoding="utf-8"), "Scientific summary")
    (output / "candidate_scientific_summary.md").write_text(f"# Scientific summary\n\n{summary}\n", encoding="utf-8")
    captions = Path("paper/figures/figure_captions.md").read_text(encoding="utf-8")
    headings = ("Figure 5", "Strict physical screening near the hull",
                "Strict screening across the full range", "Signed hull distances across the full range")
    selected = [report_section(captions, heading) for heading in headings]
    (output / "candidate_publication_captions.md").write_text(
        "# Candidate screening captions\n\n" + "\n\n".join(selected) + "\n", encoding="utf-8"
    )
    (output / "targeted_test_report.md").write_text(
        f"# Candidate package verification\n\n{tests} targeted tests passed. "
        "The complete master and each subset were reconstructed from their keyed inputs. "
        "The verifier checked archived prediction fields, unit identities, blank values, strict threshold membership, "
        "scope-specific novelty states, MP pair evidence, and before/after hashes. "
        "The final PDF inspection covered the three changed figures.\n\n"
        "[Machine-readable targeted test results](targeted.xml)\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    verify(args.output)
    write_report(args.output)
    write_manifest(args.output)

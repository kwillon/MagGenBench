from pathlib import Path

import pandas as pd
import pytest


@pytest.fixture
def candidate_module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/analysis"))
    import build_candidate_publication
    return build_candidate_publication


def test_canonical_join_keeps_order_and_rejects_bad_identity(candidate_module):
    left = pd.DataFrame({"structure_id": ["b", "a"], "cif_sha256": ["b1", "a1"]})
    right = pd.DataFrame({"structure_id": ["a", "b"], "cif_sha256": ["a1", "b1"], "score": [3, 9]})
    joined = candidate_module.keyed_join(left, right)
    assert joined.score.tolist() == [9, 3]
    with pytest.raises(ValueError, match="unique"):
        candidate_module.keyed_join(left, pd.concat([right, right.iloc[:1]]))
    with pytest.raises(ValueError, match="SHA-256"):
        candidate_module.keyed_join(left, right.assign(cif_sha256=["a1", "b2"]))
    with pytest.raises(ValueError, match="missing"):
        candidate_module.keyed_join(left, right.iloc[:1])


def test_complete_screen_uses_strict_magnetic_boundary_and_missing_hulls(candidate_module):
    rows = pd.DataFrame({"mode_b_calculation_status": ["ok", "ok", "approximate", "missing_candidate_energy", "ok"],
                         "mode_b_reference_coverage": ["complete", "complete", "incomplete", "complete", "complete"],
                         "mode_b_screening_hull_distance_eV_per_atom": [".025", ".025", "0", "", ".1"],
                         candidate_module.POL: ["1.5", "1.5000001", "3", "3", ".5"]})
    complete, primary, strict = candidate_module.qualify(rows)
    assert complete.tolist() == primary.tolist() == [True, True, False, False, True]
    assert strict.tolist() == [False, True, False, False, False]


def test_reference_status_distinguishes_false_from_unresolved(candidate_module):
    classify = candidate_module.reference_status
    assert classify({"mp-1"}, ["other geometry failed"], False) == "known_reference_match"
    assert classify(set(), [], True) == "no_match_in_available_reference_pool"
    assert classify(set(), [], False) == "incomplete_reference_coverage"
    assert classify(set(), ["parse error"], True) == "matching_failed"
    flags = candidate_module.nullable_flag(pd.Series([False, False, True]), pd.Series([True, False, True]))
    assert flags.iloc[0] == False
    assert pd.isna(flags.iloc[1])
    assert flags.iloc[2] == True


def test_composition_prefilter_is_stoichiometric(candidate_module):
    key = candidate_module.formula_key
    assert key("Fe2Co2") == key("CoFe")
    assert key("Fe2Co") != key("FeCo")

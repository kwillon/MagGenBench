import json

import pytest

from mvpipeline.thermodynamics.stage4_statistics import joint_counts, paired_confidence, pareto_front
from mvpipeline.thermodynamics.stage4_validation import unique_index, validate_decomposition
from mvpipeline.thermodynamics import full_run
from mvpipeline.thermodynamics.full_snapshot import PROVENANCE, STAGE_DIR


def candidate(uid, system, a, b, *, a_status="ok", b_status="ok", polarization=".8"):
    return {
        "structure_id": uid,
        "chemical_system": system,
        "mode_a_calculation_status": a_status,
        "mode_b_calculation_status": b_status,
        "mode_a_signed_hull_distance_eV_per_atom": a,
        "mode_b_signed_hull_distance_eV_per_atom": b,
        "mode_a_screening_hull_distance_eV_per_atom": max(0, a) if a != "" else "",
        "mode_b_screening_hull_distance_eV_per_atom": max(0, b) if b != "" else "",
        "predicted_magnetic_polarization_T": polarization,
    }


def test_joint_bounds_keep_approximate_and_missing_as_unresolved():
    rows = [
        candidate("negative", "Fe", -0.01, -0.01),
        candidate("approximate", "Fe", .02, 0, b_status="approximate"),
        candidate("approximate_over_limit", "Fe", .02, .02, b_status="approximate"),
        candidate("missing_low_polarization", "Fe-Yb", "", "", a_status="missing_elemental_reference",
                  b_status="missing_elemental_reference", polarization=".1"),
        candidate("missing_high_polarization", "Fe-Yb", "", "", a_status="missing_elemental_reference",
                  b_status="missing_elemental_reference"),
        candidate("roundoff", "Fe", 4e-13, 4e-13),
    ]
    assert joint_counts(rows, "b", "signed", "include", 0, .5) == (2, 2, 2, 0)
    assert joint_counts(rows, "b", "signed", "exclude", 0, .5) == (1, 2, 2, 1)


def test_bootstrap_uses_only_matched_complete_candidates_and_system_clusters():
    rows = [
        candidate("one", "Fe", .01, .02),
        candidate("two", "Fe", .03, .05),
        candidate("three", "Fe-O", .05, .06),
        candidate("four", "Li-Fe-O", 5, .01, b_status="approximate"),
    ]
    result = paired_confidence(rows, resamples=20)
    assert result["matched_count"] == 3
    assert result["systems"] == 2
    assert result["mae_eV_per_atom"] == pytest.approx(.04 / 3)
    assert result["median_absolute_eV_per_atom"] == pytest.approx(.01)
    assert result["spearman_signed"] == pytest.approx(1)
    assert result["agreement_50_meV"] == pytest.approx(2 / 3)
    assert result["top_25_overlap"] == result["top_25_actual_k"] == 3
    assert result == paired_confidence(rows, resamples=20)


def test_pareto_preserves_ties_and_removes_dominated_points():
    points = [(0, 2, "a"), (0, 2, "b"), (0, 1, "c"), (.05, 2, "d"), (.1, 3, "e")]
    assert pareto_front(points) == [(0, 2, "a"), (0, 2, "b"), (.1, 3, "e")]


def test_independent_validation_checks_total_energy_and_atomic_fractions():
    phases = {("li", "li"): ({"Li": 2}, {"a": -2}), ("o", "o"): ({"O": 2}, {"a": -6})}
    row = dict(candidate("one", "Li-O", .5, .5), cell_composition="Li O", chgnet_energy_eV_per_atom=-1.5,
               chgnet_energy_total_eV=-3, mode_a_reference_hull_energy_eV_per_atom=-2,
               mode_a_formation_energy_eV_per_atom=.5, mode_a_reference_hull_formation_energy_eV_per_atom=0,
               mode_a_reference_phase_ids=json.dumps([{"material_id": i, "entry_id": i} for i in ("li", "o")]),
               mode_a_decomposition_products='["Li","O2"]', mode_a_decomposition_coefficients="[0.5,0.5]",
               mode_a_composition_residual=0)
    elemental = {"a": {"Li": -1, "O": -3}}
    assert validate_decomposition(row, "a", phases, elemental) == pytest.approx(0)
    with pytest.raises(ValueError, match="units"):
        validate_decomposition(dict(row, chgnet_energy_total_eV=-1.5), "a", phases, elemental)
    with pytest.raises(ValueError, match="residual"):
        validate_decomposition(dict(row, mode_a_decomposition_coefficients="[0.6,0.4]"), "a", phases, elemental)
    with pytest.raises(ValueError, match="Duplicate"):
        unique_index([row, row])


def test_cache_only_verification_refuses_pending_hulls(monkeypatch, tmp_path):
    source = tmp_path / STAGE_DIR
    source.mkdir(parents=True)
    (source / PROVENANCE).write_text('{"snapshot_payload_sha256":"fixture"}', encoding="utf-8")
    monkeypatch.setenv(full_run.CACHE_ONLY_ENV, "1")
    monkeypatch.setattr(full_run, "sha256_file", lambda path: "fixture")
    monkeypatch.setattr(full_run, "candidate_rows", lambda root: iter([{"structure_id": "pending"}]))
    monkeypatch.setattr(full_run, "ReferenceCache", lambda *args, **kw: pytest.fail("cache-only attempted calculation"))
    with pytest.raises(RuntimeError, match="1 pending Mode a hulls"):
        full_run.full_hull(tmp_path, "a", tmp_path / "stage4-test")

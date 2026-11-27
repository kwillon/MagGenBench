import hashlib
import json
from collections import Counter
from types import SimpleNamespace

import pytest
from pymatgen.core import Lattice, Structure
from pymatgen.entries.computed_entries import ComputedStructureEntry

from mvpipeline.thermodynamics.chgnet_reference import infer_references
from mvpipeline.thermodynamics.download import snapshot_checksum
from mvpipeline.thermodynamics.hull import FixedHull
from mvpipeline.thermodynamics.pilot import comparison, reference_hulls
from mvpipeline.thermodynamics.pilot_inputs import family, inventory, select
from mvpipeline.thermodynamics.references import MPClient, ReferenceCache, THERMO_TYPE, normalize_doc, populate, subsystems


def phase(entry_id, composition, total):
    return {
        "entry_id": entry_id, "material_id": entry_id,
        "composition": composition, "hull_energy_total_eV": total,
        "chemical_system": "-".join(sorted(composition)),
    }


def lithium_oxygen_phases():
    return [phase("li", {"Li": 1}, -1), phase("o", {"O": 2}, -6), phase("li2o", {"Li": 2, "O": 1}, -8)]


def test_binary_hull_formation_and_signed_distances():
    hull = FixedHull(lithium_oxygen_phases(), subsystems("Li-O"))
    for total, expected in ((-8, 0), (-7.7, 0.1), (-8.3, -0.1)):
        result = hull.evaluate("Li2O", total / 3, supplied_total=total)
        assert result["calculation_status"] == "ok"
        assert result["reference_hull_energy_eV_per_atom"] == pytest.approx(-8 / 3)
        assert result["reference_hull_formation_energy_eV_per_atom"] == pytest.approx(-1)
        assert result["formation_energy_eV_per_atom"] == pytest.approx((total + 5) / 3)
        assert result["signed_hull_distance_eV_per_atom"] == pytest.approx(expected)
        assert result["screening_hull_distance_eV_per_atom"] == pytest.approx(max(expected, 0))
        assert json.loads(result["reference_phase_ids"]) == [{"entry_id": "li2o", "material_id": "li2o"}]


def test_ternary_decomposition_conserves_composition_and_supercell_scaling():
    entries = lithium_oxygen_phases() + [phase("f", {"F": 2}, -4)]
    hull = FixedHull(entries, subsystems("F-Li-O"))
    first = hull.evaluate("Li2OF", -2.4, supplied_total=-9.6)
    second = hull.evaluate("Li4O2F2", -2.4, supplied_total=-19.2)
    assert first["calculation_status"] == "ok"
    assert first["signed_hull_distance_eV_per_atom"] == pytest.approx(0.1)
    assert first["composition_residual"] < 1e-10
    assert json.loads(first["decomposition_coefficients"]) == pytest.approx([0.25, 0.75])
    assert second == first
    assert hull.evaluate("Li4O2F2", -2.4, supplied_total=-2.4)["calculation_status"] == "energy_unit_mismatch"


def test_missing_candidate_elemental_and_subsystem_statuses():
    entries = lithium_oxygen_phases()
    assert FixedHull(entries, {"Li", "O"}).evaluate("Li2O", None)["calculation_status"] == "missing_candidate_energy"
    missing = FixedHull(entries[:1], {"Li"}).evaluate("Li2O", -2)
    assert missing["calculation_status"] == "missing_elemental_reference"
    assert missing["missing_elemental_references"] == '["O"]'
    hull = FixedHull(entries[:2], {"Li", "O"})
    assert hull.evaluate("Li2O", -2)["calculation_status"] == "incomplete_reference"
    assert hull.evaluate("Li2O", -2, allow_incomplete=True)["calculation_status"] == "approximate"
    no_compounds = FixedHull(entries[:2], {"Li", "O", "Li-O"})
    assert no_compounds.evaluate("Li2O", -2)["reference_coverage"] == "complete"


def test_duplicate_reference_phases_are_deduplicated_or_rejected():
    entries = lithium_oxygen_phases()
    hull = FixedHull(entries + [entries[-1]], subsystems("Li-O"))
    assert hull.evaluate("Li2O", -2)["reference_entries"] == 3
    with pytest.raises(ValueError, match="Conflicting duplicate"):
        FixedHull(entries + [dict(entries[-1], hull_energy_total_eV=-7)], {"Li", "O"})


@pytest.fixture
def thermo_doc():
    structure = Structure(Lattice.cubic(3), ["Li", "Li"], [[0, 0, 0], [.5, .5, .5]])
    entry = ComputedStructureEntry(structure, -2, correction=-0.5, entry_id="test-li")
    return {
        "material_id": "test-li", "thermo_type": THERMO_TYPE, "chemsys": "Li",
        "entries": {"GGA": entry.as_dict()}, "energy_per_atom": -1.25, "is_stable": True,
        "energy_above_hull": 0, "last_updated": "2026-01-01",
    }


def test_mp_correction_exactly_once(thermo_doc):
    normalized, = normalize_doc(thermo_doc)
    assert normalized["energy_total_eV"] == -2
    assert normalized["corrected_energy_total_eV"] == -2.5
    assert normalized["composition"] == {"Li": 2}
    assert normalized["mp_stable"]
    with pytest.raises(ValueError, match="Unexpected thermo type"):
        normalize_doc(dict(thermo_doc, thermo_type="R2SCAN"))


def test_reference_predictions_resume_offline(tmp_path, thermo_doc):
    phase_entry, = normalize_doc(thermo_doc)
    runner = SimpleNamespace(predict=lambda structure: -float(len(structure)))
    path = tmp_path / "energies.sqlite"
    results, timing = infer_references(path, {"checkpoint": "fixture"}, [phase_entry], runner=runner)
    assert timing["new_inferences"] == 1
    cached, timing = infer_references(path, {"checkpoint": "fixture"}, [phase_entry])
    assert cached == results
    assert timing["new_inferences"] == 0
    assert infer_references(path, {"checkpoint": "other"}, [phase_entry])[0] == {}
    assert next(iter(cached.values()))["energy_eV_per_atom"] == -2


def test_mode_comparison_outputs_native_booleans_and_independent_hulls(thermo_doc):
    phase_entry, = normalize_doc(thermo_doc)
    predictions = {phase_entry["structure_sha256"]: {"energy_eV_per_atom": -1.20}}
    a, b, stable_b = reference_hulls([phase_entry], {"Li"}, predictions)
    tag = {"structure_id": "test", "analysis_cohort": "fixture", "pilot_subset": "main", "chemical_system": "Li"}
    rows = [dict(tag, **hull.evaluate("Li2", -1.22)) for hull in (a, b, stable_b)]
    compared, = comparison(*([row] for row in rows))
    assert compared["b_minus_a_eV_per_atom"] == pytest.approx(-0.05)
    assert compared["agreement_25_meV_per_atom"] is False
    assert compared["agreement_50_meV_per_atom"] is True
    assert compared["decomposition_same_material_ids"] is True


def test_downloader_retries_batches_and_offline_cache_reuses(tmp_path, thermo_doc):
    def response(status, body=None, **headers):
        return SimpleNamespace(status_code=status, ok=status == 200, headers=headers, json=lambda: body)

    payload = {"meta": {"total_doc": 1, "api_version": "fixture-v1"}, "data": [thermo_doc]}
    responses = iter([response(429, **{"Retry-After": "3"}), response(200, payload),
                      response(200, {"db_version": "fixture"})])
    calls = []

    class Session:
        def get(self, url, **kwargs):
            calls.append((url, kwargs["params"]))
            return next(responses)

    delays = []
    client = MPClient(Session(), "test-only-token", pause=delays.append)
    cache_path = tmp_path / "cache.sqlite"
    cache = ReferenceCache(cache_path)
    assert populate(cache, client, "fixture", {"Li", "Li", "Li-O", "O"}) == 3
    assert delays == [3]
    assert calls[0][1]["chemsys"] == "Li,O,Li-O"
    assert calls[0][1]["thermo_types"] == THERMO_TYPE
    metadata, entries = cache.export("fixture", {"Li", "Li-O", "O"})
    assert metadata["O"][2] == 0
    assert len(entries) == 1
    digest = snapshot_checksum(metadata, entries)
    assert hashlib.sha256().hexdigest() != digest
    cache.close()
    cache = ReferenceCache(cache_path)
    assert populate(cache, None, "fixture", {"Li", "Li-O", "O"}) == 0
    assert snapshot_checksum(*cache.export("fixture", {"Li", "Li-O", "O"})) == digest
    assert cache.completed("other-version") == set()
    cache.close()


def test_deterministic_stratified_pilot_and_separate_diagnostics():
    candidates = [
        {"structure_id": f"{cohort}-{number}", "analysis_cohort": cohort, "chemical_system": system,
         "n_elements": len(system.split("-")), "magnetic_element_family": family(system),
         "chgnet_status": "error" if number == 4 else "ok"}
        for cohort in ("A", "B")
        for number, system in enumerate(("Fe", "Li-O", "Cl-Li-Nd", "Cl-Fe-Li-Nd", "O"))
    ]
    first = select(candidates, {"A-3"}, per_cohort=3)
    assert first == select(list(reversed(candidates)), {"A-3"}, per_cohort=3)
    assert len({row["structure_id"] for row in first}) == len(first)
    main = [row for row in first if row["pilot_subset"] == "main"]
    assert Counter(row["analysis_cohort"] for row in main) == {"A": 3, "B": 3}
    assert all(row["chgnet_status"] == "ok" and row["pilot_seed"] == 1984 for row in main)
    assert {row["structure_id"] for row in first if row["diagnostic_reason"] == "chgnet_failure"} == {"A-4", "B-4"}
    _, _, required = inventory(first)
    assert {"Nd", "Fe-Li", "Cl-Fe-Li-Nd"} <= required

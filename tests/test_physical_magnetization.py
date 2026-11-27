import csv
from types import SimpleNamespace

import pytest
from pymatgen.core import Lattice, Structure
from pymatgen.symmetry.analyzer import SpacegroupAnalyzer

from mvpipeline.enrichment.standardized import STANDARDIZED_MASTER_PATH
from mvpipeline.magnetism.physical import calculate_magnetization
from mvpipeline.magnetism.physical_batch import retained_rows, run_magnetization


def iron():
    return Structure(Lattice.cubic(3), ["Fe"], [[0, 0, 0]])


def test_zero_moment():
    result = calculate_magnetization(iron(), 0)
    assert result.predicted_cell_moment_muB == 0
    assert result.predicted_volumetric_magnetization_A_m == 0
    assert result.predicted_volumetric_magnetization_kA_m == 0
    assert result.predicted_magnetic_polarization_T == 0
    assert result.predicted_mass_magnetization_A_m2_kg == 0


def test_analytical_bcc_iron_and_si_units():
    structure = Structure(Lattice.cubic(3), ["Fe", "Fe"], [[0, 0, 0], [.5, .5, .5]])
    result = calculate_magnetization(structure, 2)
    assert result.formula_unit == "Fe"
    assert result.formula_units_per_cell == 2
    assert result.unit_cell_volume_A3 == pytest.approx(27)
    assert result.predicted_cell_moment_muB == 4
    assert result.unit_cell_mass_kg == pytest.approx(1.85465608608e-25, rel=1e-8, abs=0)
    assert result.predicted_volumetric_magnetization_A_m == pytest.approx(1_373_927.41714)
    assert result.predicted_volumetric_magnetization_kA_m == pytest.approx(1373.92741714)
    assert result.predicted_magnetic_polarization_T == pytest.approx(1.72652811187)
    assert result.predicted_mass_magnetization_A_m2_kg == pytest.approx(200.015736294)


@pytest.mark.parametrize("cell_type", ["supercell", "primitive"])
def test_cell_choice_invariance(cell_type):
    conventional = Structure.from_spacegroup(
        "Fm-3m", Lattice.cubic(5.6), ["Ni", "Mn", "Ga"],
        [[.25, .25, .25], [.5, .5, .5], [0, 0, 0]],
    )
    if cell_type == "supercell":
        other = conventional * (2, 3, 1)
        factor = 6
    else:
        other = SpacegroupAnalyzer(conventional).get_primitive_standard_structure()
        factor = 0.25
    first = calculate_magnetization(conventional, 4)
    second = calculate_magnetization(other, 4)
    assert first.formula_units_per_cell == 4
    assert second.formula_units_per_cell == pytest.approx(4 * factor)
    assert second.predicted_cell_moment_muB == pytest.approx(first.predicted_cell_moment_muB * factor)
    for field in (
        "predicted_volumetric_magnetization_A_m", "predicted_volumetric_magnetization_kA_m",
        "predicted_magnetic_polarization_T", "predicted_mass_magnetization_A_m2_kg",
    ):
        assert getattr(second, field) == pytest.approx(getattr(first, field))


def test_formula_unit_normalization_for_fractional_occupancy():
    structure = Structure(Lattice.cubic(3), [{"Fe": 0.5, "Co": 0.5}], [[0, 0, 0]])
    result = calculate_magnetization(structure, -4)
    assert result.formula_unit == "FeCo"
    assert result.formula_units_per_cell == pytest.approx(0.5)
    assert result.predicted_cell_moment_muB == -2
    assert result.predicted_volumetric_magnetization_A_m < 0


@pytest.mark.parametrize("structure", [
    SimpleNamespace(), *(SimpleNamespace(volume=value) for value in (None, 0, -1, float("nan"), float("inf")))
])
def test_invalid_or_missing_volume(structure):
    with pytest.raises(ValueError, match="Cell volume"):
        calculate_magnetization(structure, 2)


@pytest.mark.parametrize("moment", [None, "", "bad", float("nan"), float("inf"), True])
def test_invalid_or_missing_moment(moment):
    with pytest.raises(ValueError, match="Moment per formula unit"):
        calculate_magnetization(iron(), moment)


def test_batch_joins_cif_to_prediction_and_keeps_errors(tmp_path):
    source = tmp_path / STANDARDIZED_MASTER_PATH
    source.parent.mkdir(parents=True)
    cif = tmp_path / "samples" / "iron.cif"
    cif.parent.mkdir()
    iron().to(filename=cif)
    row = {
        "structure_id": "ok", "sample_uid": "ok", "status": "validated",
        "analysis_cohort": "model_base", "analysis_family": "Model", "analysis_state": "base",
        "cif_path": "/archived/server/samples/iron.cif", "magnetism_status": "ok",
        "magnetism_model_name": "dxmag-lightgbm-composition",
        "magnetism_predicted_moment_value": "2", "magnetism_moment_unit": "muB",
        "magnetism_moment_normalization": "per_formula_unit",
    }
    cases = {
        "ok": {},
        "missing_cif": {"cif_path": "samples/absent.cif"},
        "bad_moment": {"magnetism_predicted_moment_value": ""},
        "bad_units": {"magnetism_moment_normalization": "per_atom"},
        "failed_dxmag": {"magnetism_status": "error"},
        "qc_rejected": {"status": "rejected"},
    }
    with source.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        for uid, updates in cases.items():
            writer.writerow({**row, "structure_id": uid, "sample_uid": uid, **updates})
    original = source.read_bytes()
    output = tmp_path / "derived.csv"
    assert run_magnetization(tmp_path, output) == {
        "ok": 1, "cif_error": 1, "calculation_error": 1,
        "unsupported_normalization": 1, "prediction_unavailable": 1,
    }
    assert source.read_bytes() == original
    with output.open(newline="", encoding="utf-8") as handle:
        results = {result["structure_id"]: result for result in csv.DictReader(handle)}
    assert set(results) == set(cases) - {"qc_rejected"}
    assert float(results["ok"]["predicted_cell_moment_muB"]) == 2
    assert results["ok"]["cif_path"] == "samples/iron.cif"
    assert len(results["ok"]["cif_sha256"]) == 64
    for uid in set(results) - {"ok"}:
        assert results[uid]["error_message"]
        assert not results[uid]["predicted_cell_moment_muB"]
    with source.open("a", newline="", encoding="utf-8") as handle:
        csv.DictWriter(handle, fieldnames=list(row)).writerow(row)
    with pytest.raises(ValueError, match="duplicate structure ID"):
        retained_rows(source)

import json
import random

import pytest

from mvpipeline.thermodynamics.hull import FixedHull
from mvpipeline.thermodynamics.linear_hull import LinearHull
from mvpipeline.thermodynamics.references import subsystems


def reference(name, composition, energy):
    return {"material_id": name, "entry_id": name, "composition": composition,
            "chemical_system": "-".join(sorted(composition)),
            "hull_energy_total_eV": energy * sum(composition.values())}


@pytest.mark.parametrize("elements", [("Li", "O"), ("F", "Li", "O"), ("Cl", "F", "Li", "O")])
def test_linear_and_qhull_match_with_degenerate_phases(elements):
    entries = [reference(el, {el: 1}, -index) for index, el in enumerate(elements)]
    entries += [reference(name, {"Li": 2, "O": 1}, -5) for name in ("tie1", "tie2")]
    entries += [reference("higher", {"Li": 2, "O": 1}, -4)]
    system = "-".join(elements)
    comp = {el: 1 for el in elements}
    linear = LinearHull(entries, subsystems(system)).evaluate(comp, -10)
    qhull = FixedHull(entries, subsystems(system)).evaluate(comp, -10)
    assert linear["solver_status"] == "optimal"
    assert linear["signed_hull_distance_eV_per_atom"] < 0
    assert linear["screening_hull_distance_eV_per_atom"] == 0
    assert linear["composition_residual"] < 1e-8
    for field in ("formation_energy_eV_per_atom", "reference_hull_energy_eV_per_atom",
                  "signed_hull_distance_eV_per_atom"):
        assert linear[field] == pytest.approx(qhull[field], abs=1e-9)


def test_high_dimensional_linear_hull_conservation_monotonicity_and_scaling():
    elements = ("Al", "Ca", "Cl", "F", "Fe", "H", "Li", "Na", "O", "Si")
    comp = {el: 1 for el in elements}
    system = "-".join(elements)
    phases = [reference(el, {el: 1}, -1) for el in elements]
    phases += [reference("stable_pair", {"Li": 1, "O": 2}, -2)]
    phases += [reference("ineligible", {"Xe": 1, "O": 1}, -200)]
    narrow = LinearHull(phases, subsystems(system)).evaluate(comp, -2)
    phases.append(reference("stable_full", comp, -3))
    one = LinearHull(phases, subsystems(system)).evaluate(comp, -2)
    random.Random(1984).shuffle(phases)
    two = LinearHull(phases, subsystems(system)).evaluate({el: 4 for el in elements}, -2, supplied_total=-80)
    assert narrow["reference_hull_energy_eV_per_atom"] == pytest.approx(-1.15)
    assert one["reference_hull_energy_eV_per_atom"] == pytest.approx(-3)
    assert two["signed_hull_distance_eV_per_atom"] == pytest.approx(1)
    assert json.loads(two["decomposition_coefficients"]) == [1]
    assert one["reference_hull_energy_eV_per_atom"] <= narrow["reference_hull_energy_eV_per_atom"]


def test_linear_hull_retains_missing_statuses():
    phases = [reference("Li", {"Li": 1}, -1), reference("O", {"O": 2}, -2)]
    partial = LinearHull(phases, {"Li", "O"})
    assert partial.evaluate("Li2O", None)["calculation_status"] == "missing_candidate_energy"
    assert partial.evaluate("Li2O", -2)["calculation_status"] == "incomplete_reference"
    assert partial.evaluate("Li2O", -2, allow_incomplete=True)["solver_status"] == "optimal"
    assert LinearHull(phases[:1], {"Li"}).evaluate("Li2O", -2)["calculation_status"] == "missing_elemental_reference"

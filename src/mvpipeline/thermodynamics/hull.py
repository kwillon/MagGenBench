"""Formation energies and signed distances against candidate-independent hulls."""

from __future__ import annotations

import json
from collections import defaultdict
from math import isclose, isfinite

from .references import subsystems


RESULT_FIELDS = (
    "calculation_status", "error_message", "reference_coverage", "requested_subsystems",
    "retrieved_subsystems", "reference_entries", "missing_elemental_references",
    "formation_energy_eV_per_atom", "reference_hull_energy_eV_per_atom",
    "reference_hull_formation_energy_eV_per_atom", "signed_hull_distance_eV_per_atom",
    "screening_hull_distance_eV_per_atom", "decomposition_products",
    "decomposition_coefficients", "reference_phase_ids", "composition_residual",
)


class FixedHull:
    def __init__(self, entries, completed_systems, *, excluded_systems=()):
        self.entries = defaultdict(list)
        self.completed_systems = set(completed_systems)
        self.excluded_systems = set(excluded_systems)
        self.diagrams = {}
        seen = {}
        for phase in entries:
            key = (phase["material_id"], phase["entry_id"])
            if key in seen:
                if seen[key] != phase:
                    raise ValueError(f"Conflicting duplicate phase {key}")
                continue
            seen[key] = phase
            self.entries[phase["chemical_system"]].append(phase)

    def phase_entries(self, system):
        from pymatgen.analysis.phase_diagram import PDEntry
        from pymatgen.core import Composition

        phases = [phase for key in sorted(subsystems(system)) for phase in self.entries[key]]
        return [
            PDEntry(Composition(phase["composition"]), phase["hull_energy_total_eV"],
                    attribute={"material_id": phase["material_id"], "entry_id": phase["entry_id"]})
            for phase in phases
        ]

    def diagram(self, system):
        from pymatgen.analysis.phase_diagram import PhaseDiagram

        if system not in self.diagrams:
            self.diagrams[system] = PhaseDiagram(self.phase_entries(system))
        return self.diagrams[system]

    def evaluate(self, composition, energy_per_atom, *, supplied_total=None, allow_incomplete=False):
        from pymatgen.analysis.phase_diagram import PDEntry
        from pymatgen.core import Composition

        comp = Composition(composition).element_composition
        system = comp.chemical_system
        needed = subsystems(system)
        covered = needed & self.completed_systems
        missing_elements = sorted(element.symbol for element in comp.elements if not self.entries[element.symbol])
        approximate = covered != needed or bool(needed & self.excluded_systems)
        result = {
            "requested_subsystems": len(needed), "retrieved_subsystems": len(covered),
            "reference_entries": sum(len(self.entries[key]) for key in needed),
            "missing_elemental_references": json.dumps(missing_elements),
            "reference_coverage": "missing_elemental" if missing_elements else (
                "incomplete" if approximate else "complete"
            ),
        }
        if energy_per_atom is None:
            return dict(result, calculation_status="missing_candidate_energy")
        if missing_elements:
            return dict(result, calculation_status="missing_elemental_reference")
        if approximate and not allow_incomplete:
            return dict(result, calculation_status="incomplete_reference")
        total = float(energy_per_atom) * comp.num_atoms
        if not isfinite(total) or (
            supplied_total is not None and not isclose(total, supplied_total, rel_tol=1e-8, abs_tol=1e-8)
        ):
            return dict(result, calculation_status="energy_unit_mismatch")
        try:
            diagram = self.diagram(system)
            candidate = PDEntry(comp, total)
            decomposition, signed = diagram.get_decomp_and_e_above_hull(
                candidate, allow_negative=True, check_stable=False, on_error="raise"
            )
            signed = float(signed)
            ordered = sorted(decomposition.items(), key=lambda item: (
                item[0].attribute["material_id"], item[0].attribute["entry_id"]
            ))
            residual = max(abs(comp.get_atomic_fraction(element) - sum(
                weight * phase.composition.get_atomic_fraction(element) for phase, weight in ordered
            )) for element in comp.elements)
            weight_residual = abs(1 - sum(decomposition.values()))
            if max(residual, weight_residual) > 1e-7:
                raise ValueError("Decomposition failed atomic-fraction conservation")
            hull_energy = float(diagram.get_hull_energy_per_atom(comp))
            formation = float(diagram.get_form_energy_per_atom(candidate))
            if not isclose(hull_energy + signed, energy_per_atom, rel_tol=0, abs_tol=1e-7):
                raise ValueError("Hull energy and signed distance fail energy closure")
        except (ValueError, RuntimeError, ArithmeticError) as exc:
            return dict(result, calculation_status="phase_diagram_error", error_message=str(exc))
        return dict(
            result, calculation_status="approximate" if approximate else "ok",
            formation_energy_eV_per_atom=formation, reference_hull_energy_eV_per_atom=hull_energy,
            reference_hull_formation_energy_eV_per_atom=formation - signed,
            signed_hull_distance_eV_per_atom=signed,
            screening_hull_distance_eV_per_atom=max(0.0, signed),
            decomposition_products=json.dumps([phase.composition.reduced_formula for phase, _ in ordered]),
            decomposition_coefficients=json.dumps([float(weight) for _, weight in ordered]),
            reference_phase_ids=json.dumps([phase.attribute for phase, _ in ordered], sort_keys=True),
            composition_residual=float(max(residual, weight_residual)),
        )

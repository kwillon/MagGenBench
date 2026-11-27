"""Exact composition-constrained reference hulls without facet enumeration."""

from __future__ import annotations

from collections import OrderedDict

from .hull import FixedHull


class LinearDiagram:
    def __init__(self, entries, elements):
        import numpy as np
        from pymatgen.core import Element

        self.entries = entries
        self.elements = tuple(Element(symbol) for symbol in elements)
        self.fractions = np.asarray([
            [entry.composition.get_atomic_fraction(element) for entry in entries]
            for element in self.elements
        ])
        self.energies = np.asarray([entry.energy_per_atom for entry in entries])
        self.elemental = np.asarray([
            min(self.energies[self.fractions[index] == 1])
            for index, _ in enumerate(self.elements)
        ])
        self.objective = self.energies - self.elemental @ self.fractions
        self.constraints = np.vstack([self.fractions[:-1], np.ones(len(entries))])
        self.cached_composition = None
        self.cached_result = None

    def solve(self, composition):
        import numpy as np
        from scipy.optimize import linprog

        fractions = tuple(composition.get_atomic_fraction(element) for element in self.elements)
        if abs(sum(fractions) - 1) > 1e-9:
            raise ValueError("Composition lies outside the reference element set")
        if fractions == self.cached_composition:
            return self.cached_result
        result = linprog(
            self.objective, A_eq=self.constraints, b_eq=(*fractions[:-1], 1.0),
            bounds=(0, None), method="highs",
            options={"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9},
        )
        if not result.success:
            raise RuntimeError(f"HiGHS status {result.status}: {result.message}")
        residual = max(float(np.max(np.abs(self.fractions @ result.x - fractions))), abs(float(sum(result.x)) - 1))
        if residual > 1e-8:
            raise ValueError(f"HiGHS returned a composition residual of {residual:g}")
        phases = {entry: float(weight) for entry, weight in zip(self.entries, result.x) if weight > 0}
        energy = float(self.energies @ result.x)
        self.cached_composition = fractions
        self.cached_result = phases, energy
        return self.cached_result

    def get_decomp_and_e_above_hull(self, entry, **kwargs):
        phases, energy = self.solve(entry.composition)
        return phases, entry.energy_per_atom - energy

    def get_hull_energy_per_atom(self, composition):
        return self.solve(composition)[1]

    def get_form_energy_per_atom(self, entry):
        fractions = [entry.composition.get_atomic_fraction(element) for element in self.elements]
        return float(entry.energy_per_atom - self.elemental @ fractions)


class LinearHull(FixedHull):
    """Reuse FixedHull's reference eligibility, coverage, and output contract."""

    def __init__(self, entries, completed_systems, *, excluded_systems=(), diagram_cache_size=32):
        super().__init__(entries, completed_systems, excluded_systems=excluded_systems)
        if diagram_cache_size < 1:
            raise ValueError("Diagram cache size must be positive")
        self.diagrams = OrderedDict()
        self.diagram_cache_size = diagram_cache_size

    def diagram(self, system):
        if system not in self.diagrams:
            self.diagrams[system] = LinearDiagram(self.phase_entries(system), system.split("-"))
            if len(self.diagrams) > self.diagram_cache_size:
                self.diagrams.popitem(last=False)
        else:
            self.diagrams.move_to_end(system)
        return self.diagrams[system]

    def evaluate(self, composition, energy_per_atom, **kwargs):
        result = super().evaluate(composition, energy_per_atom, **kwargs)
        result["solver_status"] = "optimal" if result["calculation_status"] in {"ok", "approximate"} else (
            "failed" if result["calculation_status"] == "phase_diagram_error" else "not_run"
        )
        return result

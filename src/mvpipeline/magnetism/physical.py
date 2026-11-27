"""Convert a formula-normalized prediction using the geometry of a crystal cell."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pymatgen.core import Structure

# CODATA 2022. J/T is equivalent to A m².
BOHR_MAGNETON_A_M2 = 9.2740100657e-24
ATOMIC_MASS_UNIT_KG = 1.66053906892e-27
VACUUM_PERMEABILITY_H_PER_M = 1.25663706127e-6
ANGSTROM_CUBED_TO_M_CUBED = 1e-30


@dataclass(frozen=True)
class Magnetization:
    formula_unit: str
    formula_units_per_cell: float
    unit_cell_volume_A3: float
    unit_cell_mass_kg: float
    predicted_cell_moment_muB: float
    predicted_volumetric_magnetization_A_m: float
    predicted_volumetric_magnetization_kA_m: float
    predicted_magnetic_polarization_T: float
    predicted_mass_magnetization_A_m2_kg: float


def _finite_number(value: float | str | None, name: str) -> float:
    try:
        if isinstance(value, bool):
            raise ValueError
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number


def calculate_magnetization(
    structure: Structure, moment_muB_per_formula_unit: float | str | None
) -> Magnetization:
    """Use the pymatgen integer formula as the basis for a DXMag moment."""
    volume = _finite_number(getattr(structure, "volume", None), "Cell volume")
    if volume <= 0:
        raise ValueError("Cell volume must be positive")
    moment = _finite_number(moment_muB_per_formula_unit, "Moment per formula unit")
    composition = structure.composition.element_composition
    formula, units_per_cell = composition.get_integer_formula_and_factor()
    mass_kg = float(composition.weight) * ATOMIC_MASS_UNIT_KG
    if not all(isfinite(value) and value > 0 for value in (mass_kg, units_per_cell)):
        raise ValueError("Cell mass and formula-unit factor must be finite and positive")
    cell_moment = moment * units_per_cell
    volumetric = cell_moment * (BOHR_MAGNETON_A_M2 / ANGSTROM_CUBED_TO_M_CUBED) / volume
    mass_magnetization = cell_moment * BOHR_MAGNETON_A_M2 / mass_kg
    if not all(isfinite(value) for value in (cell_moment, volumetric, mass_magnetization)):
        raise ValueError("Magnetization calculation produced a nonfinite result")
    return Magnetization(
        formula_unit=formula,
        formula_units_per_cell=units_per_cell,
        unit_cell_volume_A3=volume,
        unit_cell_mass_kg=mass_kg,
        predicted_cell_moment_muB=cell_moment,
        predicted_volumetric_magnetization_A_m=volumetric,
        predicted_volumetric_magnetization_kA_m=volumetric / 1000,
        predicted_magnetic_polarization_T=VACUUM_PERMEABILITY_H_PER_M * volumetric,
        predicted_mass_magnetization_A_m2_kg=mass_magnetization,
    )

"""Audit local reference evidence without running magnetic or energy models."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from pymatgen.core import Composition, Structure
from pymatgen.symmetry.analyzer import SpacegroupAnalyzer

from mvpipeline.enrichment.standardized import read_csv, sha256_file
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical import (
    ANGSTROM_CUBED_TO_M_CUBED,
    BOHR_MAGNETON_A_M2,
    VACUUM_PERMEABILITY_H_PER_M,
    calculate_magnetization,
)
from mvpipeline.thermodynamics.download import write_json


PHYSICAL = Path("reproduced/physical_evaluation")
STAGE4 = PHYSICAL / "stage4/physical_properties_full.csv"
MP_CACHE = PHYSICAL / "stage3/full_reference_cache.sqlite"
NOVAMAG = Path("adaptation_data/prepared/train.csv")
NOVAMAG_FE_NI = "novamag_978_Fe1Ni1_#123_0"
SPIN_MAP = Path("filter/paper/data/dft_afm_source_map.csv")
OTHER_DFT_TABLES = (
    Path("filter/paper/data/dft_fm_source_map.csv"),
    Path("tables/figure_sources/DFT_figure4D_updated.csv"),
    Path("tables/figure_sources/figure4/Figure4D_summary.csv"),
)
MP_CONTROLS = (
    ("mp-aaaaaaan", "Fe", "bcc", 229, "aligned_site_projections"),
    ("mp-aaaaaacc", "Co", "hcp", 194, "aligned_site_projections"),
    ("mp-aaaaaaax", "Ni", "fcc", 225, "aligned_site_projections"),
    ("mp-aaaaaafe", "Al", "fcc", 225, "zero_site_projections"),
)


def conversion_control(structure, source_cell_moment, source_density):
    _, units_per_cell = structure.composition.get_integer_formula_and_factor()
    moment_per_formula = source_cell_moment / units_per_cell
    result = calculate_magnetization(structure, moment_per_formula)
    direct_magnetization = source_density * BOHR_MAGNETON_A_M2 / ANGSTROM_CUBED_TO_M_CUBED
    direct_polarization = VACUUM_PERMEABILITY_H_PER_M * direct_magnetization
    residual = result.predicted_magnetic_polarization_T - direct_polarization
    if not math.isclose(result.predicted_magnetic_polarization_T, direct_polarization, rel_tol=0, abs_tol=1e-12):
        raise ValueError("The source-cell unit conversion check failed")
    return {
        "formula_unit": result.formula_unit,
        "formula_units_per_cell": result.formula_units_per_cell,
        "unit_cell_volume_A3": structure.volume,
        "input_cell_moment_muB": source_cell_moment,
        "input_moment_muB_per_formula_unit": moment_per_formula,
        "input_density_muB_A3": source_density,
        "converted_magnetization_kA_m": result.predicted_volumetric_magnetization_kA_m,
        "converted_polarization_T": result.predicted_magnetic_polarization_T,
        "direct_polarization_T": direct_polarization,
        "conversion_residual_T": residual,
        "dxmag_prediction_evaluated": False,
        "dxmag_training_overlap": "unknown",
    }


def magnetic_controls(root):
    controls = []
    uri = (root / MP_CACHE).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for material_id, element, phase, expected_group, state in MP_CONTROLS:
            snapshots = db.execute(
                "SELECT version, payload FROM entries WHERE system = ? AND material_id = ?",
                (element, material_id),
            ).fetchall()
            if len(snapshots) != 1:
                raise ValueError(f"Expected one frozen reference for {material_id}")
            version, payload = snapshots[0]
            record = json.loads(payload)
            structure = Structure.from_dict(record["structure"])
            group = SpacegroupAnalyzer(structure, symprec=0.01).get_space_group_number()
            if group != expected_group or not record["mp_stable"]:
                raise ValueError(f"Unexpected phase or stability for {material_id}")
            moments = structure.site_properties["magmom"]
            expected_state = all(m == 0 for m in moments) if state == "zero_site_projections" else all(
                m > 0 for m in moments
            )
            if not expected_state:
                raise ValueError(f"Unexpected projected spin pattern for {material_id}")
            cell_sum = math.fsum(moments)
            controls.append({
                "source_path": MP_CACHE.as_posix(),
                "source_version": version,
                "reference_id": material_id,
                "source_entry_id": record["entry_id"],
                "source_task_id": record["source_task_id"],
                "source_structure_sha256": record["structure_sha256"],
                "phase": f"{phase} {element}",
                "space_group_number": group,
                "magnetic_state_evidence": state,
                "moment_basis": "signed_sum_of_site_projections",
                "reference_role": "unit_conversion_control_only",
                **conversion_control(structure, cell_sum, cell_sum / structure.volume),
            })

    row, = (r for r in read_csv(root / NOVAMAG)[1] if r["material_id"] == NOVAMAG_FE_NI)
    structure = Structure.from_str(row["cif"], fmt="cif")
    analyzer = SpacegroupAnalyzer(structure, symprec=0.01)
    group = analyzer.get_space_group_number()
    if group != 123 or structure.composition != Composition("FeNi") or set(
        analyzer.get_symmetry_dataset().wyckoffs
    ) != {"a", "d"}:
        raise ValueError("The NOVAMAG FeNi control does not match the ordered L10 phase")
    density = float(row["candidate_mag_density"])
    controls.append({
        "source_path": NOVAMAG.as_posix(),
        "source_version": "NOVAMAG 2019, prepared train split",
        "reference_id": row["material_id"],
        "source_entry_id": row["Row_ID"],
        "source_task_id": "",
        "source_structure_sha256": hashlib.sha256(row["cif"].encode("utf-8")).hexdigest(),
        "phase": "ordered L10 FeNi",
        "space_group_number": group,
        "magnetic_state_evidence": "cell_spin_density_available_row_state_unreported",
        "moment_basis": "source_cell_spin_density_times_CIF_volume",
        "reference_role": "unit_conversion_control_only",
        **conversion_control(structure, density * structure.volume, density),
    })
    return controls


def thermodynamic_audit(root, candidates):
    by_hash = defaultdict(list)
    for row in candidates:
        by_hash[row["cif_sha256"]].append(row)

    _, spin_table = read_csv(root / SPIN_MAP)
    results = []
    for row in spin_table:
        matches = by_hash.get(row["sha256"], [])
        atoms = int(row["n_atoms"])
        if any(not math.isclose(Composition(match["cell_composition"]).num_atoms, atoms) for match in matches):
            raise ValueError(f"The DFT and Stage 4 input atom counts differ for {row['historical_structure_id']}")
        delta = 1000 * (float(row["E_AFM_eV"]) - float(row["E_FM_eV"])) / atoms
        residual = delta - float(row["dE_per_atom_meV"])
        if not math.isfinite(residual) or abs(residual) > 0.0052:
            raise ValueError(f"The reported spin splitting fails the rounding check for {row['historical_structure_id']}")
        results.append({
            **{key: row[key] for key in (
                "historical_structure_id", "sha256", "n_atoms", "E_FM_eV", "E_AFM_eV",
                "dE_per_atom_meV", "ground_state", "mag_total_FM", "mag_total_AFM",
            )},
            "stage4_candidate_ids": "|".join(match["structure_id"] for match in matches),
            "matched_stage4_input_cif": bool(matches),
            "calculated_E_AFM_minus_E_FM_meV_per_atom": delta,
            "spin_splitting_rounding_residual_meV_per_atom": residual,
            "matched_DFT_endpoint_geometry_verified": False,
            "compatible_reference_phase_energies_verified": False,
            "eligible_hull_reference": False,
        })

    sources = {
        SPIN_MAP.as_posix(): {
            "rows": len(spin_table),
            "exact_stage4_input_hash_matches": sum(r["matched_stage4_input_cif"] for r in results),
            "spin_energy_pair_fields": ["E_FM_eV", "E_AFM_eV", "dE_per_atom_meV"],
        },
    }
    for path in OTHER_DFT_TABLES:
        fields, rows = read_csv(root / path)
        hash_field = next((name for name in ("cif_sha256", "sha256") if name in fields), None)
        sources[path.as_posix()] = {
            "rows": len(rows),
            "exact_stage4_input_hash_matches": sum(row[hash_field] in by_hash for row in rows) if hash_field else None,
            "spin_energy_pair_fields": [],
        }
    return results, sources


def run(root):
    output = root / PHYSICAL / "final_validation"
    output.mkdir(parents=True, exist_ok=True)
    controls = magnetic_controls(root)
    energies, dft_sources = thermodynamic_audit(root, read_csv(root / STAGE4)[1])
    write_stage_csv_atomic(output / "magnetic_reference_audit.csv", controls, controls[0].keys())
    write_stage_csv_atomic(output / "thermodynamic_reference_audit.csv", energies, energies[0].keys())
    write_json(output / "physical_reference_audit.json", {
        "source_sha256": {p.as_posix(): sha256_file(root / p) for p in (
            STAGE4, MP_CACHE, NOVAMAG, SPIN_MAP, *OTHER_DFT_TABLES,
        )},
        "magnetic_unit_controls": len(controls),
        "phase_and_state_matched_independent_dxmag_pairs": 0,
        "magnetic_limitations": [
            "The Materials Project snapshot reports site spin projections, with no independent total cell spin moment.",
            "NOVAMAG FeNi has a retained total-spin density and an ordered L10 CIF. The saved row gives no magnetic state.",
            "Conversion controls use source-cell moments, with no DXMag prediction and no verified training holdout.",
        ],
        "historical_DFT_sources": dft_sources,
        "historical_paired_spin_energies": len(energies),
        "max_spin_splitting_rounding_residual_meV_per_atom": max(
            abs(r["spin_splitting_rounding_residual_meV_per_atom"]) for r in energies
        ),
        "compatible_independent_thermodynamic_pairs": 0,
        "thermodynamic_limitations": [
            "Historical FM/AFM energies compare two spin calculations on the same archived input identity.",
            "The endpoint structures, energy settings, correction convention and compatible subphase energies are unavailable.",
            "The Materials Project energies and hull distances belong to the reference pool and cannot provide an independent test.",
        ],
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=Path.cwd(), type=Path)
    run(parser.parse_args().repo_root)

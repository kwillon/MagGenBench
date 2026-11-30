"""Trace magnetic-polarization outliers through QC, frozen DXMag outputs and original CIFs."""

from __future__ import annotations

import argparse
import math
import warnings
from collections import Counter
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FormatStrFormatter, NullFormatter
from pymatgen.io.cif import CifFile

from audit_final_physical_references import magnetic_controls
from audit_physical_evaluation_inputs import audit_sources, by_id
from mvpipeline.analysis.manuscript_figure5_v2 import HISTORICAL_COLORS
from mvpipeline.analysis.publication_style import apply_publication_style
from mvpipeline.enrichment.standardized import STANDARDIZED_MASTER_PATH, read_csv, sha256_file
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical import (
    ANGSTROM_CUBED_TO_M_CUBED,
    ATOMIC_MASS_UNIT_KG,
    BOHR_MAGNETON_A_M2,
    VACUUM_PERMEABILITY_H_PER_M,
)
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR, retained_rows, sample_cif_path
from mvpipeline.pipeline.enrichment_annotations import default_structure_loader
from mvpipeline.thermodynamics.full_snapshot import geometry_sha256


STAGE = OUTPUT_DIR / "stage4/physical_properties_full.csv"
OUT = OUTPUT_DIR / "publication_redesign"
J = "predicted_magnetic_polarization_T"
M = "predicted_volumetric_magnetization_A_m"
MOMENT = "magnetism_predicted_moment_value"
THRESHOLDS = (3, 5, 10)
NEAR_FIVE = (4.75, 5.25)
HULL_COLUMNS = tuple(
    f"mode_{mode}_{key}"
    for mode in ("a", "b")
    for key in ("calculation_status", "reference_coverage", "signed_hull_distance_eV_per_atom",
                "screening_hull_distance_eV_per_atom")
)


def unit_check(row, moment, z, volume, mass):
    cell_moment = moment * z
    magnetization = cell_moment * BOHR_MAGNETON_A_M2 / (volume * ANGSTROM_CUBED_TO_M_CUBED)
    polarization = VACUUM_PERMEABILITY_H_PER_M * magnetization
    expected_fields = {
        "formula_units_per_cell": z,
        "unit_cell_volume_A3": volume,
        "unit_cell_mass_kg": mass,
        "predicted_cell_moment_muB": cell_moment,
        M: magnetization,
        "predicted_volumetric_magnetization_kA_m": magnetization / 1000,
        J: polarization,
        "predicted_mass_magnetization_A_m2_kg": cell_moment * BOHR_MAGNETON_A_M2 / mass,
    }
    for field, expected in expected_fields.items():
        if not math.isclose(float(row[field]), expected, rel_tol=1e-10, abs_tol=1e-12 if field != "unit_cell_mass_kg" else 0):
            raise ValueError(f"{row['structure_id']}: independent recomputation disagrees on {field}")
    return {
        "recomputed_cell_moment_muB": cell_moment,
        "recomputed_M_A_m": magnetization,
        "recomputed_mu0M_T": polarization,
        "M_residual_A_m": magnetization - float(row[M]),
        "mu0M_residual_T": polarization - float(row[J]),
    }


def inspect_cif(root, row, source):
    path = root / sample_cif_path(source["cif_path"])
    if sha256_file(path) != row["cif_sha256"]:
        raise ValueError(f"Original CIF changed: {path}")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        structure = default_structure_loader(str(path))
        pipeline_warning_count = len(caught)
        block, = CifFile.from_file(str(path)).data.values()
    comp = structure.composition.element_composition
    formula, z = comp.get_integer_formula_and_factor()
    atoms = comp.num_atoms
    volume = structure.volume
    mass = float(comp.weight) * ATOMIC_MASS_UNIT_KG
    if formula != row["formula_unit"] or comp.formula != row["cell_composition"]:
        raise ValueError(f"Original CIF formula differs from the frozen table: {path}")
    return {
        "cif_reported_formula_sum": block.data.get("_chemical_formula_sum", ""),
        "cif_reported_formula_structural": block.data.get("_chemical_formula_structural", ""),
        "cif_parsed_composition": comp.formula,
        "cif_parsed_reduced_formula": comp.reduced_formula,
        "cif_parsed_n_sites": len(structure),
        "cif_parsed_number_of_atoms": atoms,
        "cif_parsed_volume_per_atom_A3": volume / atoms,
        "cif_parsed_atoms_per_A3": atoms / volume,
        "cif_parsed_mass_density_g_cm3": mass / volume * 1e27,
        "cif_parsed_moment_muB_per_atom": float(source[MOMENT]) * z / atoms,
        "cif_structure_parse_warning_count": pipeline_warning_count,
        "cif_header_parse_warning_count": len(caught) - pipeline_warning_count,
        "exact_ordered_geometry_sha256": geometry_sha256(structure.as_dict()),
        **unit_check(row, float(source[MOMENT]), z, volume, mass),
    }


def subset_summary(rows, selected):
    summarized = []
    subset_flags = [(t, f"above_{t}_T") for t in THRESHOLDS]
    subset_flags.append(("4.75–5.25", "near_5_T"))
    for cohort in ("all", *sorted({row["analysis_cohort"] for row in rows})):
        pool = [row for row in rows if cohort == "all" or row["analysis_cohort"] == cohort]
        items = [row for row in selected if cohort == "all" or row["analysis_cohort"] == cohort]
        for threshold, flag in subset_flags:
            subset = [row for row in items if row[flag]]
            summarized.append({
                "analysis_cohort": cohort,
                "diagnostic_subset": threshold,
                "qc_population": len(pool),
                "diagnostic_count": len(subset),
                "fraction_of_qc_population": len(subset) / len(pool),
                "complete_A": sum(row["mode_a_calculation_status"] == "ok" for row in subset),
                "complete_B": sum(row["mode_b_calculation_status"] == "ok" for row in subset),
                "complete_both": sum(row["mode_a_calculation_status"] == row["mode_b_calculation_status"] == "ok" for row in subset),
                "elemental_Fe": sum(row["formula_unit"] == "Fe" for row in subset),
                "elemental_Co": sum(row["formula_unit"] == "Co" for row in subset),
            })
    return summarized


def plot(output, rows, selected):
    apply_publication_style()
    j_all = np.asarray([float(row[J]) for row in rows])
    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(10.8, 7.0), layout="constrained")
    edges = np.arange(math.floor(j_all.min() * 4), math.ceil(j_all.max() * 4) + 1) / 4
    a.hist(j_all, bins=edges, histtype="step", color="#292D31", linewidth=1.2)
    a.set(yscale="log", xlabel="Signed magnetic polarization (T)", ylabel="QC candidates per 0.25 T")
    b.axhspan(*NEAR_FIVE, color="#E6E6E6", zorder=0)
    for family, color in HISTORICAL_COLORS.items():
        items = [row for row in selected if row["analysis_family"] == family]
        j = [float(row[J]) for row in items]
        b.scatter([row["cif_parsed_volume_per_atom_A3"] for row in items], j,
                  s=16, alpha=.65, color=color, label=family, linewidths=0)
        c.scatter([row["cif_parsed_moment_muB_per_atom"] for row in items], j,
                  s=16, alpha=.65, color=color, linewidths=0)
        paired = [row for row in items if row["mode_a_calculation_status"] == row["mode_b_calculation_status"] == "ok"]
        d.scatter([float(row["mode_b_screening_hull_distance_eV_per_atom"]) * 1000 for row in paired],
                  [float(row[J]) for row in paired], s=16, alpha=.65, color=color, linewidths=0)
    b.set(xlabel="Parsed cell volume per atom (Å³)", ylabel="Signed magnetic polarization (T)")
    c.set(xlabel="Predicted moment per atom (μB)", ylabel="Signed magnetic polarization (T)")
    d.set(xlabel="Mode B screening distance (meV/atom)", ylabel="Signed magnetic polarization (T)",
          xscale="symlog", yscale="symlog")
    d.set_xscale("symlog", linthresh=25)
    d.set_yscale("symlog", linthresh=.25)
    d.set_yticks([3, 5, 10, 12])
    d.yaxis.set_major_formatter(FormatStrFormatter("%g"))
    d.yaxis.set_minor_formatter(NullFormatter())
    b.legend(frameon=False, fontsize=8, loc="upper center", ncol=2, bbox_to_anchor=(.65, 1))
    for tag, ax in zip("ABCD", (a, b, c, d), strict=True):
        ax.set_title(tag, loc="left")
        ax.grid(alpha=.17)
    for threshold in THRESHOLDS:
        a.axvline(threshold, color="#818181", linewidth=.7, linestyle=":")
        for ax in (b, c, d):
            ax.axhline(threshold, color="#818181", linewidth=.7, linestyle=":")
    figures = output / "magnetization_diagnostics"
    figures.mkdir(exist_ok=True)
    fig.savefig(figures / "magnetization_outlier_diagnostics.pdf", dpi=450,
                metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(figures / "magnetization_outlier_diagnostics.png", dpi=450)
    plt.close(fig)


def render_pdf_for_qa(output):
    import pymupdf

    figures = output / "magnetization_diagnostics"
    with pymupdf.open(figures / "magnetization_outlier_diagnostics.pdf") as pdf:
        page, = pdf
        fonts = {record[3].split("+")[-1] for record in page.get_fonts()}
        if fonts != {"Ebrima"}:
            raise ValueError(f"Unexpected embedded font in exported PDF: {fonts}")
        page.get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4), alpha=False).save(
            figures / "magnetization_outlier_pdf_qa.png"
        )


def run(root):
    rows = read_csv(root / STAGE)[1]
    master = by_id(retained_rows(root / STANDARDIZED_MASTER_PATH))
    if by_id(rows).keys() != master.keys():
        raise ValueError("Stage 4 candidate IDs do not match the QC population")
    differences, _, rounding = audit_sources(root, master, {})
    if differences:
        raise ValueError(f"Saved QC and prediction source records differ: {differences[:3]}")
    checks = []
    selected = []
    counts = Counter((row["formula_unit"], float(row[MOMENT])) for row in rows)
    exact_j_counts = Counter(float(row[J]) for row in rows)
    for row in rows:
        uid = row["structure_id"]
        source = master[uid]
        moment = float(source[MOMENT])
        if (row["sample_uid"] != uid or row["analysis_cohort"] != source["analysis_cohort"]
                or sample_cif_path(source["cif_path"]).as_posix() != row["cif_path"]
                or not math.isclose(float(row[MOMENT]), moment, abs_tol=1e-12, rel_tol=0)
                or (source["magnetism_status"], source["magnetism_moment_unit"], source["magnetism_moment_normalization"])
                != ("ok", "muB", "per_formula_unit")):
            raise ValueError(f"Magnetization source or join mismatch: {uid}")
        j = float(row[J])
        check = {
            "structure_id": uid,
            "analysis_cohort": row["analysis_cohort"],
            "raw_dxmag_moment_muB_per_formula_unit": moment,
            "stored_mu0M_T": j,
            "stored_M_A_m": float(row[M]),
            **unit_check(row, moment, float(row["formula_units_per_cell"]),
                         float(row["unit_cell_volume_A3"]), float(row["unit_cell_mass_kg"])),
        }
        checks.append(check)
        if j <= THRESHOLDS[0]:
            continue
        cif = inspect_cif(root, row, source)
        selected.append({
            **check,
            **{key: row[key] for key in (*HULL_COLUMNS, "analysis_family", "analysis_state", "cif_path", "cif_sha256",
                                        "chemical_system", "formula_unit", "formula_units_per_cell", "unit_cell_volume_A3",
                                        "unit_cell_mass_kg", "reduced_formula_from_cif", "original_metadata_formula_reduced",
                                        "predicted_cell_moment_muB", M, J)},
            **cif,
            "qc_status": source["status"],
            "qc_status_source": source["status_source"],
            "qc_density_g_cm3": source["density_g_cm3"],
            "qc_min_interatomic_distance_A": source["mvp_min_distance"],
            "qc_composition_atom_count": source["composition_num_atoms"],
            "dxmag_risk_level": source["magnetism_risk_level"],
            "dxmag_formula_moment_frequency_all_qc": counts[(row["formula_unit"], float(row[MOMENT]))],
            "exact_mu0M_frequency_all_qc": exact_j_counts[j],
            **{f"above_{threshold}_T": j > threshold for threshold in THRESHOLDS},
            "near_5_T": NEAR_FIVE[0] <= j < NEAR_FIVE[1],
        })
    output = root / OUT
    output.mkdir(parents=True, exist_ok=True)
    selected.sort(key=lambda row: (-float(row[J]), row["structure_id"]))
    for name, table in (
        ("magnetization_outliers", selected),
        ("magnetization_outliers_by_cohort", subset_summary(rows, selected)),
        ("magnetization_unit_validation", checks),
    ):
        write_stage_csv_atomic(output / f"{name}.csv", table, table[0].keys())
    for threshold in THRESHOLDS[1:]:
        write_stage_csv_atomic(output / f"magnetization_outliers_above_{threshold}_T.csv",
                               [row for row in selected if row[f"above_{threshold}_T"]], selected[0].keys())
    controls = magnetic_controls(root)
    write_stage_csv_atomic(output / "magnetization_reference_controls.csv", controls, controls[0].keys())
    plot(output, rows, selected)
    report(output, rows, selected, checks, controls, exact_j_counts, rounding)


def report(output, rows, selected, checks, controls, exact_j_counts, rounding):
    groups = [(f"J > {t} T", [row for row in selected if row[f"above_{t}_T"]]) for t in THRESHOLDS]
    groups.append(("4.75 ≤ J < 5.25 T", [row for row in selected if row["near_5_T"]]))
    lines = [
        "# Magnetic-polarization outlier audit", "",
        f"All {len(rows):,} Stage 4 rows match the validated QC and original DXMag records by unique ID. "
        "The original CIF path and SHA-256, parsed stoichiometry and mass, and stored normalization were checked for every J > 3 T row. "
        "Diagnostic cuts use the original signed J values. They do not change eligibility or impose a physical limit.", "",
        "| Diagnostic subset | Count | CIF Fe | CIF Co | Median cell volume per atom (Å³) | Common complete hulls |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, items in groups:
        formula = Counter(r["formula_unit"] for r in items)
        common = sum(r["mode_a_calculation_status"] == r["mode_b_calculation_status"] == "ok" for r in items)
        lines.append(f"| {label} | {len(items)} | {formula['Fe']} | {formula['Co']} | "
                     f"{median(r['cif_parsed_volume_per_atom_A3'] for r in items):.3f} | {common} |")
    top = selected[0]
    prompt = next(row for row in selected if row["structure_id"] == "crystallm_ft__Fe3O4__59")
    near_five_bin_edges = np.arange(4.5, 5.51, .25)
    near_five_counts = [sum(lo <= float(row[J]) < hi for row in rows)
                        for lo, hi in zip(near_five_bin_edges[:-1], near_five_bin_edges[1:])]
    by_formula = {}
    for element in ("Fe", "Co"):
        items = [row for row in groups[1][1] if row["formula_unit"] == element]
        control = next(row for row in controls if row["formula_unit"] == element)
        v_reference = control["unit_cell_volume_A3"] / control["formula_units_per_cell"]
        raw = items[0]["raw_dxmag_moment_muB_per_formula_unit"]
        v = median(row["cif_parsed_volume_per_atom_A3"] for row in items)
        by_formula[element] = (
            f"{element} uses one repeated prediction ({raw:.15g} μB/f.u.). Its >5 T cells have a median of "
            f"{v:.3f} Å³/atom against {v_reference:.3f} Å³/atom in the local MP control. For the same cell volume per atom, "
            f"the frozen scalar would give {control['converted_polarization_T'] * raw / control['input_moment_muB_per_formula_unit']:.3f} T. "
            f"The projected-spin control gives {control['converted_polarization_T']:.3f} T."
        )
    lines += [
        "", "## What produces the band and the upper tail", "",
        "Every >5 T candidate and every candidate in the fixed band around 5 T is elemental Fe or Co by parsed CIF. "
        "The composition-only predictor returned a single scalar for each of these two formulas. For elemental cells the atom count equals Z, "
        "so J is proportional to the fixed per-atom scalar divided by volume per atom. "
        + by_formula["Fe"] + " " + by_formula["Co"], "",
        f"The maximum is {float(top[J]):.3f} T for `{top['structure_id']}`. Its CIF has {top['cif_parsed_n_sites']} sites "
        f"and {top['unit_cell_volume_A3']} Å³, or {top['cif_parsed_volume_per_atom_A3']:.3f} Å³/atom. "
        f"The cell mass and volume imply {top['cif_parsed_mass_density_g_cm3']:.3f} g/cm³. "
        "Both the small volume per atom and the large composition-only moment contribute to the high predicted polarization.", "",
        f"There are {len(exact_j_counts):,} distinct exact polarization values in the complete QC pool, "
        f"{len({r['cif_sha256'] for r in selected})} distinct CIF hashes and "
        f"{len({r['exact_ordered_geometry_sha256'] for r in selected})} distinct ordered parsed geometry hashes above 3 T. "
        "The geometry hash tests exact ordered inputs and allows symmetry-equivalent cells to remain distinct. "
        "The repeated DXMag scalar is formula-specific. The data show no exact 5 T pile-up, threshold substitution, or common polarization cap. "
        f"Four equal 0.25 T bins spanning 4.5 through 5.5 T contain {', '.join(map(str, near_five_counts))} rows in ascending order. "
        "The prior joint plot used a symmetric log y-axis with 0.25 T as the linear threshold, compressing spacing at large positive J. "
        "The band remains visible on linear axes. This audit cannot recover the model’s learned split rules or training overlap.", "",
        f"The CrystaLLM FT candidate `{prompt['structure_id']}` has a CIF composition header of "
        f"`{prompt['cif_reported_formula_sum']}` and an Fe-only site loop. The parser gives "
        f"`{prompt['cif_parsed_composition']}` with {prompt['cif_structure_parse_warning_count']} structure-loading warnings. "
        f"Its original DXMag value equals the Fe scalar, giving {float(prompt[J]):.3f} T on the parsed cell. "
        "The source header is inconsistent with the explicit sites. The join and frozen conversion follow the parsed sites.", "",
        "## Numerical controls", "",
        "The conversion was recalculated in SI from the stored moment, Z and volume for the full QC sample. "
        "For J > 3 T, the independent calculation also used values freshly parsed from the archived CIF. "
        f"The largest all-QC residual was {max(abs(row['M_residual_A_m']) for row in checks):.3g} A/m "
        f"for M and {max(abs(row['mu0M_residual_T']) for row in checks):.3g} T for J. "
        f"The largest original-to-joined DXMag moment formatting residual was {rounding.get('predicted_moment_value', 0):.3g} μB/f.u.", "",
        "The stable MP bcc Fe, hcp Co, fcc Ni and fcc Al cells use their own site-projection sums. The NOVAMAG ordered L1₀ FeNi cell "
        "uses its own stored cell spin density. These controls check units and provide scale comparisons. Total experimental moments, "
        "phase- and state-matched DXMag predictions and model training holdout were unavailable. "
        "Fe3O4, Nd2Fe14B and SmCo5 were excluded from numerical reference comparisons because the local evidence lacked compatible total spin measurements.", "",
        "## Files", "",
        "`magnetization_outliers.csv` contains the >3 T subset, with flags for the >5 T and >10 T subsets and the band around 5 T. "
        "The two further threshold tables contain their exact rows. `magnetization_unit_validation.csv` covers all QC rows. "
        "The diagnostic figure shows the full-range signed histogram, linear volume and moment views for >3 T, and a symlog "
        "joint view for the common complete subset above 3 T. All plot rows can be reproduced from the listed tables.", "",
    ]
    (output / "magnetization_outlier_audit.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=Path.cwd(), type=Path)
    parser.add_argument("--render-qa", action="store_true", help="Verify embedded PDF font and rasterize the export")
    args = parser.parse_args()
    run(args.repo_root)
    if args.render_qa:
        render_pdf_for_qa(args.repo_root / OUT)

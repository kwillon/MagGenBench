"""Generate optional magnetic sensitivity and CrystalFormer correction proposals."""

from collections import Counter

from mvpipeline.enrichment.standardized import read_csv
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR, OUTPUT_NAME

from .download import write_json
from .full_snapshot import STAGE_DIR


def run(root):
    output = root / STAGE_DIR
    data = read_csv(root / OUTPUT_DIR / OUTPUT_NAME)[1]
    columns = (
        "magnetism_predicted_moment_value", "predicted_cell_moment_muB",
        "predicted_volumetric_magnetization_A_m", "predicted_volumetric_magnetization_kA_m",
        "predicted_magnetic_polarization_T", "predicted_mass_magnetization_A_m2_kg",
    )
    negative = Counter()
    sensitivity = []
    for row in data:
        raw = {key: row[key] for key in columns}
        is_negative = bool(raw[columns[0]]) and float(raw[columns[0]]) < 0
        negative[row["analysis_cohort"]] += is_negative
        revised = {}
        for key, value in raw.items():
            revised[f"{key}_magnitude"] = abs(float(value)) if value else None
            revised[f"{key}_clip_at_zero"] = max(0, float(value)) if value else None
        sensitivity.append(dict(structure_id=row["structure_id"], analysis_cohort=row["analysis_cohort"],
                                signed_negative=is_negative, **raw, **revised))
    write_stage_csv_atomic(output / "magnetization_sensitivity.csv", sensitivity, list(sensitivity[0]))
    write_json(output / "magnetization_sensitivity_summary.json", {
        "raw_target": "signed net moment per formula unit under the source spin convention",
        "negative_by_cohort": negative, "negative_total": sum(negative.values()),
        "rows": len(sensitivity),
        "scope": "Optional magnitude and zero-clipping sensitivity representations",
    })

    geometry = {row["structure_id"]: row for row in data}
    proposal = []
    for row in read_csv(root / OUTPUT_DIR / "composition_discrepancy_rows.csv")[1]:
        actual = geometry[row["structure_id"]]
        proposal.append({
            "structure_id": row["structure_id"], "cif_path": row["cif_path"], "cif_sha256": actual["cif_sha256"],
            "stored_formula_label": row["qc_formula_label"], "proposed_formula": row["cif_formula"],
            "proposed_cell_composition": row["cif_cell_composition"], "chemical_system": actual["chemical_system"],
            "change_kind": (
                "stoichiometry" if row["stoichiometry_mismatch"] == "True" else
                "cell_scale" if row["composition_mismatch"] == "True" else
                "label_only" if row["qc_formula_label"] != row["cif_formula"] else "identity"
            ),
        })
    write_stage_csv_atomic(output / "proposed_crystalformer_composition_corrections.csv", proposal, list(proposal[0]))
    (output / "composition_followup.md").write_text(
        "# CrystalFormer Base composition correction proposal\n\n"
        "Review the proposed correction manifest by immutable structure ID and CIF SHA-256 before replay. "
        "The proposal separates stoichiometry, cell scale and label changes.\n\n"
        "| Metric or consumer | Potential dependency and validation |\n"
        "| --- | --- |\n"
        "| Formula uniqueness and within-QC yield | The formula label is used as a grouping key, including unique formula per generated candidate. |\n"
        "| Formula and space-group diversity | Rebuild joint counts with the pinned QC population and space groups. |\n"
        "| Novelty and deduplication | Audit formula-indexed training lookup, exact formula buckets, candidate grouping and the provenance of any formula-level novelty label before replay. |\n"
        "| Compound class and class contrasts | Recheck formula-derived group membership and percentages. The prior controlled comparison found equal class labels. |\n"
        "| Formula-conditioned magnetic and phase analyses | Audit formula-level aggregations, labels, merges and composition-derived fractions wherever the source is metadata. |\n"
        "| Multiobjective evaluation | Replay normalized formula-diversity and novelty criteria where used, joint yields, Pareto membership, ranks, and ablation and scenario comparisons. |\n"
        "| Physical predictions and CIF-derived descriptors | Retain existing CIF-based energy, magnetism, geometry and descriptors for unchanged structure IDs. Reassess population membership separately if QC changes. |\n",
        encoding="utf-8",
    )

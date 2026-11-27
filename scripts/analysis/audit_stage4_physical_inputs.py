"""Audit the CrystalFormer formula counterfactual and existing DFT evidence."""

from __future__ import annotations

import argparse
import math
from collections import Counter
from pathlib import Path
from statistics import median

from pymatgen.core import Composition

from mvpipeline.enrichment.standardized import read_csv, sha256_file
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR
from mvpipeline.thermodynamics.download import write_json
from mvpipeline.thermodynamics.full_run import (
    RUN_ENERGY_NAME, cached_energies, frozen_protocol, geometry_energy_index, geometry_index, make_hull,
)
from mvpipeline.thermodynamics.full_snapshot import FULL_CACHE, STAGE_DIR
from mvpipeline.thermodynamics.references import ReferenceCache, subsystems


def dft_audit(root, output, rows):
    sources = ("tables/figure_sources/DFT_figure4D_updated.csv", "tables/figure_sources/figure4/Figure4D_summary.csv",
               "filter/paper/data/dft_fm_source_map.csv", "filter/paper/data/dft_afm_source_map.csv")
    index = {row["cif_sha256"]: row["structure_id"] for row in rows}
    audits = []
    matches = []
    for source in sources:
        path = root / source
        fields, entries = read_csv(path)
        audited = [col for col in fields if "energy" in col.lower() or "hull" in col.lower()]
        hits = [row for row in entries if (row.get("cif_sha256") or row.get("sha256")) in index]
        audits.append({"path": source, "sha256": sha256_file(path), "rows": len(entries),
                       "energy_or_hull_fields": audited, "matching_cif_sha256": len(hits)})
        if source == sources[0]:
            matches.extend({"candidate_id": index[row["cif_sha256"]], "dft_record_id": row["structure_id"],
                            "cif_sha256": row["cif_sha256"], "status": "magnetic_evidence_only"} for row in hits)
    write_stage_csv_atomic(output / "dft_magnetic_identity_matches.csv", matches,
                           ("candidate_id", "dft_record_id", "cif_sha256", "status"))
    write_json(output / "dft_thermodynamic_audit.json", {
        "sources": audits, "compatible_thermodynamic_pairs": 0,
        "status": "compatible_DFT_energy_evidence_unavailable",
        "limitation": "Existing Figure 4D data describe magnetic labels and moments. Matching CIF identity alone "
                      "does not establish a compatible total-energy protocol, geometry or reference convention.",
    })


def composition_audit(root, output, rows):
    corrections = {row["structure_id"]: row for row in read_csv(
        root / STAGE_DIR / "proposed_crystalformer_composition_corrections.csv")[1]}
    crystalformer = [row for row in rows if row["structure_id"] in corrections]
    affected = [row for row in crystalformer if corrections[row["structure_id"]]["change_kind"] == "stoichiometry"]
    systems = set().union(*(subsystems(row["chemical_system"]) for row in affected))
    training = {Composition(row["reduced_formula"]).reduced_formula for row in
                read_csv(root / "datasets/crystalformer/train_reference.csv")[1]}
    index = geometry_index(root)
    cache = cached_energies(output / RUN_ENERGY_NAME, frozen_protocol(root))
    aliases = geometry_energy_index(index, cache)
    predictions = {payload: aliases[geometry] for payload, (geometry, _) in index.items() if geometry in aliases}
    references = ReferenceCache(root / STAGE_DIR / FULL_CACHE, read_only=True)
    try:
        hulls = {mode: make_hull(references, mode, predictions, systems=systems)[0] for mode in ("a", "b")}
    finally:
        references.close()
    results = []
    for row in affected:
        metadata = Composition(row["original_metadata_composition"])
        actual = Composition(row["cell_composition"])
        if metadata.chemical_system != actual.chemical_system:
            raise ValueError("The CrystalFormer frozen correction manifest implies a different system")
        record = {key: row[key] for key in (
            "structure_id", "chemical_system", "original_metadata_composition", "cell_composition",
            "reduced_formula_from_cif", "chgnet_energy_eV_per_atom", "predicted_magnetic_polarization_T",
        )}
        record["metadata_formula_in_train_reference"] = metadata.reduced_formula in training
        record["cif_formula_in_train_reference"] = actual.reduced_formula in training
        for mode, hull in hulls.items():
            status = row[f"mode_{mode}_calculation_status"]
            record[f"mode_{mode}_status"] = status
            record[f"mode_{mode}_signed_cif_eV_per_atom"] = row[f"mode_{mode}_signed_hull_distance_eV_per_atom"]
            if status in {"ok", "approximate"}:
                diagram = hull.diagram(row["chemical_system"])
                old = diagram.get_hull_energy_per_atom(metadata)
                new = diagram.get_hull_energy_per_atom(actual)
                if not math.isclose(new, float(row[f"mode_{mode}_reference_hull_energy_eV_per_atom"]),
                                    rel_tol=0, abs_tol=1e-7):
                    raise ValueError("CrystalFormer reference-only control failed")
                record[f"mode_{mode}_metadata_reference_only_eV_per_atom"] = old
                record[f"mode_{mode}_cif_reference_eV_per_atom"] = new
                record[f"mode_{mode}_reference_metadata_minus_cif_eV_per_atom"] = old - new
        results.append(record)
    fields = list(dict.fromkeys(key for row in results for key in row))
    write_stage_csv_atomic(output / "crystalformer_physical_composition_impact.csv", results, fields)
    summary = {
        "crystalformer_base_qc": len(crystalformer),
        "affected": len(affected),
        "changes_by_type": Counter(row["change_kind"] for row in corrections.values()),
        "stored_unique_formula_labels": len({row["original_metadata_formula_reduced"] for row in crystalformer}),
        "cif_unique_formulas": len({row["reduced_formula_from_cif"] for row in crystalformer}),
        "exact_training_formula_lookup_changed": sum(
            row["metadata_formula_in_train_reference"] != row["cif_formula_in_train_reference"] for row in results
        ),
        "training_reference_sha256": sha256_file(root / "datasets/crystalformer/train_reference.csv"),
    }
    for mode in hulls:
        key = f"mode_{mode}_reference_metadata_minus_cif_eV_per_atom"
        summary[f"mode_{mode}_reference_sensitivity"] = {
            status: {"n": len(values), "median_abs_reference_delta_meV_per_atom": 1000 * median(map(abs, values)),
                     "median_signed_reference_delta_meV_per_atom": 1000 * median(values)}
            for status in ("ok", "approximate")
            if (values := [row[key] for row in results if key in row and row[f"mode_{mode}_status"] == status])
        }
    write_json(output / "crystalformer_physical_composition_audit.json", summary)
    report = [
        "# CrystalFormer Base composition discrepancy", "",
        f"The Stage 3 correction manifest identifies {len(affected)} stoichiometry changes among "
        f"{len(crystalformer)} CrystalFormer Base QC structures. A separate set of formula scale and "
        "label proposals remains in the frozen manifest.", "",
        f"The historical formula labels give {summary['stored_unique_formula_labels']} distinct keys. "
        f"The CIF-based labels give {summary['cif_unique_formulas']}. Exact formula membership in the "
        f"CrystalFormer training reference changes for {summary['exact_training_formula_lookup_changed']} "
        "affected structures. This checks a formula lookup only. Structural novelty, deduplication, "
        "canonical diversity and multiobjective rankings require a separate controlled historical replay.", "",
        "Actual Stage 4 predictions use the CIF composition, cell, saved CHGNet energy and signed DXMag "
        "prediction. The same element sets apply to the metadata and CIF compositions for the affected "
        "rows. The rows therefore use the same reference chemical subsystems.", "",
        "| Mode | Coverage status | Rows | Median absolute reference energy shift, meV/atom |",
        "| --- | --- | ---: | ---: |",
        *(f"| {mode.upper()} | {status} | {value['n']} | {value['median_abs_reference_delta_meV_per_atom']:.2f} |"
          for mode in hulls for status, value in summary[f"mode_{mode}_reference_sensitivity"].items()),
        "",
        "The sensitivity compares reference hull energies at the two compositions. The stored candidate "
        "energy and moment describe the actual CIF. The alternate metadata composition has no predicted "
        "candidate energy or derived magnetization assigned here.", "",
        "[Per-structure checks](crystalformer_physical_composition_impact.csv) · "
        "[Historical composition proposal](../stage3/proposed_crystalformer_composition_corrections.csv)",
    ]
    (output / "crystalformer_composition_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    args = parser.parse_args()
    output = args.repo_root / OUTPUT_DIR / "stage4"
    rows = read_csv(output / "physical_properties_full.csv")[1]
    dft_audit(args.repo_root, output, rows)
    composition_audit(args.repo_root, output, rows)


if __name__ == "__main__":
    main()

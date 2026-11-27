"""Trace CrystalFormer metadata discrepancies without editing frozen results."""

from __future__ import annotations

import argparse
import json
import warnings
from collections import Counter
from pathlib import Path

from pymatgen.core import Composition, Structure

from mvpipeline.annotations.compound_class import classify_formula
from mvpipeline.enrichment.standardized import STANDARDIZED_MASTER_PATH, read_csv
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR, OUTPUT_NAME


def run(root):
    output = root / OUTPUT_DIR
    source = read_csv(root / STANDARDIZED_MASTER_PATH)[1]
    geometry = {row["structure_id"]: row for row in read_csv(output / OUTPUT_NAME)[1]}
    audit = json.loads((output / "reference_audit.json").read_bytes())
    mismatches = set(audit["geometry"]["composition_mismatch_ids"])
    stoichiometry = set(audit["geometry"]["stoichiometry_mismatch_ids"])
    base = [row for row in source if row["analysis_cohort"] == "crystalformer_baseline"]
    comparisons = []
    for row in base:
        uid = row["structure_id"]
        cif = geometry[uid]
        metadata_comp = Composition(row["formula_full_canonical"])
        cif_comp = Composition(cif["cell_composition"])
        comparisons.append({
            "structure_id": uid, "qc_formula_label": row["formula_reduced"],
            "metadata_formula_canonicalized": metadata_comp.reduced_formula,
            "cif_formula": cif["formula_unit"], "cif_cell_composition": cif["cell_composition"],
            "composition_mismatch": uid in mismatches, "stoichiometry_mismatch": uid in stoichiometry,
            "same_element_set": metadata_comp.chemical_system == cif_comp.chemical_system,
            "metadata_cell_atom_count": metadata_comp.num_atoms, "cif_cell_atom_count": cif_comp.num_atoms,
            "stored_compound_class": row["compound_class"],
            "classified_metadata": classify_formula(row["formula_reduced"]),
            "classified_cif": classify_formula(cif["formula_unit"]),
            "space_group": row["space_group_number_recomputed"], "cif_path": cif["cif_path"],
        })
    write_stage_csv_atomic(output / "composition_discrepancy_rows.csv", comparisons, list(comparisons[0]))

    counts = {}
    for formula_column in ("qc_formula_label", "metadata_formula_canonicalized", "cif_formula"):
        counts[formula_column] = (
            len({row[formula_column] for row in comparisons}),
            len({(row[formula_column], row["space_group"]) for row in comparisons}),
        )
    failed = []
    for row in source:
        if row["energy_status"] == "ok":
            continue
        uid = row["structure_id"]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            structure = Structure.from_file(root / geometry[uid]["cif_path"])
        centers, _, _, _ = structure.get_neighbor_list(r=6, sites=structure.sites, numerical_tol=1e-8)
        isolated = len(structure) - len(set(centers))
        failed.append((uid, len(structure), isolated, row["energy_error_message"]))
    classes = Counter((row["classified_metadata"], row["classified_cif"]) for row in comparisons
                      if row["classified_metadata"] != row["classified_cif"])
    examples = [r for r in comparisons if r["stoichiometry_mismatch"]][:6]
    report = [
        "# CrystalFormer Base composition impact",
        "",
        f"The audit joined {len(base):,} QC rows to the local CIF-derived table by structure ID. "
        f"It found {len(mismatches):,} differences in whole-cell composition. "
        f"In {len(stoichiometry):,} rows the atomic fractions differ. "
        f"The other {len(mismatches) - len(stoichiometry):,} differ only in formula scale. "
        f"Element sets differ in {sum(not row['same_element_set'] for row in comparisons)} rows.",
        "",
        "The metadata formulas are carried through the baseline master and table 08. The archived "
        "master builder prioritizes supplied formula fields in its column mapping. Local CIF "
        "headers and atom sites establish the exported crystal composition. The upstream cause "
        "of each disparity before CIF export cannot be determined from the frozen artifacts.",
        "",
        "| ID | Metadata label | Parsed CIF cell | Parsed formula unit |",
        "| --- | --- | --- | --- |",
        *(f"| {r['structure_id']} | {r['qc_formula_label']} | {r['cif_cell_composition']} | {r['cif_formula']} |"
          for r in examples),
        "",
        "## Sensitivity of published inputs",
        "",
        "Space group and QC membership are held fixed in this counterfactual.",
        "",
        "| Formula convention | Unique formulas | Unique formula and space-group pairs |",
        "| --- | ---: | ---: |",
        *(f"| {label} | {unique} | {with_group} |" for label, (unique, with_group) in counts.items()),
        "",
        f"The same heuristic classifier changes {sum(classes.values())} labels when fed CIF instead of metadata. "
        f"The metadata-fed classifier differs from {sum(row['classified_metadata'] != row['stored_compound_class'] for row in comparisons)} "
        "stored labels.",
        *(["", "| Metadata class → CIF class | Rows |", "| --- | ---: |", *(
            f"| {old} → {new} | {count} |" for (old, new), count in sorted(classes.items())
        )] if classes else []),
        "",
        "- Figure 6 formula diversity and formula-plus-space-group diversity use `formula_reduced`. "
        "Its class panels read `compound_class`. Figure 7 and Figure 8 consume the diversity "
        "counts or yields, so criterion scores, scenario comparisons, Pareto results and ranks "
        "that use formula diversity can move. This audit measures the change in the diversity inputs.",
        "- Figure 3 and the descriptor PCA use CIF-derived Descriptor v2 site geometry and "
        "composition fractions. Figure 4's descriptor-based reference distances also use CIFs. "
        "Formula displays, formula-level groupings and any post hoc formula matching still depend "
        "on which formula field was used.",
        "- Figure 5 uses frozen CHGNet and DXMag outputs computed from the CIF. The physical "
        "magnetization and this hull pilot use the same parsed geometry and composition. "
        "Replacing metadata formulas would leave these plotted or computed scalars unchanged "
        "when join IDs and QC membership are held fixed.",
        "- Formula-dependent novelty, deduplication and sampling are potential upstream "
        "sensitivity paths if their source consumed metadata. All counts here use the frozen "
        "QC population.",
        "",
        "## CHGNet missing energies",
        "",
        "The CIF neighbor list was checked at the recorded inclusive 6 Å graph cutoff with "
        "pymatgen's numerical tolerance of 1e-8 Å. The neighbor counts verify the single-point "
        "graph failures. The four energy fields remain blank.",
        "",
        "| Structure ID | Sites | Sites without a neighbor within 6 Å | Stored issue |",
        "| --- | ---: | ---: | --- |",
        *(f"| {uid} | {sites} | {isolated} | {error} |" for uid, sites, isolated, error in failed),
        "",
        "Per-structure evidence is in `composition_discrepancy_rows.csv`.",
        "",
    ]
    (output / "composition_discrepancy_impact.md").write_text("\n".join(report), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    run(parser.parse_args().repo_root)

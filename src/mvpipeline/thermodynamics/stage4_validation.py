"""Join and independently validate Stage 4 physical results."""

from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from importlib.metadata import version

from mvpipeline.enrichment.standardized import (
    EXPECTED_TOTAL_ROWS, STANDARDIZED_COHORTS, STANDARDIZED_MASTER_PATH, read_csv, sha256_file,
)
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR, OUTPUT_NAME

from .download import write_json
from .full_snapshot import FULL_CACHE, PROVENANCE, STAGE_DIR, VERSION, json_entry_rows
from .references import ReferenceCache

SUCCESS = {"ok", "approximate"}
TOLERANCE = 1e-7


def unique_index(rows):
    index = {row["structure_id"]: row for row in rows}
    if len(index) != len(rows) or "" in index:
        raise ValueError("Duplicate or missing structure ID")
    return index


def enrich_combined(root, rows):
    source = unique_index(read_csv(root / STANDARDIZED_MASTER_PATH)[1])
    sensitivity = unique_index(read_csv(root / STAGE_DIR / "magnetization_sensitivity.csv")[1])
    geometry = json.loads((root / OUTPUT_DIR / "reference_audit.json").read_bytes())["geometry"]
    differing = set(geometry["composition_mismatch_ids"])
    stoichiometry = set(geometry["stoichiometry_mismatch_ids"])
    for row in rows:
        uid = row["structure_id"]
        raw = source[uid]
        sensitivity_fields = {key: val for key, val in sensitivity[uid].items()
                              if key.endswith(("_magnitude", "_clip_at_zero")) or key == "signed_negative"}
        row.update({
            "generator": row["analysis_family"],
            "original_metadata_composition": raw["formula_full_canonical"],
            "original_metadata_formula_reduced": raw["formula_reduced"],
            "original_metadata_composition_raw": raw["formula_full"],
            "composition_discrepancy": uid in differing,
            "stoichiometry_discrepancy": uid in stoichiometry,
            "reduced_formula_from_cif": row["formula_unit"],
            "n_elements": len(row["chemical_system"].split("-")) if row["chemical_system"] else None,
            "chgnet_energy_eV_per_atom": raw["energy_total_energy_eV_per_atom"],
            "chgnet_energy_total_eV": raw["energy_total_energy_eV"],
            "chgnet_status": raw["energy_status"],
            "chgnet_error": raw["energy_error_message"],
            "yb_unsupported": "Yb" in row["chemical_system"].split("-"),
            **sensitivity_fields,
        })
    return rows


def phase_fractions(composition):
    total = sum(composition.values())
    return {el: amount / total for el, amount in composition.items()}


def validate_decomposition(row, mode, phases, elemental=None):
    from pymatgen.core import Composition

    def field(key):
        return row[f"mode_{mode}_{key}"]

    comp = Composition(row["cell_composition"]).get_el_amt_dict()
    fractions = phase_fractions(comp)
    reported = json.loads(field("reference_phase_ids"))
    weights = json.loads(field("decomposition_coefficients"))
    products = json.loads(field("decomposition_products"))
    if not reported or len(reported) != len(weights) or len(weights) != len(products) or min(weights) < 0:
        raise ValueError(f"Invalid phase decomposition for {row['structure_id']}")
    reconstructed = defaultdict(float)
    hull_from_phases = 0.0
    for identity, weight in zip(reported, weights, strict=True):
        ref_comp, energies = phases[(identity["material_id"], identity["entry_id"])]
        if ref_comp.keys() - comp.keys():
            raise ValueError("Decomposition contains ineligible elements")
        for el, fraction in phase_fractions(ref_comp).items():
            reconstructed[el] += weight * fraction
        hull_from_phases += weight * energies[mode] / sum(ref_comp.values())
    residual = max(abs(sum(weights) - 1), *(abs(reconstructed[el] - val) for el, val in fractions.items()))
    if residual > TOLERANCE or float(field("composition_residual")) > TOLERANCE:
        raise ValueError(f"Composition residual too large for {row['structure_id']}")
    energy = float(row["chgnet_energy_eV_per_atom"])
    total = float(row["chgnet_energy_total_eV"])
    signed = float(field("signed_hull_distance_eV_per_atom"))
    checks = (
        (energy * sum(comp.values()), total, 1e-8),
        (hull_from_phases, float(field("reference_hull_energy_eV_per_atom")), TOLERANCE),
        (energy - hull_from_phases, signed, TOLERANCE),
        (max(signed, 0), float(field("screening_hull_distance_eV_per_atom")), TOLERANCE),
    )
    if elemental is not None:
        elemental_energy = sum(fractions[el] * elemental[mode][el] for el in comp)
        checks += (
            (energy - elemental_energy, float(field("formation_energy_eV_per_atom")), TOLERANCE),
            (hull_from_phases - elemental_energy, float(field("reference_hull_formation_energy_eV_per_atom")),
             TOLERANCE),
        )
    if not all(math.isclose(actual, expected, rel_tol=1e-8, abs_tol=tol) for actual, expected, tol in checks):
        raise ValueError(f"Energy/units reconciliation failed for {row['structure_id']} in {mode}")
    return residual


def validate_stage4(root, output):
    from .full_run import (RUN_ENERGY_NAME, cached_energies, candidate_rows, frozen_protocol, geometry_energy_index,
                           geometry_index, make_hull, score_one)

    rows = read_csv(output / "physical_properties_full.csv")[1]
    original = unique_index(read_csv(root / OUTPUT_DIR / OUTPUT_NAME)[1])
    expected = {cohort.key: cohort.expected_count for cohort in STANDARDIZED_COHORTS}
    if len(rows) != EXPECTED_TOTAL_ROWS or Counter(row["analysis_cohort"] for row in rows) != expected:
        raise ValueError("Unexpected full QC population")
    if unique_index(rows).keys() != original.keys():
        raise ValueError("Full output IDs differ from the input population")
    verification = json.loads((output / "reference_snapshot_verification.json").read_bytes())
    manifest = json.loads((root / STAGE_DIR / PROVENANCE).read_bytes())
    if verification["snapshot_payload_sha256"] != manifest["snapshot_payload_sha256"]:
        raise ValueError("Reference snapshot differs from preflight")
    if any(row["magnetism_predicted_moment_value"] != original[row["structure_id"]]["magnetism_predicted_moment_value"]
           for row in rows):
        raise ValueError("Signed DXMag values changed")

    index = geometry_index(root)
    cache = cached_energies(output / RUN_ENERGY_NAME, frozen_protocol(root))
    by_geometry = geometry_energy_index(index, cache)
    predicted = {payload: by_geometry[geometry] for payload, (geometry, _) in index.items()
                 if geometry in by_geometry}
    if len(by_geometry) != manifest["snapshot_unique_structures"]:
        raise ValueError("Reference inference has unattempted geometries")
    ref_failures = []
    phases = {}
    elemental = {"a": {}, "b": {}}
    db = ReferenceCache(root / STAGE_DIR / FULL_CACHE, read_only=True)
    try:
        for system, material, eid, phase in json_entry_rows(db.db):
            comp = phase["composition"]
            result = predicted[phase["structure_sha256"]]
            energy = result.get("energy_eV_per_atom")
            if energy is None:
                ref_failures.append({"chemical_system": system, "material_id": material, "entry_id": eid,
                                     "structure_sha256": phase["structure_sha256"], "reason": result["error"]})
            phases[(material, eid)] = (comp, {"a": phase["corrected_energy_total_eV"],
                                             "b": energy * sum(comp.values()) if energy is not None else None})
            if len(comp) == 1:
                element = next(iter(comp))
                values = {"a": phase["corrected_energy_total_eV"] / sum(comp.values())
                          if phase["mp_selected_energy"] else None, "b": energy}
                for mode, value in values.items():
                    if value is not None:
                        elemental[mode][element] = min(value, elemental[mode].get(element, value))

        statuses = {"a": Counter(), "b": Counter()}
        maximum = {"a": 0.0, "b": 0.0}
        flags = []
        failures = []
        for row in rows:
            for mode in ("a", "b"):
                prefix = f"mode_{mode}_"
                status = row[prefix + "calculation_status"]
                coverage = row[prefix + "reference_coverage"]
                statuses[mode][status] += 1
                if status != "ok":
                    reason = row[prefix + "error_message"] or (
                        f"Missing elemental phases: {row[prefix + 'missing_elemental_references']}"
                        if status == "missing_elemental_reference" else
                        "At least one eligible reference energy is missing" if status == "approximate" else status
                    )
                    failures.append({"structure_id": row["structure_id"], "cohort": row["analysis_cohort"],
                                     "mode": mode, "status": status, "coverage": coverage, "reason": reason})
                if status not in SUCCESS:
                    if row[prefix + "signed_hull_distance_eV_per_atom"]:
                        raise ValueError("Unsupported candidate carries a hull score")
                    continue
                if (status == "ok" and coverage != "complete") or (status == "approximate" and coverage != "incomplete"):
                    raise ValueError("Hull coverage misclassified")
                maximum[mode] = max(maximum[mode], validate_decomposition(row, mode, phases, elemental))
                signed = float(row[prefix + "signed_hull_distance_eV_per_atom"])
                if signed < 0 or signed > 1:
                    flags.append({"structure_id": row["structure_id"], "cohort": row["analysis_cohort"],
                                  "mode": mode, "status": status,
                                  "flag": "negative" if signed < 0 else "above_1_eV_per_atom",
                                  "distance_eV_per_atom": signed})

        rng = random.Random(1984)
        selection = set()
        for cohort in expected:
            pool = sorted(row["structure_id"] for row in rows if row["analysis_cohort"] == cohort)
            selection.update(rng.sample(pool, 10))
        selection.update(row["structure_id"] for row in rows if row["chgnet_status"] != "ok" or
                         int(row["n_elements"] or 0) >= 9)
        row_map = unique_index(rows)
        replay = []
        inputs = [row for row in candidate_rows(root) if row["structure_id"] in selection]
        for mode in ("a", "b"):
            fresh, _ = make_hull(db, mode, predicted)
            for row in inputs:
                uid = row["structure_id"]
                result = score_one(row, fresh, approximate=mode == "b")
                original_status = row_map[uid][f"mode_{mode}_calculation_status"]
                original_distance = row_map[uid][f"mode_{mode}_signed_hull_distance_eV_per_atom"]
                new_distance = result.get("signed_hull_distance_eV_per_atom")
                delta = abs(float(original_distance) - new_distance) if original_distance and new_distance is not None else None
                if result["calculation_status"] != original_status or bool(original_distance) != (new_distance is not None) or (
                    delta is not None and delta > TOLERANCE
                ):
                    raise ValueError(f"Repeat calculation differs for {uid} in {mode}")
                replay.append({"structure_id": uid, "mode": mode, "status": original_status,
                               "absolute_distance_difference_eV_per_atom": delta})
    finally:
        db.close()
    write_stage_csv_atomic(output / "failed_calculations.csv", failures,
                           ("structure_id", "cohort", "mode", "status", "coverage", "reason"))
    write_stage_csv_atomic(output / "failed_reference_geometries.csv", ref_failures,
                           ("chemical_system", "material_id", "entry_id", "structure_sha256", "reason"))
    write_stage_csv_atomic(output / "signed_distance_flags.csv", flags,
                           ("structure_id", "cohort", "mode", "status", "flag", "distance_eV_per_atom"))
    write_stage_csv_atomic(output / "replayed_hull_subset.csv", replay, list(replay[0]))
    yb = {row["structure_id"] for row in rows if row["yb_unsupported"] == "True"}
    missing = {row["structure_id"] for row in rows if row["chgnet_status"] != "ok"}
    write_json(output / "validation_report.json", {
        "candidate_count": len(rows), "unique_structure_ids": len(original), "cohorts": expected,
        "mode_statuses": statuses, "max_atomic_fraction_residual": maximum,
        "yb_unsupported": len(yb), "missing_candidate_chgnet": len(missing),
        "yb_missing_chgnet_intersection": sorted(yb & missing),
        "reference_attempts": len(by_geometry), "reference_failures": len(ref_failures),
        "signed_negative_and_high_counts": {f"{mode}_{flag}": n for (mode, flag), n in
                                           Counter((row["mode"], row["flag"]) for row in flags).items()},
        "replayed_candidates": len(inputs), "replayed_mode_calculations": len(replay),
        "input_magnetization_sha256": sha256_file(root / OUTPUT_DIR / OUTPUT_NAME),
        "combined_sha256": sha256_file(output / "physical_properties_full.csv"),
        "reference_snapshot_sha256": verification["snapshot_payload_sha256"],
        "solver_library_versions": {name: version(name) for name in ("numpy", "scipy", "pymatgen", "pymatgen-core")},
    })
    print(f"Validated {len(rows)} candidate IDs, {len(by_geometry)} reference attempts and {len(replay)} independent hull replays")

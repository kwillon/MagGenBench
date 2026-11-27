"""Audit the frozen physical-evaluation inputs and local MP formula cache."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from importlib.metadata import version
from itertools import combinations
from math import isclose
from pathlib import Path

from pymatgen.core import Composition

from mvpipeline.enrichment.standardized import (
    BASELINE_MANIFEST,
    STANDARDIZED_COHORTS,
    STANDARDIZED_MASTER_PATH,
    read_csv,
    sha256_file,
    split_baseline_manifest,
)
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR, OUTPUT_NAME, retained_rows, sample_cif_path

MP_CACHE = Path("tables/mp_reference_for_benchmark.cache.json")
LATE_FT = {"crystalformer_finetuned", "crystallm_finetuned"}
STAGES = (("energy", "06_energy", "chgnet"), ("magnetism", "07_magnetic_descriptors", "dxmag"))


def by_id(rows):
    index = {}
    for row in rows:
        key = row["structure_id"]
        if not key or key in index:
            raise ValueError(f"Missing or duplicate structure_id {key!r}")
        index[key] = row
    return index


def audit_sources(root, master, hashes):
    baseline = split_baseline_manifest(root / BASELINE_MANIFEST)
    hashes[BASELINE_MANIFEST.as_posix()] = sha256_file(root / BASELINE_MANIFEST)
    differences = []
    rounding_counts = Counter()
    rounding_maximum = {}
    for cohort in STANDARDIZED_COHORTS:
        expected = {uid: row for uid, row in master.items() if row["analysis_cohort"] == cohort.key}
        if cohort.source_manifest:
            path = cohort.source_manifest
            hashes[path.as_posix()] = sha256_file(root / path)
            manifest = read_csv(root / path)[1]
        else:
            manifest = baseline[cohort.key][1]
        qc = by_id(row for row in manifest if row["status"] == "validated")
        if qc.keys() != expected.keys():
            raise ValueError(f"{cohort.key}: QC and enrichment IDs differ")
        for uid, row in qc.items():
            joined = expected[uid]
            if (
                row["sample_uid"] != uid
                or row["model_name"] != cohort.model_name
                or joined["model_name"] != cohort.model_name
                or sample_cif_path(row["cif_path"]) != sample_cif_path(joined["cif_path"])
            ):
                differences.append({"structure_id": uid, "source": "qc_manifest"})
        for prefix, folder, suffix in STAGES:
            rel = (
                f"phase5b_{cohort.key}_{suffix}.csv"
                if cohort.key in LATE_FT else f"standardized/{cohort.key}_{suffix}.csv"
            )
            path = Path("tables") / folder / rel
            hashes[path.as_posix()] = sha256_file(root / path)
            source = by_id(read_csv(root / path)[1])
            if source.keys() != expected.keys():
                raise ValueError(f"{path}: stage and QC IDs differ")
            for uid, stage in source.items():
                different_fields = []
                for key, value in stage.items():
                    if key == "structure_id":
                        continue
                    joined_value = expected[uid][f"{prefix}_{key}"]
                    if value == joined_value:
                        continue
                    try:
                        delta = abs(float(value) - float(joined_value))
                    except ValueError:
                        delta = float("inf")
                    if delta <= 1e-12:
                        field = f"{prefix}_{key}"
                        rounding_counts[field] += 1
                        rounding_maximum[field] = max(rounding_maximum.get(field, 0), delta)
                    else:
                        different_fields.append(key)
                if different_fields:
                    differences.append({"structure_id": uid, "source": path.as_posix(), "fields": different_fields})
    return differences, rounding_counts, rounding_maximum


def system_inventory(master, results, cache):
    all_systems = Counter()
    energy_systems = Counter()
    issues = []
    for uid, row in master.items():
        result = results[uid]
        system = result["chemical_system"]
        if system:
            all_systems[system] += 1
        if row["energy_status"] != "ok" or not system:
            continue
        composition = Composition(result["cell_composition"])
        energy = float(row["energy_total_energy_eV_per_atom"])
        total = float(row["energy_total_energy_eV"])
        if not isclose(total, energy * composition.num_atoms, rel_tol=1e-8, abs_tol=1e-8):
            issues.append(uid)
        else:
            energy_systems[system] += 1

    required_by = Counter()
    for system in all_systems:
        elements = system.split("-")
        required_by.update(
            "-".join(subsystem)
            for size in range(1, len(elements) + 1)
            for subsystem in combinations(elements, size)
        )
    cached_by_system = Counter(Composition(phase["mp_formula_pretty"]).chemical_system for phase in cache)
    inventory = [
        {
            "chemical_system": system,
            "n_elements": len(system.split("-")),
            "candidate_rows": all_systems[system],
            "candidate_rows_with_consistent_chgnet_energy": energy_systems[system],
            "required_by_n_candidate_systems": required_by[system],
            "local_mp_lattice_metadata_records": cached_by_system[system],
        }
        for system in sorted(required_by, key=lambda system: (system.count("-"), system))
    ]
    return inventory, issues


def geometry_audit(master, results):
    composition_mismatches = []
    stoichiometry_mismatches = []
    volume_mismatches = []
    for uid, row in master.items():
        result = results[uid]
        if not result["cell_composition"]:
            continue
        annotated = Composition(row["formula_full_recomputed"] or row["formula_full_canonical"])
        parsed = Composition(result["cell_composition"])
        if not annotated.almost_equals(parsed, rtol=0, atol=1e-6):
            composition_mismatches.append(uid)
            if not annotated.fractional_composition.almost_equals(
                parsed.fractional_composition, rtol=0, atol=1e-6
            ):
                stoichiometry_mismatches.append(uid)
        if row["volume_A3"] and result["unit_cell_volume_A3"] and not isclose(
            float(row["volume_A3"]), float(result["unit_cell_volume_A3"]), rel_tol=1e-6
        ):
            volume_mismatches.append(uid)
    return {
        "unique_cif_paths": len({row["cif_path"] for row in results.values() if row["cif_path"]}),
        "unique_cif_sha256": len({row["cif_sha256"] for row in results.values() if row["cif_sha256"]}),
        "composition_mismatch_ids": composition_mismatches,
        "stoichiometry_mismatch_ids": stoichiometry_mismatches,
        "volume_mismatch_ids": volume_mismatches,
    }


def run(root):
    output = root / OUTPUT_DIR
    inputs = (STANDARDIZED_MASTER_PATH, OUTPUT_DIR / OUTPUT_NAME, MP_CACHE)
    hashes = {path.as_posix(): sha256_file(root / path) for path in inputs}
    master = by_id(retained_rows(root / STANDARDIZED_MASTER_PATH))
    results = by_id(read_csv(root / inputs[1])[1])
    if master.keys() != results.keys():
        raise ValueError("Magnetization and QC IDs differ")
    discrepancies, rounding_counts, rounding_maximum = audit_sources(root, master, hashes)
    cache_data = json.loads((root / MP_CACHE).read_text(encoding="utf-8"))
    cache = [phase for phases in cache_data.values() for phase in phases]
    inventory, inconsistent_energy_ids = system_inventory(master, results, cache)
    write_stage_csv_atomic(output / "reference_system_inventory.csv", inventory, list(inventory[0]))

    cohorts = {}
    for cohort in STANDARDIZED_COHORTS:
        cohort_rows = [row for row in master.values() if row["analysis_cohort"] == cohort.key]
        derived = [results[row["structure_id"]] for row in cohort_rows]
        cohorts[cohort.key] = {
            "qc": len(cohort_rows),
            "chgnet_status": dict(Counter(row["energy_status"] for row in cohort_rows)),
            "magnetization_status": dict(Counter(row["calculation_status"] for row in derived)),
            "negative_predictions": sum(
                float(row["predicted_cell_moment_muB"]) < 0
                for row in derived if row["calculation_status"] == "ok"
            ),
        }
    summary = {
        "pymatgen_version": version("pymatgen"),
        "input_sha256": hashes,
        "cohorts": cohorts,
        "geometry": geometry_audit(master, results),
        "snapshot_discrepancies": discrepancies,
        "stage_serialization_rounding": {"counts": rounding_counts, "max_abs_delta": rounding_maximum},
        "chgnet_model_metadata": sorted({
            (row["energy_backend"], row["energy_model_name"], row["energy_energy_unit"], row["energy_details"])
            for row in master.values() if row["energy_status"] == "ok"
        }),
        "dxmag_model_metadata": sorted({
            (row["magnetism_backend"], row["magnetism_model_name"], row["magnetism_moment_unit"],
             row["magnetism_moment_normalization"], row["magnetism_details"])
            for row in master.values() if row["magnetism_status"] == "ok"
        }),
        "chgnet_non_ok": {
            uid: row["energy_error_message"] for uid, row in master.items() if row["energy_status"] != "ok"
        },
        "inconsistent_chgnet_cell_energy_ids": inconsistent_energy_ids,
        "candidate_rows_by_element_count": dict(sum_counts(inventory, "candidate_rows")),
        "candidate_systems_by_element_count": dict(Counter(
            row["n_elements"] for row in inventory if row["candidate_rows"]
        )),
        "required_systems_by_element_count": dict(Counter(row["n_elements"] for row in inventory)),
        "mp_formula_cache": {
            "formula_keys": len(cache_data),
            "nonempty_formula_keys": sum(map(bool, cache_data.values())),
            "records": len(cache),
            "unique_material_ids": len({phase["material_id"] for phase in cache}),
            "fields": sorted({field for phase in cache for field in phase}),
            "required_systems_with_lattice_metadata": sum(
                row["local_mp_lattice_metadata_records"] > 0 for row in inventory
            ),
            "candidate_systems_with_lattice_metadata": sum(
                row["local_mp_lattice_metadata_records"] > 0 and row["candidate_rows"] > 0 for row in inventory
            ),
            "elemental_systems_with_lattice_metadata": sum(
                row["local_mp_lattice_metadata_records"] > 0 and row["n_elements"] == 1 for row in inventory
            ),
            "database_version": None,
        },
    }
    (output / "reference_audit.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sum_counts(inventory, key):
    counts = Counter()
    for row in inventory:
        counts[row["n_elements"]] += row[key]
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    run(parser.parse_args().repo_root)

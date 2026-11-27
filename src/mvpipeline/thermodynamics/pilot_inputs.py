"""Freeze the stratified pilot before any reference requests or inference."""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict

from mvpipeline.enrichment.standardized import STANDARDIZED_MASTER_PATH, read_csv
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR, OUTPUT_NAME

from .references import subsystems

SEED = 1984
MANIFEST = "pilot_candidates.csv"
FAMILIES = {
    "3d": set("Sc Ti V Cr Mn Fe Co Ni Cu Zn".split()),
    "4d5d": set("Y Zr Nb Mo Tc Ru Rh Pd Ag Cd Hf Ta W Re Os Ir Pt Au Hg".split()),
    "4f": set("La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu".split()),
}


def family(system):
    elements = set(system.split("-"))
    return "+".join(key for key, members in FAMILIES.items() if elements & members) or "none"


def select(candidates, discrepancies, *, seed=SEED, per_cohort=15):
    candidates = sorted(candidates, key=lambda row: row["structure_id"])
    generator = random.Random(seed)
    generator.shuffle(candidates)
    cohorts = defaultdict(list)
    for row in candidates:
        cohorts[row["analysis_cohort"]].append(row)
    rows = []
    selected = set()
    for cohort in sorted(cohorts):
        pool = [row for row in cohorts[cohort] if row["chgnet_status"] == "ok"]
        by_order, by_family = Counter(), Counter()
        for _ in range(min(per_cohort, len(pool))):
            def priority(row):
                order_count = by_order[min(row["n_elements"], 4)]
                family_count = by_family[row["magnetic_element_family"]]
                return order_count + family_count, order_count, family_count

            row = min(pool, key=priority)
            pool.remove(row)
            by_order[min(row["n_elements"], 4)] += 1
            by_family[row["magnetic_element_family"]] += 1
            selected.add(row["structure_id"])
            rows.append(dict(row, pilot_subset="main", diagnostic_reason="", pilot_seed=seed))
    outside = [row for row in candidates if row["structure_id"] not in selected]
    failures = [row for row in outside if row["chgnet_status"] != "ok"]
    complex_cases = sorted(
        (row for row in outside if row["chgnet_status"] == "ok"),
        key=lambda row: -row["n_elements"],
    )[:4]
    discrepancy_cases = [row for row in outside if row["structure_id"] in discrepancies][:6]
    diagnostic = defaultdict(list)
    for reason, group in (
        ("chgnet_failure", failures), ("high_complexity", complex_cases),
        ("metadata_stoichiometry_mismatch", discrepancy_cases),
    ):
        for row in group:
            diagnostic[row["structure_id"]].append(reason)
    for row in outside:
        if row["structure_id"] in diagnostic:
            rows.append(dict(row, pilot_subset="diagnostic",
                             diagnostic_reason=";".join(diagnostic[row["structure_id"]]), pilot_seed=seed))
    return rows


def build_manifest(root):
    output = root / OUTPUT_DIR
    if (output / MANIFEST).exists():
        return read_csv(output / MANIFEST)[1]
    raw = {row["structure_id"]: row for row in read_csv(root / STANDARDIZED_MASTER_PATH)[1]}
    audit = json.loads((output / "reference_audit.json").read_text(encoding="utf-8"))
    candidates = []
    for derived in read_csv(output / OUTPUT_NAME)[1]:
        uid = derived["structure_id"]
        system = derived["chemical_system"]
        if not system:
            raise ValueError(f"Missing pilot composition for {uid}")
        source = raw[uid]
        candidates.append({
            **{key: derived[key] for key in (
                "structure_id", "analysis_cohort", "analysis_family", "analysis_state",
                "cif_path", "cif_sha256", "cell_composition", "chemical_system", "geometry",
            )},
            "n_elements": len(system.split("-")), "magnetic_element_family": family(system),
            "chgnet_status": source["energy_status"],
            "chgnet_energy_total_eV": source["energy_total_energy_eV"],
            "chgnet_energy_eV_per_atom": source["energy_total_energy_eV_per_atom"],
            "chgnet_error": source["energy_error_message"],
        })
    rows = select(candidates, set(audit["geometry"]["stoichiometry_mismatch_ids"]))
    write_stage_csv_atomic(output / MANIFEST, rows, list(rows[0]))
    return rows


def inventory(rows):
    main = {row["chemical_system"] for row in rows if row["pilot_subset"] == "main"}
    all_systems = {row["chemical_system"] for row in rows}
    required = set().union(*(subsystems(system) for system in all_systems))
    return main, all_systems, required

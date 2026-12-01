"""Join frozen release properties and match only strict candidates against local MP."""

import argparse
from collections import defaultdict
from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
from pymatgen.analysis.structure_matcher import ElementComparator, StructureMatcher
from pymatgen.core import Composition, Structure

from mvpipeline.enrichment.standardized import sha256_file
from mvpipeline.magnetism.physical import BOHR_MAGNETON_A_M2, VACUUM_PERMEABILITY_H_PER_M
from mvpipeline.magnetism.physical_batch import sample_cif_path
from mvpipeline.pipeline.enrichment_annotations import default_structure_loader

BASE = Path("reproduced/physical_evaluation")
RELEASE = BASE / "publication_release"
OUT = RELEASE / "candidate_characterization"
PHYSICAL = RELEASE / "physical_properties_release.csv"
QC = RELEASE / "corrected_population_manifest.csv"
CHEM = RELEASE / "composition_publication_dataset.csv"
MAG = RELEASE / "magnetization_supplement/magnetization_candidates.csv"
PERIODIC = BASE / "publication_integration_review/periodic_distances_all_qc.csv"
PLAUSIBLE = BASE / "publication_polish/physical_plausibility_candidates.csv"
CONTROL = BASE / "publication_polish/physical_plausibility_reference_geometry.csv"
MP = BASE / "stage3/full_reference_cache.sqlite"
MP_MANIFEST = MP.with_name("full_reference_manifest.json")
MP_SYMMETRY = Path("tables/mp_reference_for_benchmark.cache.json")
OLD_STRICT = BASE / "publication_typography/strict_qualified_candidates.csv"
ID = "structure_id"
HASH = "cif_sha256"
FORMULA = "corrected_reduced_formula"
SG = "space_group_number"
POL = "predicted_magnetic_polarization_T"
MOMENT = "magnetism_predicted_moment_value"
PROTOCOL = "StructureMatcher ltol=0.2 stol=0.3 angle_tol=5 primitive_cell=true attempt_supercell=false ElementComparator exact composition prefilter symmetric; scale=true and scale=false"
VOLUME_RATIO = .85  # Middle Fe/Co diagnostic from the existing 0.75/0.85/0.95 sensitivity grid.
STATUS = "known_reference_match_status"


def read(path, columns=None):
    return pd.read_csv(path, dtype=str, keep_default_na=False, usecols=columns)


def keyed_join(left, right, *, require_all=True):
    """Keep row order and fail on duplicate IDs, missing identities or conflicting CIF hashes."""
    for frame in (left, right):
        if frame[ID].eq("").any() or not frame[ID].is_unique:
            raise ValueError("Canonical structure IDs must be nonempty and unique")
    keys = [ID]
    if HASH in left and HASH in right:
        expected = left.set_index(ID)[HASH]
        observed = right.set_index(ID)[HASH].reindex(expected.index)
        if (observed.notna() & observed.ne(expected)).any():
            raise ValueError("CIF SHA-256 disagrees for a shared canonical ID")
        keys.append(HASH)
    if require_all and not left[ID].isin(right[ID]).all():
        raise ValueError("Required canonical IDs missing")
    return left.merge(right, on=keys, how="left", sort=False, validate="one_to_one")


def numeric(series):
    return pd.to_numeric(series.replace("", np.nan), errors="raise")


def nullable_flag(values, assessed):
    return values.astype("boolean").where(assessed, pd.NA)


def qualify(data):
    complete = data.mode_b_calculation_status.eq("ok") & data.mode_b_reference_coverage.eq("complete")
    e = numeric(data.mode_b_screening_hull_distance_eV_per_atom)
    j = numeric(data[POL])
    return complete, complete & e.le(.100) & j.ge(.5), complete & e.le(.025) & j.gt(1.5)


def load_master():
    frozen = read(PHYSICAL)
    keep = [c for c in frozen if not c.endswith(("_magnitude", "_clip_at_zero")) and c != "signed_negative"]
    master = frozen[keep].copy()
    qc = read(QC, [ID, HASH, "release_qc_status", "minimum_distance_reject_A"])
    qc = qc.loc[qc.release_qc_status.eq("validated")]
    assert set(master[ID]) == set(qc[ID]) and len(master) == 12280
    master = keyed_join(master, qc)
    master = keyed_join(master, read(CHEM, [ID, HASH, "formula_reduced_recomputed",
                                                "formula_reduced_original", "space_group_number_recomputed"]))
    master = master.rename(columns={"formula_reduced_recomputed": FORMULA, "space_group_number_recomputed": SG})
    sg = numeric(master[SG])
    assert sg.between(1, 230).all() and sg.mod(1).eq(0).all()
    master[SG] = sg.astype(int)
    master["original_formula"] = master.original_metadata_formula_reduced.mask(
        master.original_metadata_formula_reduced.eq(""), master.formula_reduced_original)
    master["composition_provenance"] = "parsed CIF site occupancies; original generator metadata retained"
    master = keyed_join(master, read(MAG, [ID, HASH, "atoms_per_cell", "volume_per_atom_A3", "volume_per_formula_unit_A3"]))
    master = keyed_join(master, read(PERIODIC, [ID, HASH, "n_sites", "limiting_self_image",
                                                 "periodic_min_distance_A", "periodic_reject"]))
    audits = read(PLAUSIBLE, [ID, HASH, "dxmag_risk_level", "atomic_volume_ratio_to_same_element_MP",
                             "cif_parsed_mass_density_g_cm3", "cif_parsed_moment_muB_per_atom"])
    master = keyed_join(master, audits, require_all=False)
    master["nearest_self_image_distance_A"] = master.periodic_min_distance_A.where(master.limiting_self_image.eq("True"))
    master["nearest_self_image_assessment"] = np.where(master.limiting_self_image.eq("True"),
                                                       "limiting_contact", "not_reported_by_audit")
    master["periodic_distance_violation"] = master.periodic_reject.eq("True")
    master["periodic_qc_status"] = np.where(master.periodic_distance_violation, "violation", "pass")
    master["composition_metadata_discrepancy"] = master.composition_discrepancy.eq("True")
    master["signed_dxmag_prediction_status"] = master.magnetism_status
    z, v, atoms, cell, m, j = (numeric(master[c]) for c in ("formula_units_per_cell", "unit_cell_volume_A3",
        "atoms_per_cell", "predicted_cell_moment_muB", "predicted_volumetric_magnetization_A_m", POL))
    np.testing.assert_allclose(cell, numeric(master[MOMENT]) * z, rtol=1e-10)
    np.testing.assert_allclose(m, cell * BOHR_MAGNETON_A_M2 / (v * 1e-30), rtol=1e-10)
    np.testing.assert_allclose(j, m * VACUUM_PERMEABILITY_H_PER_M, rtol=1e-10)
    np.testing.assert_allclose(numeric(master.volume_per_atom_A3), v / atoms, rtol=1e-10)
    np.testing.assert_allclose(numeric(master.volume_per_formula_unit_A3), v / z, rtol=1e-10)
    np.testing.assert_allclose(numeric(master.predicted_volumetric_magnetization_kA_m), m / 1000, rtol=1e-10)
    np.testing.assert_allclose(numeric(master.predicted_mass_magnetization_A_m2_kg),
                              cell * BOHR_MAGNETON_A_M2 / numeric(master.unit_cell_mass_kg), rtol=1e-10)
    master["density_g_cm3"] = numeric(master.unit_cell_mass_kg) / v * 1e27
    master["predicted_moment_muB_per_atom"] = cell / atoms
    for label, saved in (("density_g_cm3", "cif_parsed_mass_density_g_cm3"),
                         ("predicted_moment_muB_per_atom", "cif_parsed_moment_muB_per_atom")):
        assessed = master[saved].notna() & master[saved].ne("")
        np.testing.assert_allclose(master.loc[assessed, label], numeric(master.loc[assessed, saved]), rtol=1e-10)
    for n in (3, 5, 10):
        master[f"polarization_above_{n}T"] = j.gt(n)
    master["negative_dxmag_prediction"] = numeric(master[MOMENT]).lt(0)
    master["elemental_material"] = numeric(master.n_elements).eq(1)
    for element in ("Fe", "Co"):
        master[f"elemental_{element}"] = master.elemental_material & master.chemical_system.eq(element)
    controls = read(CONTROL).set_index("element")
    assert controls.index.is_unique
    same_element = master.chemical_system.where(master.elemental_material)
    master["volume_control_mp_id"] = same_element.map(controls.reference_id)
    reference_volume = numeric(same_element.map(controls.reference_atomic_volume_A3))
    master["volume_ratio_to_same_element_mp"] = numeric(master.volume_per_atom_A3) / reference_volume
    known = master.volume_ratio_to_same_element_mp.notna()
    master["unusually_small_volume"] = np.where(known,
        np.where(master.volume_ratio_to_same_element_mp.lt(VOLUME_RATIO), "flagged", "not_flagged"), "not_assessed")
    for mode in ("a", "b"):
        prefix = f"mode_{mode}_"
        signed = numeric(master[prefix + "signed_hull_distance_eV_per_atom"])
        screen = numeric(master[prefix + "screening_hull_distance_eV_per_atom"])
        np.testing.assert_allclose(signed.clip(lower=0), screen, rtol=1e-10, equal_nan=True)
        master[prefix + "negative_signed_hull_distance"] = nullable_flag(signed.lt(0), signed.notna())
        master[prefix + "approximate_hull"] = master[prefix + "calculation_status"].eq("approximate")
        status = master[prefix + "calculation_status"]
        master[prefix + "missing_reference_reason"] = np.select(
            [status.eq("missing_elemental_reference"), status.eq("approximate")],
            [master[prefix + "missing_elemental_references"], "incomplete reference pool"], default="")
    master["negative_signed_hull_distance"] = master.mode_b_negative_signed_hull_distance
    master["incomplete_reference_pool"] = master.mode_b_reference_coverage.ne("complete")
    master["physical_plausibility_assessment_status"] = np.select(
        [master.periodic_distance_violation, master.polarization_above_3T | master.negative_dxmag_prediction
         | master.unusually_small_volume.eq("flagged")],
        ["structural_qc_violation", "diagnostic_flag"], default="screened_without_independent_physical_validation")
    complete, primary, strict = qualify(master)
    master["complete_mode_b"], master["primary_qualified"], master["strict_qualified"] = complete, primary, strict
    assert not master.periodic_distance_violation.any()
    assert set(master.loc[strict, ID]) == set(read(OLD_STRICT, [ID])[ID])
    return master, frozen


@lru_cache(maxsize=None)
def formula_key(formula):
    fractions = Composition(formula).element_composition.fractional_composition.get_el_amt_dict()
    return tuple(sorted((el, round(float(value), 9)) for el, value in fractions.items()))


def structure_key(structure):
    counts = defaultdict(float)
    for site in structure["sites"]:
        for specie in site["species"]:
            counts[specie["element"]] += float(specie["occu"])
    total = sum(counts.values())
    return tuple(sorted((el, round(value / total, 9)) for el, value in counts.items()))


def reference_index(master):
    manifest = json.loads(MP_MANIFEST.read_bytes())
    version = manifest["database_version"]
    exact = defaultdict(set)
    geometries = defaultdict(list)
    strict_keys = {formula_key(x) for x in master.loc[master.strict_qualified, FORMULA]}
    with closing(sqlite3.connect(MP.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        systems = dict(db.execute("SELECT system, documents FROM systems WHERE version=?", (version,)))
        assert len(systems) == manifest["completed_systems"]
        query = ("SELECT system, material_id, entry_id, payload FROM entries WHERE version=? "
                 "ORDER BY system, material_id, entry_id")
        for system, material, entry, raw in db.execute(query, (version,)):
            payload = json.loads(raw)
            if payload.get("mp_deprecated") is True or not payload.get("structure"):
                continue
            structure = payload["structure"]
            key = structure_key(structure)
            exact[key].add(material)
            if key in strict_keys:
                geometries[key].append((material, entry, Structure.from_dict(structure)))
    symmetry = defaultdict(list)
    for records in json.loads(MP_SYMMETRY.read_bytes()).values():
        for record in records:
            if record.get("spacegroup"):
                symmetry[formula_key(record["mp_formula_pretty"])].append(record)
    return version, systems, exact, geometries, symmetry


def reference_status(matched, errors, covered):
    if matched:
        return "known_reference_match"
    if errors:
        return "matching_failed"
    return "no_match_in_available_reference_pool" if covered else "incomplete_reference_coverage"


def annotate_novelty(master):
    version, systems, exact, geometries, symmetry = reference_index(master)
    matchers = {scale: StructureMatcher(ltol=.2, stol=.3, angle_tol=5, primitive_cell=True,
        scale=scale, attempt_supercell=False, comparator=ElementComparator()) for scale in (True, False)}
    records, pairs = [], []
    checked = 0
    for row in master.itertuples(index=False):
        key = formula_key(row.corrected_reduced_formula)
        system = "-".join(el for el, _ in key)
        covered = system in systems
        mp_ids = exact[key]
        sg = symmetry.get(key, [])
        same_sg = {r["material_id"] for r in sg if r["spacegroup"] == int(row.space_group_number)}
        result = {ID: row.structure_id, "mp_reference_dataset_version": version,
            "mp_reference_system_indexed": covered,
            "mp_exact_reduced_formula_match": bool(mp_ids) if covered or mp_ids else pd.NA,
            "mp_composition_novelty": not bool(mp_ids) if covered or mp_ids else pd.NA,
            "mp_exact_formula_material_ids": json.dumps(sorted(mp_ids)),
            "mp_formula_space_group_novelty": not bool(same_sg) if sg else pd.NA,
            "mp_formula_space_group_material_ids": json.dumps(sorted(same_sg)),
            "mp_formula_space_group_assessment_status": "local_metadata_pool_only" if sg else "not_assessed",
            "mp_formula_space_group_reference": "benchmark MP symmetry metadata, release version not recorded",
            STATUS: "not_assessed", "structural_novelty_in_available_mp_pool": pd.NA,
            "known_reference_match_without_scaling": pd.NA, "matched_mp_material_ids": "",
            "matched_mp_material_ids_without_scaling": "", "matching_protocol": "", "reference_match_errors": ""}
        if row.strict_qualified:
            checked += 1
            matched, unscaled, errors = set(), set(), []
            refs = geometries[key]
            try:
                cif = sample_cif_path(row.cif_path)
                if sha256_file(cif) != row.cif_sha256:
                    raise ValueError("Candidate CIF hash differs from release")
                candidate = default_structure_loader(str(cif))
                if formula_key(candidate.composition.formula) != key:
                    raise ValueError("Candidate CIF composition differs from the release formula")
            except (OSError, ValueError, RuntimeError) as err:
                errors.append(str(err))
            else:
                for material, entry, ref in refs:
                    try:
                        scaled = matchers[True].fit(candidate, ref, symmetric=True)
                        fixed = matchers[False].fit(candidate, ref, symmetric=True)
                        if scaled:
                            matched.add(material)
                        if fixed:
                            unscaled.add(material)
                        error = ""
                    except (ValueError, RuntimeError, np.linalg.LinAlgError) as err:
                        scaled = fixed = pd.NA
                        error = str(err)
                        errors.append(f"{entry}: {error}")
                    pairs.append({ID: row.structure_id, "mp_material_id": material, "mp_entry_id": entry,
                                  "match_scale_true": scaled, "match_scale_false": fixed, "error": error})
            all_geometry = bool(refs) and {material for material, _, _ in refs} == mp_ids
            status = reference_status(matched or unscaled, errors, covered and all_geometry)
            result.update({STATUS: status, "structural_novelty_in_available_mp_pool":
                False if status == "known_reference_match" else True if status == "no_match_in_available_reference_pool" else pd.NA,
                "known_reference_match_without_scaling": True if unscaled else False if all_geometry and not errors else pd.NA,
                "matched_mp_material_ids": json.dumps(sorted(matched | unscaled)),
                "matched_mp_material_ids_without_scaling": json.dumps(sorted(unscaled)),
                "matching_protocol": PROTOCOL, "reference_match_errors": json.dumps(errors),
                "exact_formula_reference_geometries": len(refs)})
            if checked % 10 == 0:
                print(f"Strict reference matching: {checked} candidates completed", flush=True)
        result["novelty_assessment_status"] = result[STATUS]
        records.append(result)
    return keyed_join(master, pd.DataFrame(records)), pairs


def composition_summary(strict, diagnostic):
    rows = []
    for label, pool in (("strict", strict), ("diagnostic_le3T", diagnostic)):
        for formula, subset in [("ALL", pool), *pool.groupby(FORMULA, sort=True)]:
            counts = subset[STATUS].value_counts()
            elements = numeric(subset.n_elements)
            matched = int(counts.get("known_reference_match", 0))
            unmatched = int(counts.get("no_match_in_available_reference_pool", 0))
            rows.append({"population": label, FORMULA: formula, "n": len(subset), "elemental": int(elements.eq(1).sum()),
                         "binary": int(elements.eq(2).sum()), "multicomponent": int(elements.ge(3).sum()),
                         "distinct_formulas": subset[FORMULA].nunique(),
                         "distinct_compositions": subset[FORMULA].map(formula_key).nunique(),
                         "distinct_formula_space_group_pairs": len(subset[[FORMULA, SG]].drop_duplicates()),
                         "known_reference_matches": matched, "no_match_in_available_reference_pool": unmatched,
                         "unresolved": len(subset)-matched-unmatched,
                         "known_reference_matches_without_scaling": int(subset.known_reference_match_without_scaling.eq(True).sum()),
                         "diagnostic_physical_flags": int(subset.physical_plausibility_assessment_status.eq("diagnostic_flag").sum())})
    return pd.DataFrame(rows)


def write(frame, output, name):
    frame.to_csv(output / f"{name}.csv", index=False, lineterminator="\n", na_rep="")


def property_inventory():
    rows = []
    def add(fields, status, sources, population, key=ID, action="Reuse archived values"):
        for field in fields.split("|"):
            rows.append({"property": field, "status": status, "source": "; ".join(p.as_posix() for p in sources),
                         "source_population": population, "join_key": key, "additional_work": action})

    add("structure_id|generator|cohort|original_formula|original_composition_metadata|CIF path and hash",
        "available", [PHYSICAL, CHEM], "12,280 corrected QC structures")
    add("corrected_reduced_formula|composition_provenance|space_group_number|CrystalFormer Base correction",
        "available", [CHEM], "12,280; 1,083 CrystalFormer Base")
    add("release_qc_status", "available", [QC], "12,281 historical QC IDs; one rejected")
    add("atoms_per_cell|formula_units_per_cell|unit_cell_volume|volume_per_atom|volume_per_formula_unit",
        "available", [MAG, PHYSICAL], "12,280")
    add("minimum_periodic_interatomic_distance|periodic_qc_status", "available", [PERIODIC], "12,281")
    add("nearest_self_image_distance (limiting cases)", "available", [PERIODIC], "Cases where self image limits periodic contact")
    add("nearest_self_image_distance (other structures)", "unavailable", [PERIODIC], "Nonlimiting self images",
        action="Audit saved the limiting contact only; leave blank")
    add("density|moment_per_atom (full QC coverage)", "derived_from_existing_data", [PHYSICAL, MAG, PLAUSIBLE],
        "12,280; independent saved values for audited outliers", action="Density from saved mass/volume; moment per atom from saved cell moment/atom count")
    add("DXMag moment per formula unit|DXMag moment per cell|volumetric magnetization A/m|volumetric magnetization kA/m|mass magnetization|polarization|signed DXMag prediction status",
        "available", [PHYSICAL, MAG], "12,280")
    add("CHGNet candidate energy|Mode A signed hull|Mode B signed hull|Mode A screening hull|Mode B screening hull|reference completeness|LP decomposition products|LP coefficients|LP reference phase IDs|missing-reference reason|approximate-hull status",
        "available", [PHYSICAL, BASE / "stage4/physical_properties_full.csv"],
        "12,280 rows; modeled LP fields only where stored; Mode B 11,210 complete plus 927 approximate",
        action="Preserve stored values and calculation status; genuinely absent values remain blank")
    add("polarization above 3 T|polarization above 5 T|polarization above 10 T|negative DXMag|negative signed hull|elemental Fe|elemental Co|elemental material|periodic distance violation|metadata discrepancy|incomplete reference pool|physical plausibility assessment",
        "derived_from_existing_data", [PHYSICAL, PERIODIC, PLAUSIBLE], "12,280",
        action="Derive scoped flags from saved results; unknown hull sign stays blank")
    add("unusually_small_volume", "derived_from_existing_data", [CONTROL, MAG, PLAUSIBLE],
        "Elemental Fe/Co controls only", action="Same-element atomic volume ratio <0.85; other rows not_assessed")
    add("composition novelty relative to MP|exact reduced formula match",
        "derived_from_existing_data", [MP, MP_MANIFEST, CHEM], "12,280 candidates × archived MP composition index",
        key="canonical structure ID and normalized exact stoichiometry", action="Index existing snapshot compositions only")
    add("formula–space-group novelty", "derived_from_existing_data", [MP_SYMMETRY, CHEM],
        "Candidates with exact formulas in archived local MP symmetry metadata",
        key="canonical structure ID and exact reduced composition/space group",
        action="Lookup saved symmetry labels; unknown if formula has no evaluable metadata")
    add("structural novelty within available MP|known-reference match|matched MP material IDs|reference match status|matching protocol",
        "newly_calculated", [MP, QC], "Strict qualified candidates only", key="canonical structure ID and exact normalized stoichiometry",
        action="Match saved candidate CIFs to exact-composition MP geometries, with and without lattice scaling")
    add("structural novelty for non-strict QC candidates", "unavailable", [MP, QC], "Non-strict QC candidates",
        action="No prior per-ID structural match; not_assessed")
    add("absolute structural novelty|experimental magnetic or thermodynamic validation", "unavailable", [],
        "All candidates", key="", action="Local snapshots and model predictions cannot establish these claims")
    return pd.DataFrame(rows)


def main(output):
    inputs = [PHYSICAL, QC, CHEM, MAG, PERIODIC, PLAUSIBLE, CONTROL, MP, MP_MANIFEST, MP_SYMMETRY, OLD_STRICT]
    before = {path: sha256_file(path) for path in inputs}
    output.mkdir(parents=True, exist_ok=True)
    write(property_inventory(), output, "candidate_property_inventory")
    print("Joining audited candidate data", flush=True)
    master, frozen = load_master()
    for row in master.loc[master.strict_qualified, ["cif_path", HASH]].itertuples(index=False):
        path = sample_cif_path(row.cif_path)
        if sha256_file(path) != row.cif_sha256:
            raise ValueError(f"Strict candidate differs from the release hash: {path}")
        before[path] = row.cif_sha256
    print("Indexing saved MP compositions and matching strict candidates", flush=True)
    master, pairs = annotate_novelty(master)
    physical_cols = list(frozen.columns.intersection(master.columns))
    pd.testing.assert_frame_equal(master[physical_cols], frozen[physical_cols])
    strict = master.loc[master.strict_qualified]
    diagnostic = strict.loc[~strict.polarization_above_3T]
    primary = master.loc[master.primary_qualified]
    summary = composition_summary(strict, diagnostic)
    for name, frame in (("physical_candidate_master", master), ("strict_qualified_candidates", strict),
        ("primary_qualified_candidates", primary), ("strict_qualified_candidates_diagnostic_le3T", diagnostic),
        ("strict_candidate_composition_summary", summary), ("strict_candidate_reference_pair_evidence", pd.DataFrame(pairs)),
        ("strict_candidate_reference_matches", strict[[ID, FORMULA, SG, STATUS, "mp_reference_dataset_version",
            "exact_formula_reference_geometries", "matched_mp_material_ids", "matched_mp_material_ids_without_scaling",
            "known_reference_match_without_scaling", "matching_protocol", "reference_match_errors"]])):
        write(frame, output, name)
    integrity = [{"input": str(p), "before_sha256": h, "after_sha256": sha256_file(p)} for p, h in before.items()]
    assert all(r["before_sha256"] == r["after_sha256"] for r in integrity)
    write(pd.DataFrame(integrity), output, "candidate_input_integrity")
    print(summary.loc[summary[FORMULA].eq("ALL")].to_string(index=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    main(parser.parse_args().output)

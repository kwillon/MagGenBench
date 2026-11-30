"""Trace signed paired hull patterns to frozen inputs and read-only checkpoints."""

from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import warnings

import numpy as np
import pandas as pd
from pymatgen.core import Composition

from mvpipeline.enrichment.standardized import sha256_file
from mvpipeline.pipeline.enrichment_annotations import default_structure_loader
from mvpipeline.thermodynamics.full_snapshot import geometry_sha256

BASE = Path("reproduced/physical_evaluation")
STAGE = BASE / "stage4"
OUT = BASE / "publication_redesign"
ID = "structure_id"
COHORT = "analysis_cohort"
MODES = ("a", "b")
ATOL = 1e-8  # eV/atom, same order as the Stage 4 full validation
SIGNED = "signed_hull_distance_eV_per_atom"
SCREEN = "screening_hull_distance_eV_per_atom"
REFERENCE = "reference_hull_energy_eV_per_atom"
ENERGY = "chgnet_energy_eV_per_atom"


def put(frame, name):
    frame.to_csv(OUT / f"{name}.csv", index=False, lineterminator="\n")


def source_join(rows):
    validation = json.loads((STAGE / "validation_report.json").read_bytes())
    if sha256_file(STAGE / "physical_properties_full.csv") != validation["combined_sha256"]:
        raise ValueError("Combined Stage 4 digest differs from the validated output")
    both = rows.copy()
    both.index = both[ID]
    signatures = {}
    for mode in MODES:
        path = STAGE / f"full_hull_mode_{mode}.csv"
        if sha256_file(path) != validation["cache_reuse"]["hull_csv_sha256"][path.name]:
            raise ValueError(f"Mode {mode} source SHA-256 differs from the cache replay")
        source = pd.read_csv(path, dtype=str, keep_default_na=False).set_index(ID)
        if not source.index.is_unique or set(source.index) != set(both.index):
            raise ValueError(f"Mode {mode} IDs are not a bijective match")
        source = source.reindex(both.index)
        for name in ("cif_sha256", COHORT, "cell_composition", "chemical_system", ENERGY):
            if not source[name].eq(both[name]).all():
                raise ValueError(f"Mode {mode} joined {name} incorrectly")
        for name in (SIGNED, SCREEN, REFERENCE, "reference_coverage", "calculation_status", "reference_entries"):
            if not source[name].eq(both[f"mode_{mode}_{name}"]).all():
                raise ValueError(f"Mode {mode} source does not match combined {name}")
        signatures[mode], = source.result_signature.unique()
    return signatures


def check_geometry(paired):
    fingerprints = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for row in paired.itertuples(index=False):
            path = Path(row.cif_path)
            if sha256_file(path) != row.cif_sha256:
                raise ValueError(f"Original CIF bytes differ for {row.structure_id}")
            structure = default_structure_loader(str(path))
            if structure.composition.element_composition.formula != row.cell_composition:
                raise ValueError(f"Parsed CIF composition differs for {row.structure_id}")
            fingerprints.append(geometry_sha256(structure.as_dict()))
    return fingerprints


def compare_checkpoints(paired, signatures):
    path = (STAGE / "full_hull_results.sqlite").resolve()
    counts = {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        for mode, signature in signatures.items():
            saved = {uid: json.loads(payload) for uid, payload in
                     db.execute("SELECT uid,payload FROM results WHERE signature=?", (signature,))}
            counts[mode] = len(saved)
            reference = paired[ID].map(lambda uid: saved[uid][REFERENCE])
            distance = paired[ID].map(lambda uid: saved[uid][SIGNED])
            if len(saved) != 12281 or not np.array_equal(reference, paired[f"mode_{mode}_{REFERENCE}"]) or not np.array_equal(
                distance, paired[f"mode_{mode}_{SIGNED}"]
            ):
                raise ValueError(f"Mode {mode} checkpoint and CSV differ")
    return counts


def band_groups(paired):
    a = paired.d_a_meV_per_atom
    b = paired.d_b_meV_per_atom
    # A fixed 25-meV marginal histogram identifies the peak near the hull.
    bins = np.arange(25, 201, 25)
    counts, _ = np.histogram(a, bins)
    peak = int(bins[np.argmax(counts)])
    near = a.ge(peak - 25) & a.lt(peak + 25)
    high = np.minimum(a, b).ge(1000) & (b - a).abs().le(.1 * np.minimum(a, b))
    return near, high, peak, counts


def group_stats(data, columns):
    return data.groupby(columns, sort=True).agg(
        n=(ID, "size"), median_a_meV_per_atom=("d_a_meV_per_atom", "median"),
        median_b_meV_per_atom=("d_b_meV_per_atom", "median"), median_delta_meV_per_atom=("delta_meV_per_atom", "median"),
        mean_candidate_energy_eV_per_atom=(ENERGY, "mean"),
        mean_mp_hull_eV_per_atom=(f"mode_a_{REFERENCE}", "mean"),
        mean_chgnet_hull_eV_per_atom=(f"mode_b_{REFERENCE}", "mean"),
    ).reset_index().sort_values([columns[0], "n"], ascending=[True, False], kind="stable")


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    raw = pd.read_csv(STAGE / "physical_properties_full.csv", dtype=str, keep_default_na=False)
    signatures = source_join(raw)
    mask = raw[[f"mode_{m}_calculation_status" for m in MODES]].eq("ok").all(axis=1)
    paired = raw.loc[mask].copy()
    if (len(raw), len(paired)) != (12281, 11211) or not raw[ID].is_unique or not raw.sample_uid.is_unique:
        raise ValueError("Unexpected Stage 4 population")
    if not paired[[f"mode_{m}_reference_coverage" for m in MODES]].eq("complete").all().all():
        raise ValueError("An incomplete reference pool entered the paired comparison")
    numbers = [ENERGY, "chgnet_energy_total_eV", *(f"mode_{m}_{key}" for m in MODES for key in (SIGNED, SCREEN, REFERENCE))]
    for col in numbers:
        paired[col] = paired[col].map(float)
    checkpoints = compare_checkpoints(paired, signatures)

    a, b = (paired[f"mode_{mode}_{SIGNED}"] for mode in MODES)
    h_a, h_b = (paired[f"mode_{mode}_{REFERENCE}"] for mode in MODES)
    e = paired[ENERGY]
    paired["d_a_meV_per_atom"], paired["d_b_meV_per_atom"] = 1000 * a, 1000 * b
    paired["delta_meV_per_atom"] = 1000 * (b - a)
    paired["residual_a_eV_per_atom"] = a - (e - h_a)
    paired["residual_b_eV_per_atom"] = b - (e - h_b)
    paired["residual_delta_eV_per_atom"] = (b - a) - (h_a - h_b)
    compositions = {name: Composition(name) for name in paired.cell_composition.unique()}
    paired["atom_count"] = paired.cell_composition.map(lambda name: compositions[name].num_atoms)
    paired["residual_total_eV"] = e * paired.atom_count - paired.chgnet_energy_total_eV
    residuals = ["residual_a_eV_per_atom", "residual_b_eV_per_atom", "residual_delta_eV_per_atom", "residual_total_eV"]
    for column in residuals:
        np.testing.assert_allclose(paired[column], 0, atol=ATOL, rtol=0)
    for mode in MODES:
        np.testing.assert_allclose(paired[f"mode_{mode}_{SIGNED}"].clip(lower=0),
                                   paired[f"mode_{mode}_{SCREEN}"], atol=ATOL, rtol=0)

    paired["fraction_key"] = paired.cell_composition.map(
        lambda name: json.dumps(sorted((el.symbol, round(compositions[name].get_atomic_fraction(el), 12))
                                       for el in compositions[name].elements))
    )
    pool_columns = [f"mode_{mode}_{key}" for mode in MODES for key in
                    ("reference_entries", "requested_subsystems", "retrieved_subsystems")]
    same = paired.groupby(["chemical_system", "fraction_key", *pool_columns])
    repeated = same.agg(n=(ID, "size"), distinct_candidate_energies=(ENERGY, "nunique"),
                        delta_min=("delta_meV_per_atom", "min"), delta_max=("delta_meV_per_atom", "max"),
                        h_a_min=(f"mode_a_{REFERENCE}", "min"), h_a_max=(f"mode_a_{REFERENCE}", "max"),
                        h_b_min=(f"mode_b_{REFERENCE}", "min"), h_b_max=(f"mode_b_{REFERENCE}", "max")).reset_index()
    repeated = repeated.loc[repeated.n.gt(1)].copy()
    repeated["delta_span_meV_per_atom"] = repeated.delta_max - repeated.delta_min
    for hull in ("h_a", "h_b"):
        np.testing.assert_allclose(repeated[f"{hull}_max"], repeated[f"{hull}_min"], atol=ATOL, rtol=0)
    np.testing.assert_allclose(repeated.delta_span_meV_per_atom, 0, atol=1000 * ATOL, rtol=0)
    put(repeated, "hull_composition_pool_repeats")

    paired["geometry_sha256"] = check_geometry(paired)
    near, high, peak, counts = band_groups(paired)
    identity_cols = [ID, COHORT, "generator", "cif_path", "cif_sha256", "geometry_sha256", "chemical_system",
                     "reduced_formula_from_cif", *numbers, "atom_count", *residuals, "fraction_key",
                     "d_a_meV_per_atom", "d_b_meV_per_atom", "delta_meV_per_atom",
                     *(f"mode_{mode}_reference_coverage" for mode in MODES)]
    put(paired[identity_cols], "hull_distance_identity_check")
    patterns = pd.concat([paired.loc[near].assign(pattern="near_A_modal_band"),
                          paired.loc[high].assign(pattern="high_aligned_band")])
    put(patterns[["pattern", *identity_cols]], "hull_pattern_candidates")
    put(group_stats(patterns, ["pattern", "generator", COHORT]), "hull_pattern_by_cohort")
    put(group_stats(patterns, ["pattern", "chemical_system", "fraction_key", "reduced_formula_from_cif"]),
        "hull_pattern_by_composition")
    frequency = []
    for mode in MODES:
        full = Counter(raw.loc[mask, f"mode_{mode}_{SIGNED}"])
        for digits in (None, 0, 1, 2, 3):
            values = full if digits is None else Counter(paired[f"d_{mode}_meV_per_atom"].round(digits))
            frequency.extend({"mode": mode, "representation": "raw_eV_per_atom" if digits is None else "rounded_meV_per_atom",
                              "decimal_places": digits, "value": value, "n": n} for value, n in values.items())
    put(pd.DataFrame(frequency), "hull_distance_frequencies")

    rounded_delta_fe = paired.loc[paired.chemical_system.eq("Fe"), "delta_meV_per_atom"].median()
    exact_repeats = {mode: sum(n - 1 for n in Counter(raw.loc[mask, f"mode_{mode}_{SIGNED}"]).values())
                     for mode in MODES}
    duplicate_cifs = int(paired.cif_sha256.duplicated().sum())
    duplicate_geometries = int(paired.geometry_sha256.duplicated().sum())
    varied = repeated.distinct_candidate_energies.gt(1)
    near_cohorts = patterns.loc[patterns.pattern.eq("near_A_modal_band"), COHORT]
    near_systems = patterns.loc[patterns.pattern.eq("near_A_modal_band"), "chemical_system"]
    lines = [
        "# Paired hull pattern audit", "",
        "Both modes were joined to the frozen Stage 4 table by exact one-to-one structure ID. All 11,211 rows "
        "in this audit have complete references in both modes. The paired scatter uses raw signed distances "
        "converted from eV/atom to meV/atom. The separate screening field equals max(0, signed).", "",
        "## Reconciliation", "",
        f"- Checked all {len(paired):,} identities using the stored shared candidate energy, both reference hull energies, "
        f"and the CHGNet cell total. Maximum absolute residuals in source units were "
        f"{', '.join(f'{col} = {paired[col].abs().max():.3g}' for col in residuals)}. Tolerance was {ATOL:g}.",
        f"- Duplicate IDs and sample UIDs are absent. Extra duplicate CIF byte hashes {duplicate_cifs} and extra "
        f"duplicate exact parsed input fingerprints {duplicate_geometries}. The geometry fingerprint checks the lattice, "
        "ordered fractional positions and species. This is an exact input check with no symmetry or tolerance-based matching.",
        f"- All paired numeric values match their read-only SQLite checkpoints. Checkpoints have {checkpoints['a']:,} "
        f"entries in A and {checkpoints['b']:,} in B under distinct mode signatures. A checkpoint key is (run signature, structure ID). "
        "The signature binds the snapshot, inventory, candidate sources, mode and energy protocol. The LP cache is "
        "scoped by chemical system and reuses only the same atomic-fraction tuple.", "",
        f"- The {len(repeated):,} repeated-composition fixed-pool groups contain {repeated.n.sum():,} rows. "
        f"Of them {varied.sum():,} groups use more than one candidate energy. B−A is invariant within the tolerance "
        f"(largest within-group range {repeated.delta_span_meV_per_atom.max():.3g} meV/atom). "
        f"For elemental Fe, B−A is {rounded_delta_fe:.3f} meV/atom across its polymorphs.", "",
        "## Near-vertical and diagonal structures", "",
        f"- The peak of the fixed 25-meV Mode A histogram from 25 to 200 meV/atom lies at [{peak}, {peak + 25}) "
        f"with {counts.max():,} rows. The peak and previous bin define the near-vertical region [{peak - 25}, {peak + 25}) "
        f"with {near.sum():,} rows. Mode B extends from {b[near].min()*1000:.2f} to {b[near].max()*1000:.2f} meV/atom. "
        f"The Mode A standard deviation is {a[near].std(ddof=0)*1000:.2f} meV/atom, versus "
        f"{paired.loc[near, 'delta_meV_per_atom'].std(ddof=0):.2f} for the reference offset.",
        f"- Dominant near-band systems are {', '.join(f'{key} ({n})' for key, n in near_systems.value_counts().head(4).items())}. "
        f"MatterGen contributes {near_cohorts.str.startswith('mattergen').sum():,} rows. "
        "The variations in reference offset at similar Mode A energies create the vertical density. "
        f"The complete signed columns have {exact_repeats['a']} extra exact repetitions in A and {exact_repeats['b']} in B. "
        "The clustering remains in a linear focus plot. The symlog transform makes the small positive A range narrower relative to B near zero.",
        f"- The high diagonal contains {high.sum():,} rows with both distances ≥1,000 meV/atom and "
        "|B−A| ≤10% of the smaller distance. The shared candidate energy contributes to both axes and cancels exactly "
        f"from their difference. Within this selected band the standard deviations of A and B−A are "
        f"{a[high].std(ddof=0)*1000:,.1f} and {paired.loc[high, 'delta_meV_per_atom'].std(ddof=0):.1f} meV/atom. "
        "Symlog further compresses their separation at large values.", "",
        "No evidence of a numerical sentinel, accidental clipping, many-to-many join, wrong energy units or stale "
        "mode checkpoint was found for these features. The origin of individual high model energies is outside this frozen-data audit. "
        "Both patterns remain in the exported figures and no scores were changed.", "",
        "See the accompanying identity, frequency, cohort, composition and candidate CSVs.",
    ]
    (OUT / "hull_pattern_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(paired):,} paired rows audited; near band {near.sum():,}; high band {high.sum():,}.")


if __name__ == "__main__":
    main()

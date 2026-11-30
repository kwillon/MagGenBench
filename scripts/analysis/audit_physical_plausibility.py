"""Audit plausibility of the frozen high-polarization candidates without rescoring them."""

from __future__ import annotations

import argparse
import json
import sqlite3
import warnings
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd
from pymatgen.core import Structure

from mvpipeline.enrichment.standardized import sha256_file
from mvpipeline.pipeline.enrichment_annotations import default_structure_loader
from mvpipeline.thermodynamics.stage4_statistics import (
    BITOL, JOINT_THRESHOLDS, POLARIZATION_THRESHOLDS, VARIANTS,
)
from mvpipeline.utils.config import load_config


PHYSICAL = Path("reproduced/physical_evaluation")
OUT = PHYSICAL / "publication_polish"
STAGE = PHYSICAL / "stage4/physical_properties_full.csv"
FROZEN_GRID = PHYSICAL / "stage4/joint_candidate_yield.csv"
OUTLIERS = PHYSICAL / "publication_redesign/magnetization_outliers.csv"
CONTROLS = PHYSICAL / "publication_redesign/magnetization_reference_controls.csv"
BUDGETS = PHYSICAL / "final_validation/generation_budget_verified.csv"
J = "predicted_magnetic_polarization_T"
ID = "structure_id"
FAMILY = "analysis_family"
COHORT = "analysis_cohort"
MODES = ("a", "b")
ELEMENTS = ("Fe", "Co")
CUTS = (3, 5, 10)
VOLUME_RATIOS = (.75, .85, .95)


def distance(mode, kind):
    return f"mode_{mode}_{kind}_hull_distance_eV_per_atom"


def complete(rows, mode):
    return rows[f"mode_{mode}_calculation_status"].eq("ok")


def unique_index(frame, field):
    indexed = frame.set_index(field)
    if indexed.index.hasnans or not indexed.index.is_unique:
        raise ValueError(f"Missing or duplicate {field}")
    return indexed


def periodic_minimum(structure):
    # The shortest basis vector is an upper bound because a site meets its own
    # periodic image at that distance. Include nonzero images of the same site.
    i, j, offsets, distances = structure.get_neighbor_list(r=min(structure.lattice.abc) + 1e-7, exclude_self=False)
    keep = (i != j) | np.any(offsets != 0, axis=1)
    candidates = distances[keep]
    if not candidates.size or not np.isfinite(candidates).all():
        raise ValueError("No finite periodic interatomic distance")
    minimum = float(candidates.min())
    self_image_limits = np.any((i[keep] == j[keep]) & np.isclose(candidates, minimum, rtol=0, atol=1e-10))
    return minimum, bool(self_image_limits)


def reference_geometry(root):
    controls = unique_index(pd.read_csv(root / CONTROLS), "formula_unit")
    results = []
    for element in ELEMENTS:
        control = controls.loc[element]
        uri = (root / control.source_path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            record, = db.execute(
                "SELECT payload FROM entries WHERE version = ? AND system = ? AND material_id = ?",
                (control.source_version, element, control.reference_id),
            ).fetchall()
        payload = json.loads(record[0])
        if payload["structure_sha256"] != control.source_structure_sha256:
            raise ValueError(f"Frozen reference identity changed for {element}")
        structure = Structure.from_dict(payload["structure"])
        atomic_volume = float(control.unit_cell_volume_A3 / control.formula_units_per_cell)
        if not np.isclose(structure.volume / len(structure), atomic_volume, rtol=1e-10, atol=0):
            raise ValueError(f"Frozen reference volume changed for {element}")
        results.append({
            "element": element, "reference_id": control.reference_id, "reference_phase": control.phase,
            "reference_atomic_volume_A3": atomic_volume,
            "reference_mass_density_g_cm3": float(structure.density),
            "reference_periodic_min_distance_A": periodic_minimum(structure)[0],
        })
    return pd.DataFrame(results).set_index("element")


def profile_outliers(root, rows, references):
    source = unique_index(pd.read_csv(root / OUTLIERS), ID)
    expected = unique_index(rows.loc[rows[J].gt(CUTS[0])], ID)
    if set(source.index) != set(expected.index):
        raise ValueError("Prior outlier IDs differ from the full QC population at J > 3 T")
    expected = expected.loc[source.index]
    keys = (COHORT, FAMILY, "cif_sha256", "reduced_formula_from_cif",
            *(f"mode_{mode}_calculation_status" for mode in MODES))
    if any(not source[key].equals(expected[key]) for key in keys):
        raise ValueError("Prior outlier identities differ from the frozen Stage 4 table")
    measure = (J, *(distance(m, kind) for m in MODES for kind in ("signed", "screening")))
    if any(not np.allclose(source[key], expected[key], rtol=0, atol=1e-12, equal_nan=True) for key in measure):
        raise ValueError("Prior outlier predictions differ from the frozen Stage 4 scores")
    source = source.assign(
        original_metadata_composition=expected.original_metadata_composition,
        original_metadata_composition_raw=expected.original_metadata_composition_raw,
        metadata_stoichiometry_discrepancy=expected.stoichiometry_discrepancy,
    )

    minima, self_images = [], []
    for candidate in source.itertuples():
        path = root / candidate.cif_path
        if sha256_file(path) != candidate.cif_sha256:
            raise ValueError(f"Original CIF changed: {path}")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            structure = default_structure_loader(str(path))
        minimum, self_image = periodic_minimum(structure)
        minima.append(minimum)
        self_images.append(self_image)
    source["cif_periodic_min_distance_A"] = minima
    source["cif_periodic_min_includes_same_site_image"] = self_images
    source = source.join(references, on="formula_unit")
    source["atomic_volume_ratio_to_same_element_MP"] = (
        source.cif_parsed_volume_per_atom_A3 / source.reference_atomic_volume_A3
    )
    source["min_distance_ratio_to_same_element_MP"] = (
        source.cif_periodic_min_distance_A / source.reference_periodic_min_distance_A
    )
    return source.reset_index()


def screening_mask(rows, mode, threshold, policy):
    passes = complete(rows, mode) & rows[distance(mode, "screening")].le(threshold / 1000 + BITOL)
    if policy == "exclude":
        passes &= rows[distance(mode, "signed")].ge(0)
    return passes


def audit_joint_grid(rows, budgets, frozen):
    records = []
    checks = []
    matched = complete(rows, "a") & complete(rows, "b")
    groups = [("overall", "all", rows)]
    for level, field in (("generator", FAMILY), ("cohort", COHORT)):
        groups.extend((level, key, group) for key, group in rows.groupby(field))
    for level, name, group in groups:
        budget = int(budgets.loc[group[COHORT].unique(), "generated_candidates"].sum())
        for scope, pool in (("mode_complete", group), ("common_complete", group.loc[matched.loc[group.index]])):
            high_masks = {cut: pool[J].gt(cut) for cut in CUTS}
            retained_masks = {"none": pool[J].notna(), **{str(cut): ~high for cut, high in high_masks.items()}}
            magnetic_masks = {cut: pool[J].ge(cut) for cut in POLARIZATION_THRESHOLDS}
            for cut, threshold in magnetic_masks.items():
                if any(not pool[J + suffix].ge(cut).equals(threshold) for suffix in VARIANTS.values()):
                    raise ValueError("Signed, magnitude and clipped variants no longer agree at the positive grid")
            for mode in MODES:
                full = complete(pool, mode)
                for policy in ("include", "exclude"):
                    for hull in JOINT_THRESHOLDS:
                        energy = screening_mask(pool, mode, hull, policy)
                        for magnetic, threshold in magnetic_masks.items():
                            qualified = energy & threshold
                            n = int(qualified.sum())
                            high_qualified = {f"qualified_with_J_gt_{cut}": int((qualified & flag).sum())
                                              for cut, flag in high_masks.items()}
                            elemental_qualified = {
                                f"qualified_elemental_{element}_with_J_gt_3": int((qualified & high_masks[3] & pool.formula_unit.eq(element)).sum())
                                for element in ELEMENTS
                            }
                            possible = (~full & threshold & (
                                pool[distance(mode, "screening")].isna()
                                | pool[distance(mode, "screening")].le(hull / 1000 + BITOL)
                            ))
                            if scope == "mode_complete" and level == "cohort":
                                checks.append((name, mode, policy, hull, magnetic, n, int(possible.sum())))
                            for cut, retained in retained_masks.items():
                                retained_n = int((qualified & retained).sum())
                                unresolved_n = int((possible & retained).sum()) if scope == "mode_complete" else None
                                records.append({
                                    "population": scope, "level": level, "group": name, "mode": mode,
                                    "negative_signed_policy": policy, "hull_threshold_meV": hull,
                                    "polarization_threshold_T": magnetic, "excluded_above_T": cut,
                                    "generated_budget": budget, "complete_before": int(full.sum()),
                                    "complete_after": int((full & retained).sum()),
                                    "qualified_before": n, "qualified_after": retained_n,
                                    "removed_qualifiers": n - retained_n,
                                    **high_qualified, **elemental_qualified,
                                    "confirmed_yield_per_generated": retained_n / budget,
                                    "possible_unresolved_after": unresolved_n,
                                    "upper_yield_per_generated": (retained_n + unresolved_n) / budget if unresolved_n is not None else None,
                                })
    keys = (COHORT, "mode", "negative_signed_policy", "hull_threshold_meV", "polarization_threshold_T")
    checks = pd.DataFrame(checks, columns=(*keys, "qualified", "unresolved_possible_qualifiers"))
    known = frozen.loc[frozen.denominator_type.eq("generated") & frozen.magnetization_variant.eq("signed"), checks.columns]
    if not checks.set_index(list(keys)).sort_index().equals(known.set_index(list(keys)).sort_index()):
        raise ValueError("Baseline joint grid does not reproduce frozen Stage 4 counts")

    grid = pd.DataFrame(records)
    generator = grid.loc[grid.level.eq("generator")].copy()
    rank_keys = ["population", *keys[1:]]
    baseline = generator.loc[generator.excluded_above_T.eq("none")].copy()
    baseline["generator_rank_before"] = baseline.groupby(rank_keys).confirmed_yield_per_generated.rank(
        method="min", ascending=False
    )
    generator = generator.merge(
        baseline[[*rank_keys, "group", "generator_rank_before"]],
        on=[*rank_keys, "group"], validate="many_to_one",
    )
    generator["generator_rank_after"] = generator.groupby([*rank_keys, "excluded_above_T"]).confirmed_yield_per_generated.rank(
        method="min", ascending=False
    )
    generator["rank_changed"] = generator.generator_rank_before.ne(generator.generator_rank_after)
    return grid, generator


def describe_groups(outliers):
    records = []
    for cut in CUTS:
        high = outliers.loc[outliers[J].gt(cut)]
        groups = [("all", "all", high)]
        for field in ("formula_unit", FAMILY, COHORT):
            groups.extend((field, key, group) for key, group in high.groupby(field))
        for level, name, group in groups:
            stats = {
                "cif_parsed_volume_per_atom_A3": group.cif_parsed_volume_per_atom_A3,
                "cif_parsed_mass_density_g_cm3": group.cif_parsed_mass_density_g_cm3,
                "cif_periodic_min_distance_A": group.cif_periodic_min_distance_A,
                "cif_parsed_moment_muB_per_atom": group.cif_parsed_moment_muB_per_atom,
                "atomic_volume_ratio_to_same_element_MP": group.atomic_volume_ratio_to_same_element_MP.dropna(),
                **{f"mode_{mode}_{kind}_meV_per_atom": group[distance(mode, kind)] * 1000
                   for mode in MODES for kind in ("signed", "screening")},
            }
            for measure, values in stats.items():
                values = values.dropna()
                if values.empty:
                    continue
                lo, p25, median, p75, hi = np.percentile(values, [0, 25, 50, 75, 100])
                records.append({
                    "J_above_T": cut, "level": level, "group": name, "measure": measure, "n": len(values),
                    "minimum": lo, "p25": p25, "median": median, "p75": p75, "maximum": hi,
                    "complete_A": int(complete(group, "a").sum()), "complete_B": int(complete(group, "b").sum()),
                })
    return pd.DataFrame(records)


def audit_compression(rows, outliers, refs):
    elementary = rows.loc[rows.formula_unit.isin(ELEMENTS)].join(refs, on="formula_unit")
    elementary["atomic_volume_ratio_to_same_element_MP"] = (
        elementary.unit_cell_volume_A3 / elementary.formula_units_per_cell / elementary.reference_atomic_volume_A3
    )
    records = []
    for scope, pool in (("all_QC_elemental", elementary), ("J_gt_3_elemental", outliers.loc[outliers.formula_unit.isin(ELEMENTS)])):
        for element in ("all", *ELEMENTS):
            group = pool if element == "all" else pool.loc[pool.formula_unit.eq(element)]
            for vcut in VOLUME_RATIOS:
                flagged = group.loc[group.atomic_volume_ratio_to_same_element_MP.lt(vcut)]
                for mode in MODES:
                    known = complete(flagged, mode)
                    for policy in ("include", "exclude"):
                        for hull in JOINT_THRESHOLDS:
                            passing = flagged.loc[screening_mask(flagged, mode, hull, policy)]
                            records.append({
                                "population": scope, "element": element, "atomic_volume_ratio_cut": vcut,
                                "evaluated_elemental_count": len(group), "flagged_compressed": len(flagged),
                                "mode": mode, "negative_signed_policy": policy, "hull_threshold_meV": hull,
                                "flagged_with_complete_hull": int(known.sum()),
                                "flagged_pass_hull": len(passing), "flagged_fail_hull": int(known.sum()) - len(passing),
                                "flagged_hull_unresolved": int((~known).sum()),
                                "smallest_ratio_that_passes": passing.atomic_volume_ratio_to_same_element_MP.min(),
                                "smallest_ratio_passing_ID": (
                                    passing.sort_values(["atomic_volume_ratio_to_same_element_MP", ID]).iloc[0][ID]
                                    if len(passing) else ""
                                ),
                            })
    return pd.DataFrame(records)


def report(outliers, grid, ranks, compression, refs, reject_distance):
    primary = grid.loc[grid.population.eq("mode_complete") & grid.level.eq("overall")
                       & grid.hull_threshold_meV.eq(50) & grid.polarization_threshold_T.eq(.5)]
    base_rank = ranks.loc[ranks.population.eq("mode_complete") & ranks.hull_threshold_meV.eq(50)
                          & ranks.polarization_threshold_T.eq(.5)]
    all_rank = ranks.loc[ranks.population.eq("mode_complete") & ranks.rank_changed]
    changed_settings = all_rank.drop_duplicates([
        "mode", "negative_signed_policy", "hull_threshold_meV", "polarization_threshold_T", "excluded_above_T",
    ])
    diagnostic_settings = ranks.loc[ranks.population.eq("mode_complete") & ranks.excluded_above_T.ne("none")]
    setting_columns = changed_settings.columns.intersection([
        "mode", "negative_signed_policy", "hull_threshold_meV", "polarization_threshold_T", "excluded_above_T",
    ])
    rank_setting_count = len(diagnostic_settings.drop_duplicates(subset=setting_columns))
    changed_polarizations = ", ".join(f"{t:g}" for t in sorted(changed_settings.polarization_threshold_T.unique()))
    common_complete = int((complete(outliers, "a") & complete(outliers, "b")).sum())
    lines = [
        "# Physical plausibility of the high-polarization tail", "",
        f"This audit reuses the frozen Stage 4 results and the {len(outliers)} CIFs previously identified above 3 T. "
        "It recomputes periodic minimum interatomic distances, including a site's nonzero periodic images. "
        "The closest image must fall within the length of the shortest lattice basis vector. "
        "It reuses the archived volumes, densities and moments per atom. "
        f"Both hulls are complete for {common_complete} of these structures. "
        "Diagnostic exclusions keep the original generation budget as the yield denominator.", "",
        "## Effect on qualified yield and rankings", "",
        "The complete results below use a screening distance of at most 50 meV/atom and signed polarization of at least 0.5 T. "
        "The screening distance is the larger of the signed hull distance and zero. Every yield uses the original 20,000 generated candidates. "
        "The hull gate retains the existing 10⁻⁹ eV/atom tolerance.", "",
        "| Mode | Negative signed distances | Original qualified | Exclude >3 T | Exclude >5 T | Exclude >10 T |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for (mode, policy), group in primary.groupby(["mode", "negative_signed_policy"], sort=True):
        qualified = group.set_index("excluded_above_T").qualified_after
        cells = [f"{int(qualified[cut]):,} ({100 * qualified[cut] / group.generated_budget.iloc[0]:.3f}%)"
                 for cut in ("none", "3", "5", "10")]
        lines.append(f"| {mode.upper()} | {policy} | " + " | ".join(cells) + " |")
    lines += [
        "",
        f"Primary generator ranks {'change' if base_rank.rank_changed.any() else 'stay fixed'} under the three exclusions "
        f"and both negative-distance policies. Across the full grid, {len(changed_settings)} of {rank_setting_count} mode, policy, threshold and exclusion settings "
        f"change at least one generator's rank. The magnetic thresholds in these cases are {changed_polarizations} T. "
        "Ranks are competition ranks of confirmed yield per generated candidate. "
        "The grid covers 0, 25, 50 and 100 meV/atom crossed with 0.1, 0.5, 1.0 and 1.5 T. "
        "Signed, magnitude and zero-clipped magnetic values produce identical eligibility at every positive threshold in this snapshot. "
        "Mode-specific upper bounds include unresolved candidates still eligible under the archived partial hull. "
        "The common complete grid keeps the shared candidate set and records only confirmed results.", "",
        "## Geometries and hull distances", "",
        "| J cutoff | CIF formula | N | Median Å³/atom | Median density (g/cm³) | Median shortest distance (Å) | Median μB/atom | Median A / B screening (meV/atom) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cut in CUTS:
        high = outliers.loc[outliers[J].gt(cut)]
        for element in ("all", *ELEMENTS):
            group = high if element == "all" else high.loc[high.formula_unit.eq(element)]
            a, b = (1000 * group[distance(m, "screening")].median() for m in MODES)
            lines.append(f"| >{cut} T | {element} | {len(group)} | {group.cif_parsed_volume_per_atom_A3.median():.3f} | "
                         f"{group.cif_parsed_mass_density_g_cm3.median():.3f} | {group.cif_periodic_min_distance_A.median():.3f} | "
                         f"{group.cif_parsed_moment_muB_per_atom.median():.3f} | {a:.1f} / {b:.1f} |")
    top = outliers.sort_values(J, ascending=False).iloc[0]
    shortest = outliers.sort_values("cif_periodic_min_distance_A").iloc[0]
    dmin = outliers.cif_periodic_min_distance_A
    qc_dmin = outliers.qc_min_interatomic_distance_A
    shorter_n = int((qc_dmin - dmin).gt(1e-5).sum())
    qc_omissions = int((dmin.lt(reject_distance) & qc_dmin.ge(reject_distance)).sum())
    metadata_n = int(outliers.original_metadata_formula_reduced.ne(outliers.reduced_formula_from_cif).sum())
    lines += [
        "",
        f"The {top[J]:.3f} T Fe cell has {top.cif_parsed_volume_per_atom_A3:.3f} Å³/atom, "
        f"{top.cif_parsed_mass_density_g_cm3:.3f} g/cm³, and a shortest periodic separation of {top.cif_periodic_min_distance_A:.3f} Å. "
        f"Its signed A and B distances are {1000 * top[distance('a', 'signed')]:,.1f} and {1000 * top[distance('b', 'signed')]:,.1f} meV/atom. "
        f"The reduced metadata formula differs from the reduced CIF formula in {metadata_n} of the {len(outliers)} rows. "
        "The source table preserves both metadata and CIF formula fields. In `crystallm_ft__Fe3O4__59`, "
        "the CIF header instead supplies `Fe24 O8`, while the parsed CIF contains Fe24. The archived prediction uses Fe.", "",
        f"The periodic minimum is shorter than the recorded QC distance by >10⁻⁵ Å for {shorter_n} of {qc_dmin.notna().sum()} rows with QC distances. "
        "The QC calculation replaces the diagonal of its site-distance matrix and therefore omits periodic images of the same site. "
        f"Under the local geometry cutoff of {reject_distance:g} Å, {qc_omissions} audited row crosses from above to below the cutoff "
        f"when images are included. The shortest case is `{shortest[ID]}` with {shortest.cif_periodic_min_distance_A:.3f} Å "
        f"from a periodic image of the same site, versus {shortest.qc_min_interatomic_distance_A:.3f} Å saved for QC. "
        f"It has {shortest[J]:.3f} T and screening distances of {1000 * shortest[distance('a', 'screening')]:,.1f} "
        f"meV/atom in A and {1000 * shortest[distance('b', 'screening')]:,.1f} meV/atom in B. "
        "The cutoff comparison diagnoses a limitation of the historical distance check. It leaves its QC decisions archived.", "",
        "## Can hull screening identify volume compression?", "",
        "Define a diagnostic compression ratio as the generated volume per atom divided by the same-element volume per atom "
        "from the frozen Materials Project reference. The bcc Fe and hcp Co controls give "
        f"{refs.loc['Fe', 'reference_atomic_volume_A3']:.3f} and {refs.loc['Co', 'reference_atomic_volume_A3']:.3f} Å³/atom, "
        f"and shortest periodic distances of {refs.loc['Fe', 'reference_periodic_min_distance_A']:.3f} and "
        f"{refs.loc['Co', 'reference_periodic_min_distance_A']:.3f} Å. "
        "Ratios below 0.75, 0.85 and 0.95 are sensitivity definitions for these elemental cells. "
        "They depend on the chosen reference phase and do not classify multicomponent structures.", "",
        "| High-J Fe/Co below ratio | Flagged | Pass 50 meV/atom A / B | Pass 100 meV/atom A / B |",
        "| --- | ---: | ---: | ---: |",
    ]
    group = compression.loc[compression.population.eq("J_gt_3_elemental") & compression.element.eq("all")
                            & compression.negative_signed_policy.eq("include")]
    for ratio, selection in group.groupby("atomic_volume_ratio_cut"):
        passes = selection.pivot(index="hull_threshold_meV", columns="mode", values="flagged_pass_hull")
        lines.append(f"| {ratio:.2f} | {selection.flagged_compressed.iloc[0]} | "
                     f"{passes.loc[50, 'a']} / {passes.loc[50, 'b']} | {passes.loc[100, 'a']} / {passes.loc[100, 'b']} |")
    example = group.loc[group.atomic_volume_ratio_cut.eq(.95) & group["mode"].eq("b") & group.hull_threshold_meV.eq(50)].iloc[0]
    lines += [
        "",
        f"Both modes reject the strongly compressed examples in this comparison at the tested hull thresholds. "
        f"Mode B still admits a volume ratio of {example.smallest_ratio_that_passes:.3f} at 50 meV/atom "
        f"(`{example.smallest_ratio_passing_ID}`). A complete reference pool establishes hull coverage. "
        "Geometric plausibility remains separate. The hull rule uses model energies and competing phases, "
        "and the audit does not verify the high-density response of CHGNet or the equilibrium phases and magnetic states of generated structures.", "",
        "The paper should report the strong-tail contribution to qualified yield, the frozen composition-only moment and volume dependence, "
        "the elemental control comparison, and the absence of an independent relaxed or magnetic-state-matched validation for the high tail. "
        "Keep the 3, 5 and 10 T cuts as diagnostic sensitivity analyses.", "",
        "## Source tables", "",
        "`physical_plausibility_candidates.csv` contains the original outlier fields and the new periodic and reference measures. "
        "`physical_plausibility_distributions.csv` reports ranges and quartiles by formula, generator and cohort. "
        "`physical_plausibility_joint_grid.csv` and `physical_plausibility_generator_rankings.csv` cover all threshold combinations and exclusions. "
        "`physical_plausibility_compression.csv` also stratifies all QC-passed elemental Fe/Co, including structures below 3 T. "
        "`physical_plausibility_reference_geometry.csv` records the two local controls.", "",
    ]
    return "\n".join(lines)


def run(root):
    rows = pd.read_csv(root / STAGE)
    if not rows[ID].is_unique or not np.isfinite(rows[J]).all():
        raise ValueError("Expected unique QC IDs with finite archived polarizations")
    budgets = unique_index(pd.read_csv(root / BUDGETS), COHORT)
    if not rows.groupby(COHORT).size().sort_index().equals(budgets.qc_candidates.sort_index()):
        raise ValueError("QC rows do not agree with verified cohort budgets")
    refs = reference_geometry(root)
    outliers = profile_outliers(root, rows, refs)
    grid, ranks = audit_joint_grid(rows, budgets, pd.read_csv(root / FROZEN_GRID))
    compression = audit_compression(rows, outliers, refs)
    output = root / OUT
    output.mkdir(parents=True, exist_ok=True)
    for name, table in (
        ("candidates", outliers), ("distributions", describe_groups(outliers)), ("joint_grid", grid),
        ("generator_rankings", ranks), ("compression", compression), ("reference_geometry", refs.reset_index()),
    ):
        table.to_csv(output / f"physical_plausibility_{name}.csv", index=False, lineterminator="\n")
    (output / "physical_plausibility_audit.md").write_text(
        report(outliers, grid, ranks, compression, refs, load_config(root / "config/thresholds.yaml").d_min_reject),
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=Path.cwd(), type=Path)
    run(parser.parse_args().repo_root)

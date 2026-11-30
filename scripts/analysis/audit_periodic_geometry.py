"""Read-only audit of periodic contacts and counterfactual QC retention."""

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from mvpipeline.enrichment.standardized import STANDARDIZED_MASTER_PATH, sha256_file
from mvpipeline.pipeline.enrichment_annotations import default_structure_loader
from mvpipeline.thermodynamics.stage4_statistics import JOINT_THRESHOLDS, POLARIZATION_THRESHOLDS
from mvpipeline.utils.config import load_config
from mvpipeline.validation.geometry import minimum_periodic_distance
from validate_final_physical_evaluation import BASE, ID, COHORT, FAMILY, MOMENT, POL, STAGE, VOLUME, field, screen, signed, yield_masks

OUT = BASE / "publication_integration_review"
CONFIG = Path("config/thresholds.yaml")
MASTER = Path(STANDARDIZED_MASTER_PATH)
CO = "crystalformer_ft__cf_repr_ft_v1__s12__000066"


def independently_find_contact(structure, radius):
    # The minimum distinct-site distance and each periodic basis vector are
    # upper bounds. A Cartesian neighbor search then covers every image in
    # the sphere, with no fixed cube of fractional offsets.
    i, j, offsets, distances = structure.get_neighbor_list(r=radius + 1e-7, exclude_self=False)
    keep = (i != j) | np.any(offsets != 0, axis=1)
    candidates = np.flatnonzero(keep)
    if not candidates.size:
        raise ValueError("Independent neighbor search returned no candidate contacts")
    order = candidates[np.argmin(distances[candidates])]
    tied = candidates[np.isclose(distances[candidates], distances[order], atol=1e-10, rtol=0)]
    self_image = tied[i[tied] == j[tied]]
    chosen = self_image[0] if len(self_image) else order
    return float(distances[order]), int(i[chosen]), int(j[chosen]), offsets[chosen].astype(int)


def contacts(rows, archived, cfg):
    result = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for row in rows.itertuples(index=False):
            path = Path(row.cif_path)
            if sha256_file(path) != row.cif_sha256:
                raise ValueError(f"CIF bytes changed for {row.structure_id}")
            structure = default_structure_loader(str(path))
            if not all(structure.pbc):
                raise ValueError(f"Non-periodic crystal input: {row.structure_id}")
            dm = structure.distance_matrix.copy()
            np.fill_diagonal(dm, np.inf)
            legacy = float(np.min(dm, initial=np.inf))
            legacy = 1e9 if np.isinf(legacy) else legacy
            radius = min(legacy, *structure.lattice.abc)
            nearest, i, j, offset = independently_find_contact(structure, radius)
            fixed = minimum_periodic_distance(structure)
            np.testing.assert_allclose(nearest, fixed, atol=1e-7, rtol=0)
            volume_per_atom = structure.volume / len(structure)
            volume_flag = volume_per_atom < cfg.vol_min or volume_per_atom > cfg.vol_max
            actual = archived.at[row.structure_id, "mvp_min_distance"]
            result.append({ID: row.structure_id, COHORT: row.analysis_cohort, FAMILY: row.generator,
                           "cif_path": row.cif_path, "cif_sha256": row.cif_sha256,
                           "n_sites": len(structure), "non_orthogonal": not np.allclose(structure.lattice.angles, 90, atol=1e-6, rtol=0),
                           "orthogonal_deviation_deg": max(abs(x-90) for x in structure.lattice.angles),
                           "alpha_deg": structure.lattice.alpha, "beta_deg": structure.lattice.beta,
                           "gamma_deg": structure.lattice.gamma,
                           "archived_qc_min_distance_A": actual, "legacy_reparsed_min_distance_A": legacy,
                           "periodic_min_distance_A": nearest, "corrected_qc_min_distance_A": fixed,
                           "site_i": i, "site_j": j, "image_x": offset[0], "image_y": offset[1], "image_z": offset[2],
                           "limiting_self_image": i == j, "strictly_shorter_A": legacy-nearest,
                           "legacy_reject": legacy < cfg.d_min_reject,
                           "periodic_reject": nearest < cfg.d_min_reject,
                           "legacy_suspicious": legacy >= cfg.d_min_reject and (legacy < cfg.d_max_suspicious or volume_flag),
                           "periodic_suspicious": nearest >= cfg.d_min_reject and (nearest < cfg.d_max_suspicious or volume_flag)})
    return pd.DataFrame(result)


def magnetism_and_coverage(rows, label):
    output = []
    for level, column in (("cohort", COHORT), ("generator", FAMILY), ("overall", None)):
        for group, pool in rows.groupby(column) if column else [("all", rows)]:
            record = {"snapshot": label, "level": level, "group": group, "qc_count": len(pool)}
            for key, source in (("magnetic_moment_muB_fu", MOMENT), ("magnetization_kA_m", VOLUME), ("polarization_T", POL)):
                record[f"median_{key}"] = pool[source].median()
                record[f"p95_{key}"] = pool[source].quantile(.95)
            for mode in "ab":
                complete = pool[field(mode, "calculation_status")].eq("ok")
                values = pool.loc[complete]
                record[f"complete_{mode}"] = len(values)
                record[f"approximate_{mode}"] = pool[field(mode, "calculation_status")].eq("approximate").sum()
                record[f"median_signed_{mode}_meV_atom"] = 1000 * values[signed(mode)].median()
                record[f"median_screening_{mode}_meV_atom"] = 1000 * values[screen(mode)].median()
            output.append(record)
    return output


def yield_grid(rows, budget, label):
    result = []
    samples = [("overall", "all", rows)]
    for level, col in (("cohort", COHORT), ("generator", FAMILY)):
        samples.extend((level, name, g) for name, g in rows.groupby(col))
    for level, name, g in samples:
        generated = int(budget.loc[g[COHORT].unique()].generated_candidates.sum())
        for mode in "ab":
            for policy in (False, True):
                for t in JOINT_THRESHOLDS:
                    for p in POLARIZATION_THRESHOLDS:
                        passed, unknown, valid = yield_masks(g, mode, policy, t/1000, p)
                        low, high = int(passed.sum()), int(passed.sum() + unknown.sum())
                        result.append({"snapshot": label, "level": level, "group": name, "mode": mode,
                                       "exclude_negative_signed": policy, "threshold_meV": t, "threshold_T": p,
                                       "generated": generated, "qc": len(g), "complete": int(valid.sum()),
                                       "confirmed": low, "possible": high, "lower_fraction": low/generated,
                                       "upper_fraction": high/generated})
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = load_config(CONFIG)
    raw = pd.read_csv(STAGE / "physical_properties_full.csv")
    archived = pd.read_csv(MASTER, usecols=[ID, "status", "mvp_min_distance"])
    archived = archived.loc[archived.status.eq("validated")].set_index(ID)
    if len(raw) != 12281 or not raw[ID].is_unique or not archived.index.is_unique or set(archived.index) != set(raw[ID]):
        raise ValueError("Frozen QC identities do not match")
    audited = contacts(raw, archived, cfg)
    audited.to_csv(OUT / "periodic_distances_all_qc.csv", index=False, lineterminator="\n")
    lost = audited.loc[audited.periodic_reject, ID]
    after = raw.loc[~raw[ID].isin(lost)]
    changes = audited.loc[audited.periodic_reject | audited.periodic_suspicious.ne(audited.legacy_suspicious)]
    changes.merge(raw[[ID, MOMENT, POL, VOLUME, *[field(m, key) for m in "ab" for key in
                    ("calculation_status", "signed_hull_distance_eV_per_atom", "screening_hull_distance_eV_per_atom")]]],
                  on=ID, validate="one_to_one").to_csv(OUT / "periodic_qc_changed_candidates.csv", index=False, lineterminator="\n")
    detail = pd.DataFrame(magnetism_and_coverage(raw, "historical") + magnetism_and_coverage(after, "corrected_sensitivity"))
    budget = pd.read_csv(BASE / "final_validation/generation_budget_verified.csv").set_index(COHORT)
    for key in detail.group.unique():
        ids = budget.index if key == "all" else [key] if key in budget.index else budget.index[budget.generator.eq(key)]
        detail.loc[detail.group.eq(key), "actual_generated"] = int(budget.loc[ids].generated_candidates.sum())
    detail["qc_fraction_generated"] = detail.qc_count / detail.actual_generated
    detail["median_hull_rank_a"] = detail.groupby(["snapshot", "level"]).median_screening_a_meV_atom.rank(method="min")
    detail["median_hull_rank_b"] = detail.groupby(["snapshot", "level"]).median_screening_b_meV_atom.rank(method="min")
    detail.to_csv(OUT / "periodic_qc_before_after.csv", index=False, lineterminator="\n")
    grid = pd.DataFrame(yield_grid(raw, budget, "historical") + yield_grid(after, budget, "corrected_sensitivity"))
    group = ["snapshot", "level", "mode", "exclude_negative_signed", "threshold_meV", "threshold_T"]
    grid["rank"] = grid.groupby(group).confirmed.rank(method="min", ascending=False)
    grid.to_csv(OUT / "periodic_qc_yield_and_ranks.csv", index=False, lineterminator="\n")
    summary = {"reject_A": cfg.d_min_reject, "suspicious_A": cfg.d_max_suspicious, "historical_qc": len(raw),
               "sensitivity_qc": len(after), "new_rejections": int((audited.periodic_reject & ~audited.legacy_reject).sum()),
               "legacy_reparsed_rejections": int(audited.legacy_reject.sum()),
               "became_suspicious": int((~audited.legacy_suspicious & audited.periodic_suspicious).sum()),
               "non_orthogonal_cells": int(audited.non_orthogonal.sum()), "limiting_self_image": int(audited.limiting_self_image.sum()),
               "shorter_than_legacy": int(audited.strictly_shorter_A.gt(1e-7).sum()),
               "archived_qc_distance_available": int(audited.archived_qc_min_distance_A.notna().sum()),
               "archived_qc_distance_differs": int((audited.archived_qc_min_distance_A-audited.legacy_reparsed_min_distance_A).abs().gt(1e-5).sum()),
               "max_independent_vs_corrected_error_A": float((audited.periodic_min_distance_A-audited.corrected_qc_min_distance_A).abs().max()),
               "co_contact": audited.set_index(ID).loc[CO, ["legacy_reparsed_min_distance_A", "periodic_min_distance_A",
                                                          "site_i", "site_j", "image_x", "image_y", "image_z"]].to_dict()}
    (OUT / "periodic_qc_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()

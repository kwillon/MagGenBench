"""Refresh formula-keyed publication metrics without adopting a dedup replay."""

from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
from pymatgen.core import Composition

from build_physical_publication_release import OUT
from audit_periodic_geometry import CO, STAGE, ID, COHORT
from mvpipeline.annotations.compound_class import classify_formula
from mvpipeline.dedup.matcher import SimilarityChecker
from mvpipeline.descriptors.magnetic_composition import compute_magnetic_composition_descriptors
from mvpipeline.enrichment.standardized import sha256_file
from mvpipeline.descriptors.config_v2 import load_magnetic_descriptor_v2_runtime_config
from mvpipeline.pipeline.enrichment_annotations import default_structure_loader

CANONICAL = Path("tables/figure_sources")
OLD_DIVERSITY = CANONICAL / "fig06_diversity_summary.csv"
OLD_CLASSES = CANONICAL / "fig06_compound_classes.csv"
PROPOSAL = STAGE.parent / "stage3/proposed_crystalformer_composition_corrections.csv"
TRAIN = Path("datasets/crystalformer/train_reference.csv")
DESCRIPTORS = Path("tables/10_analysis_v2_magnetic/analysis_v2_magnetic.csv")
NEW_SOURCES = OUT / "source_tables"
BASE = "crystalformer_baseline"
FT = "crystalformer_finetuned"
SG = "space_group_number_recomputed"
FORMULA = "formula_reduced"
METRICS = Path("tables/figure_sources/figure8")
FIELDS = ["analysis_cohort", ID, FORMULA, "formula_reduced_recomputed", SG, "compound_class",
          "transition_3d_fraction", "selected_4d_5d_fraction", "configured_lanthanide_fraction"]


def save(frame, out, name):
    frame.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")


def descriptor_records():
    frames = [pd.read_csv(DESCRIPTORS, usecols=FIELDS)]
    missing = {"formula_reduced_recomputed", SG, "compound_class"}
    for cohort in (FT, "crystallm_finetuned"):
        feat = pd.read_csv(Path(f"tables/03_features/phase5b_{cohort}_with_classes.csv"),
                           usecols=["sample_uid", "mvp_spacegroup", "compound_class"])
        feat = feat.rename(columns={"sample_uid": ID, "mvp_spacegroup": SG})
        desc = pd.read_csv(CANONICAL / f"{cohort}_descriptors.csv", usecols=[field for field in FIELDS if field not in missing])
        frames.append(desc.merge(feat, on=ID, validate="one_to_one"))
    native = pd.concat(frames, ignore_index=True)
    frozen = pd.read_csv(STAGE / "physical_properties_full.csv")
    assert native[ID].is_unique and set(native[ID]) == set(frozen[ID])
    result = native.merge(frozen[[ID, "cif_path", "cif_sha256", "cell_composition",
                                "reduced_formula_from_cif", "original_metadata_composition"]],
                        on=ID, validate="one_to_one")
    result["formula_reduced_recomputed"] = result.formula_reduced_recomputed.fillna(result.reduced_formula_from_cif)
    return result


def compare_keys(frame):
    train = pd.read_csv(TRAIN).dropna(subset=["reduced_formula", "spacegroup"])
    normalize = lru_cache(maxsize=None)(lambda value: Composition(value).reduced_formula)
    train["formula_key"] = train.reduced_formula.map(normalize)
    exact_keys = set(zip(train.reduced_formula, train.spacegroup.astype(int)))
    formula_keys = set(train.formula_key)
    old_key = frame.formula_reduced_original.map(normalize)
    new_key = frame.formula_reduced.map(normalize)
    frame["historical_formula_in_training"] = old_key.isin(formula_keys)
    frame["release_formula_in_training"] = new_key.isin(formula_keys)
    for name, field in (("historical", "formula_reduced_original"), ("release", FORMULA)):
        frame[f"{name}_novel_formula_sg"] = [(formula, int(sg)) not in exact_keys for
                                             formula, sg in zip(frame[field], frame[SG], strict=True)]


def changed_duplicate_pairs(base):
    def bucket_pairs(col):
        return {pair for _, group in base.groupby([col, SG])
                for pair in combinations(sorted(group[ID]), 2)}

    old = bucket_pairs("formula_reduced_original")
    new = bucket_pairs(FORMULA)
    indexed = base.set_index(ID)
    matcher = SimilarityChecker().matcher

    @lru_cache(maxsize=None)
    def structure(uid):
        row = indexed.loc[uid]
        assert sha256_file(Path(row.cif_path)) == row.cif_sha256
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return default_structure_loader(row.cif_path)

    records = []
    for kind, pairs in (("new_bucket_pair", new-old), ("lost_bucket_pair", old-new)):
        for a, b in sorted(pairs):
            records.append((kind, a, b, bool(matcher.fit(structure(a), structure(b)))))
    return pd.DataFrame(records, columns=["change", "structure_a", "structure_b", "geometry_matches"])


def diversity_and_classes(data, historical):
    old_div = pd.read_csv(OLD_DIVERSITY)
    old_class = pd.read_csv(OLD_CLASSES).set_index(COHORT)
    for table, formula in ((historical, "formula_reduced_original"), (data, FORMULA)):
        assert table[formula].notna().all() and table[SG].notna().all()
    delta = []
    classes = old_class.copy()
    diversity = old_div.set_index(COHORT)
    for key in (BASE, FT):
        original, revised = [d.loc[d[COHORT].eq(key)] for d in (historical, data)]
        assert (len(original), original.formula_reduced_original.nunique(),
                original[["formula_reduced_original", SG]].drop_duplicates().shape[0]) == tuple(
                    diversity.loc[key, ["n", "n_unique_formula", "n_unique_formula_sg"]].astype(int))
        n, unique, pair = len(revised), revised[FORMULA].nunique(), len(revised[[FORMULA, SG]].drop_duplicates())
        diversity.loc[key] = [n, unique, 100*unique/n, pair, 100*pair/n]
        old_counts = original.compound_class_original.value_counts()
        new_counts = revised.compound_class.value_counts()
        delta.extend((key, label, old_counts.get(label, 0), new_counts.get(label, 0))
                     for label in sorted(set(old_counts.index) | set(new_counts.index)))
        assert set(new_counts.index) <= set(classes.columns)
        np.testing.assert_allclose(classes.loc[key], old_counts.reindex(classes.columns, fill_value=0)*100/len(original), atol=1e-10)
        classes.loc[key] = new_counts.reindex(classes.columns, fill_value=0)*100/n
    save(diversity.reset_index(), NEW_SOURCES, "fig06_diversity_summary")
    save(classes.reset_index(), NEW_SOURCES, "fig06_compound_classes")
    save(pd.DataFrame(delta, columns=[COHORT, "compound_class", "historical_count", "corrected_count"]), OUT, "compound_class_changes")
    return diversity


def formula_metrics(data, budget):
    g = data.groupby(COHORT)
    actual = budget.set_index(COHORT).generated_candidates
    return pd.DataFrame({
        "qc_retention_pct": 100*g.size()/actual,
        "unique_formula_yield_pct": 100*g[FORMULA].nunique()/actual,
        "3d_atomic_content_yield": 100*g.transition_3d_fraction.sum()/actual,
        "lanthanide_atomic_content_yield": 100*g.configured_lanthanide_fraction.sum()/actual,
        "configured_3d_lanthanide_union_yield": 100*data.assign(contains=data.transition_3d_fraction.gt(0) |
            data.configured_lanthanide_fraction.gt(0)).groupby(COHORT).contains.sum()/actual,
        "n_qc": g.size(), "n_generated_assumed": actual,
    })


def multiobjective(before, after):
    archived = pd.read_csv(METRICS / "figure08_scenario_metrics_v2.csv")
    historical_ranks = pd.read_csv(METRICS / "figure08_scenario_rankings_v2.csv")
    historical_pareto = pd.read_csv(METRICS / "figure08_scenario_pareto_v2.csv")
    refreshed = []
    rank_results = []
    pareto_results = []
    for scenario, metrics in archived.groupby("variant", sort=False):
        rank = historical_ranks.loc[historical_ranks.variant.eq(scenario)].copy().reset_index(drop=True)
        pareto = historical_pareto.loc[historical_pareto.variant.eq(scenario)].copy()
        # The source order fixes the weight coordinates and tie breaks.
        order = rank[COHORT].tolist()
        criteria = metrics.criterion.drop_duplicates().tolist()
        for row in metrics.itertuples():
            np.testing.assert_allclose(row.value_pct, before.at[row.analysis_cohort, row.criterion], atol=1e-12, rtol=0)
        rng = np.random.default_rng(1984)
        weights = rng.dirichlet(np.ones(len(criteria)), size=20000)

        def positions(source):
            x = source.loc[order, criteria].to_numpy()
            z = (x-x.min(axis=0))/np.ptp(x, axis=0)
            ranks = np.argsort(np.argsort(-(weights @ z.T), axis=1, kind="stable"), axis=1, kind="stable")+1
            return x, z, ranks

        _, _, control = positions(before)
        for n in range(1, 11):
            np.testing.assert_allclose(100*(control == n).mean(axis=0), rank[f"rank_{n}_pct"], atol=1e-10, rtol=0)
        x, z, draws = positions(after)
        new = metrics.copy()
        for col in ("n_qc", "n_generated_assumed"):
            new[col] = new[COHORT].map(after[col])
        new["value_pct"] = [after.at[row.analysis_cohort, row.criterion] for row in new.itertuples()]
        zm = pd.DataFrame(z, index=order, columns=criteria)
        new["normalized_score"] = [zm.at[row.analysis_cohort, row.criterion] for row in new.itertuples()]
        refreshed.append(new)
        # Preserve archived contrasts as provenance rather than invent updated A/B/C scenarios.
        rank = rank.loc[:, ~rank.columns.str.contains("_delta_vs_")].copy()
        rank["equal_weight_score"] = z.mean(axis=1)
        rank["equal_weight_rank"] = np.argsort(np.argsort(-z.mean(axis=1), kind="stable"), kind="stable")+1
        for label, n in (("first_place_pct", 1), ("top3_pct", 3), ("top5_pct", 5)):
            rank[label] = 100*(draws <= n).mean(axis=0)
        for n in range(1, 11):
            rank[f"rank_{n}_pct"] = 100*(draws == n).mean(axis=0)
        rank["mean_rank"] = draws.mean(axis=0)
        rank["rank_p05"], rank["rank_p95"] = np.quantile(draws, [.05, .95], axis=0)
        rank_results.append(rank)
        dom = (x[:, None] >= x[None, :]).all(axis=2) & (x[:, None] > x[None, :]).any(axis=2)
        n = dict(zip(order, dom.sum(axis=0)))
        lookup = pd.DataFrame(dom, index=order, columns=order)
        pareto["n_dominators"] = pareto[COHORT].map(n)
        pareto["pareto_efficient"] = pareto.n_dominators.eq(0)
        pareto["dominates"] = [lookup.at[row.analysis_cohort, row.compared_cohort] for row in pareto.itertuples()]
        pareto_results.append(pareto)
    for name, frames in (("metrics", refreshed), ("rankings", rank_results), ("pareto", pareto_results)):
        save(pd.concat(frames), NEW_SOURCES, f"figure08_scenario_{name}_v2")


def main():
    NEW_SOURCES.mkdir(parents=True, exist_ok=True)
    data = descriptor_records()
    proposal = pd.read_csv(PROPOSAL).set_index(ID)
    base = data.loc[data[COHORT].eq(BASE)].copy()
    assert set(base[ID]) == set(proposal.index) or set(proposal.index) < set(base[ID])
    proposed = proposal.loc[base[ID].loc[base[ID].isin(proposal.index)]]
    assert proposed.change_kind.eq("stoichiometry").sum() == 582
    actual = base.set_index(ID)
    pd.testing.assert_series_equal(actual.loc[proposed.index, "cif_sha256"], proposed.cif_sha256)
    np.testing.assert_array_equal(actual.loc[proposed.index, "reduced_formula_from_cif"], proposed.proposed_formula)
    data["formula_reduced_original"] = data[FORMULA]
    data["compound_class_original"] = data.compound_class
    historical = data.copy()
    is_base = data[COHORT].eq(BASE)
    data.loc[is_base, FORMULA] = data.loc[is_base, "reduced_formula_from_cif"]
    # Reuse the historical formula classifier and update only changed outputs.
    before_class = data.loc[is_base, "formula_reduced_original"].map(classify_formula)
    after_class = data.loc[is_base, FORMULA].map(classify_formula)
    changes = before_class.ne(after_class)
    data.loc[changes.index[changes], "compound_class"] = after_class[changes]
    base = data.loc[is_base].copy()
    compare_keys(base)
    groups = load_magnetic_descriptor_v2_runtime_config("config/descriptors_v2_magnetic.yaml").magnetic_elements
    fractions = ("transition_3d_fraction", "selected_4d_5d_fraction", "configured_lanthanide_fraction")
    for key in fractions:
        base[f"metadata_proxy_{key}"] = np.nan
    for i, row in base.iterrows():
        old = compute_magnetic_composition_descriptors(Composition(row.original_metadata_composition), groups)
        new = compute_magnetic_composition_descriptors(Composition(row.cell_composition), groups)
        for key in fractions:
            np.testing.assert_allclose(row[key], new[key], atol=1e-12, rtol=0)
            base.at[i, f"metadata_proxy_{key}"] = old[key]
    base["proposal_change_kind"] = base[ID].map(proposal.change_kind).fillna("unchanged")
    save(base, OUT, "crystalformer_base_corrected")
    pairs = changed_duplicate_pairs(base)
    save(pairs, OUT, "crystalformer_dedup_pair_sensitivity")
    corrected = data.loc[~data[ID].eq(CO)]
    save(corrected, OUT, "composition_publication_dataset")
    diversity = diversity_and_classes(corrected, historical)
    budget = pd.read_csv(OUT / "generation_budget.csv")
    multiobjective(formula_metrics(historical, budget), formula_metrics(corrected, budget))
    summary = {"stoichiometry_corrections": 582, "labels_changed": int(base[FORMULA].ne(base.formula_reduced_original).sum()),
               "formula_training_lookup_changes": int(base.historical_formula_in_training.ne(base.release_formula_in_training).sum()),
               "exact_formula_sg_novelty_changes": int(base.historical_novel_formula_sg.ne(base.release_novel_formula_sg).sum()),
               "historical_novel_formula_sg": int(base.historical_novel_formula_sg.sum()),
               "release_novel_formula_sg": int(base.release_novel_formula_sg.sum()),
               "class_changes": int(base.compound_class.ne(base.compound_class_original).sum()),
               "dedup_pairs_changed": len(pairs),
               "dedup_matching_pairs_entered": int((pairs.change.eq("new_bucket_pair") & pairs.geometry_matches).sum()),
               "dedup_matching_pairs_left": int((pairs.change.eq("lost_bucket_pair") & pairs.geometry_matches).sum()),
               "release_crystalformer_base": diversity.loc[BASE].to_dict(),
               "inputs_sha256": {str(path): sha256_file(path) for path in (TRAIN, PROPOSAL, DESCRIPTORS, OLD_DIVERSITY, OLD_CLASSES)}}
    (OUT / "composition_release_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()

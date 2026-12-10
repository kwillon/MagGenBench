"""Verify the frozen Figure 6–7 data and export the final SI ranking tables."""

import argparse
import csv
import hashlib
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pymupdf

RELEASE = Path("reproduced/physical_evaluation/publication_release")
SOURCE = RELEASE / "source_tables"
ARCHIVE = Path("tables/figure_sources/figure8")
PAPER = Path("paper")
OUT = Path("reproduced/supplementary/sections_36_37")
COHORT = "analysis_cohort"
QC = "qc_retention_pct"
UNIQUE = "unique_formula_yield_pct"
P3D = "3d_containing_yield_pct"
PLN = "lanthanide_containing_yield"
A3D = "3d_atomic_content_yield"
ALN = "lanthanide_atomic_content_yield"
UNION = "configured_3d_lanthanide_union_yield"
SAMPLES = 20000
CLASSES = ("intermetallic", "oxide", "metal", "chalcogenide", "salt/ionic compound",
           "halide", "boride", "pnictide", "silicide", "oxyhalide", "other")
FIGURE_VARIANTS = ("S1", "S2", "S3")
CRITERION_NAMES = {
    QC: "QC retention", UNIQUE: "unique reduced-formula yield", P3D: "3d presence",
    PLN: "configured lanthanide presence", A3D: "3d atomic content",
    ALN: "configured lanthanide atomic content", UNION: "configured 3d/lanthanide union presence",
}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def indexed(rows, key=COHORT):
    values = {row[key]: row for row in rows}
    assert len(values) == len(rows) and "" not in values
    return values


def close(actual, expected, tolerance=1e-10):
    np.testing.assert_allclose(actual, expected, rtol=0, atol=tolerance)


def group(rows, field=COHORT):
    groups = defaultdict(list)
    for row in rows:
        groups[row[field]].append(row)
    return groups


def metrics(records, budget):
    formulas = {row["formula_reduced"] for row in records}
    pairs = {(row["formula_reduced"], int(float(row["space_group_number_recomputed"]))) for row in records}
    assert all(formula and 1 <= sg <= 230 for formula, sg in pairs)
    d = [float(row["transition_3d_fraction"]) for row in records]
    ln = [float(row["configured_lanthanide_fraction"]) for row in records]
    assert all(0 <= v <= 1 for v in d + ln)
    numerators = {QC: len(records), UNIQUE: len(formulas), P3D: sum(v > 0 for v in d),
                  PLN: sum(v > 0 for v in ln), A3D: sum(d), ALN: sum(ln),
                  UNION: sum(a > 0 or b > 0 for a, b in zip(d, ln, strict=True))}
    return {key: 100 * value / budget for key, value in numerators.items()}, len(pairs)


def audit_diversity(order):
    records = indexed(read(RELEASE / "composition_publication_dataset.csv"), "structure_id")
    manifest = indexed(read(RELEASE / "corrected_population_manifest.csv"), "structure_id")
    valid = {uid: row for uid, row in manifest.items() if row["release_qc_status"] == "validated"}
    assert len(valid) == len(records) == 12280 and valid.keys() == records.keys()
    for uid, row in records.items():
        assert all(row[field] == valid[uid][field] for field in (COHORT, "cif_sha256"))
    excluded, = manifest.keys() - valid.keys()
    assert manifest[excluded][COHORT] == "crystalformer_finetuned"
    assert manifest[excluded]["release_rejection_reason"] == "physically_impossible_distance"
    grouped = group(records.values())
    budgets = indexed(read(RELEASE / "generation_budget.csv"))
    div = indexed(read(SOURCE / "fig06_diversity_summary.csv"))
    classes = indexed(read(SOURCE / "fig06_compound_classes.csv"))
    old_classes = indexed(read(Path("tables/figure_sources/fig06_compound_classes.csv")))
    old_div = indexed(read(Path("tables/figure_sources/fig06_diversity_summary.csv")))
    objectives, fractions, old_fractions = {}, {}, {}
    for cohort in order:
        rows = grouped[cohort]
        n = len(rows)
        assert int(budgets[cohort]["generated_candidates"]) == 2000
        assert int(budgets[cohort]["qc_candidates"]) == n == int(div[cohort]["n"])
        objectives[cohort], n_pairs = metrics(rows, 2000)
        n_unique = len({row["formula_reduced"] for row in rows})
        assert n_unique == int(div[cohort]["n_unique_formula"])
        assert n_pairs == int(div[cohort]["n_unique_formula_sg"])
        close(100 * n_unique / n, float(div[cohort]["unique_formula_percent"]))
        close(100 * n_pairs / n, float(div[cohort]["unique_formula_sg_percent"]))
        counts = Counter(row["compound_class"] for row in rows)
        all_classes = [key for key in classes[cohort] if key != COHORT]
        assert set(counts) <= set(all_classes) and sum(counts.values()) == n
        for key in all_classes:
            close(100 * counts[key] / n, float(classes[cohort][key]))
        for table, matrix in ((classes, fractions), (old_classes, old_fractions)):
            raw = table[cohort]
            matrix[cohort] = {key: float(raw[key]) for key in CLASSES[:-1]}
            matrix[cohort]["other"] = sum(float(raw[key]) for key in all_classes if key not in CLASSES)
            close(sum(matrix[cohort].values()), 100)

    base = grouped["crystalformer_baseline"]
    assert all(row["compound_class"] == row["compound_class_original"] for row in base)
    assert sum(row["formula_reduced"] != row["formula_reduced_original"] for row in base) == 750
    assert len({row["formula_reduced_original"] for row in base}) == 720
    assert len({(row["formula_reduced_original"], row["space_group_number_recomputed"]) for row in base}) == 939
    changes = [r for r in read(RELEASE / "compound_class_changes.csv") if r["corrected_count"] != r["historical_count"]]
    assert [(r[COHORT], r["compound_class"], int(r["historical_count"]), int(r["corrected_count"])) for r in changes] == [
        ("crystalformer_finetuned", "metal", 202, 201)]
    base_audit = read(RELEASE / "crystalformer_base_corrected.csv")
    assert sum(row["proposal_change_kind"] == "stoichiometry" for row in base_audit) == 582
    ft_path = Path("tables/03_features/phase5b_crystalformer_finetuned_with_classes.csv")
    old_ft = indexed(read(ft_path), "sample_uid")[excluded]
    assert old_ft["formula_reduced"] == "Co" and old_ft["compound_class"] == "metal"
    assert any(row["formula_reduced"] == old_ft["formula_reduced"]
               and float(row["space_group_number_recomputed"]) == int(old_ft["mvp_spacegroup"])
               for row in grouped["crystalformer_finetuned"])
    return objectives, div, old_div, fractions, old_fractions, excluded


def evaluate(x):
    dominance = (x[:, None, :] >= x[None, :, :]).all(axis=2) & (x[:, None, :] > x[None, :, :]).any(axis=2)
    spans = np.ptp(x, axis=0)
    z = np.divide(x - x.min(axis=0), spans, out=np.zeros_like(x), where=spans > 0)
    weights = np.random.default_rng(1984).dirichlet(np.ones(x.shape[1]), size=SAMPLES)
    scores = z.mean(axis=1)
    ranks = np.argsort(np.argsort(-scores, kind="stable"), kind="stable") + 1
    positions = np.argsort(np.argsort(-(weights @ z.T), axis=1, kind="stable"), axis=1, kind="stable") + 1
    frequency = np.column_stack([(positions == rank).sum(axis=0) for rank in range(1, 11)])
    np.testing.assert_array_equal(frequency.sum(axis=0), SAMPLES)
    np.testing.assert_array_equal(frequency.sum(axis=1), SAMPLES)
    return z, scores, ranks, dominance, frequency


def check_saved(metric_rows, rank_rows, pareto_rows, values, computed, criteria, order):
    z, scores, ranks, dominance, frequency = computed
    mx = {(r[COHORT], r["criterion"]): r for r in metric_rows}
    px = {(r[COHORT], r["compared_cohort"]): r for r in pareto_rows}
    rx = indexed(rank_rows)
    assert len(metric_rows) == len(mx) == 10 * len(criteria)
    assert len(pareto_rows) == len(px) == 100
    for i, cohort in enumerate(order):
        rank = rx[cohort]
        assert int(rank["n_weights"]) == SAMPLES
        close(scores[i], float(rank["equal_weight_score"]))
        assert ranks[i] == int(rank["equal_weight_rank"])
        close(frequency[i] / 200, [float(rank[f"rank_{k}_pct"]) for k in range(1, 11)])
        close(frequency[i] @ np.arange(1, 11) / SAMPLES, float(rank["mean_rank"]))
        for n, field in ((1, "first_place_pct"), (3, "top3_pct"), (5, "top5_pct")):
            close(frequency[i, :n].sum() / 200, float(rank[field]))
        for j, criterion in enumerate(criteria):
            cell = mx[cohort, criterion]
            assert int(cell["n_generated_assumed"]) == 2000
            close(values[i, j], float(cell["value_pct"]))
            close(z[i, j], float(cell["normalized_score"]))
        for j, other in enumerate(order):
            cell = px[cohort, other]
            assert dominance[i, j] == (cell["dominates"] == "True")
            assert dominance[:, i].sum() == int(cell["n_dominators"])
            assert (not dominance[:, i].any()) == (cell["pareto_efficient"] == "True")


def table_paths(prefix, directory):
    return {kind: group(read(directory / f"figure08_{prefix}_{kind}_v2.csv"), "variant")
            for kind in ("metrics", "rankings", "pareto")}


def audit_rankings(order, objectives):
    results, historical, definitions = {}, {}, {}
    for prefix in ("scenario", "criteria", "ablation"):
        tables = table_paths(prefix, ARCHIVE)
        for variant, metrics_rows in tables["metrics"].items():
            criteria = list(dict.fromkeys(row["criterion"] for row in metrics_rows))
            definitions[variant] = criteria
            old_values = {(r[COHORT], r["criterion"]): float(r["value_pct"]) for r in metrics_rows}
            before = np.array([[old_values[cohort, criterion] for criterion in criteria] for cohort in order])
            previous = evaluate(before)
            check_saved(metrics_rows, tables["rankings"][variant], tables["pareto"][variant],
                        before, previous, criteria, order)
            after = np.array([[objectives[cohort][criterion] for criterion in criteria] for cohort in order])
            results[variant] = (after, evaluate(after))
            historical[variant] = (before, previous)
    # The release Pareto table resolves to the byte-identical tracked authority.
    frozen = {kind: group(read(directory / f"figure08_scenario_{kind}_v2.csv"), "variant")
              for kind, directory in (("metrics", SOURCE), ("rankings", SOURCE), ("pareto", ARCHIVE))}
    for variant in FIGURE_VARIANTS:
        after, computed = results[variant]
        check_saved(*(frozen[kind][variant] for kind in ("metrics", "rankings", "pareto")),
                    after, computed, definitions[variant], order)
    return definitions, results, historical


def verify_figure_sources(order, objectives, div, fractions, results):
    promoted = indexed(read(PAPER / "figures/promotion_history.csv"), "figure")
    for figure in ("figure6", "figure7"):
        row = promoted[figure]
        assert hashlib.sha256(Path(row["canonical_path"]).read_bytes()).hexdigest() == row["new_sha256"]
    approved = RELEASE / "generator_benchmark/layout_final"
    b = json.loads((approved / "figure6_annotation_clearance.json").read_bytes())["panels"]
    for panel, metric, count in zip(b, ("unique_formula_percent", "unique_formula_sg_percent"),
                                  ("n_unique_formula", "n_unique_formula_sg"), strict=True):
        assert panel["cohorts"] == order
        close(panel["values"], [float(div[c][metric]) for c in order])
        assert panel["labels"] == [f"{float(div[c][metric]):.1f}% ({div[c][count]}/{div[c]['n']})" for c in order]
    paths = RELEASE / "figure7_audit"
    a = indexed(read(paths / "panel_A_metrics_pct.csv"))
    b = indexed(read(paths / "panel_B_S1_scatter.csv"))
    c = indexed(read(paths / "panel_C_S1_rank_distribution_pct.csv"))
    d = indexed(read(paths / "panel_D_S1_top5_pct.csv"))
    _, (_, _, _, dominance, counts) = results["S1"]
    for i, cohort in enumerate(order):
        for metric in (QC, UNIQUE, A3D, ALN, UNION):
            close(float(a[cohort][metric]), objectives[cohort][metric])
        for metric in (QC, UNIQUE, A3D):
            close(float(b[cohort][metric]), objectives[cohort][metric])
        assert (b[cohort]["S1_pareto_efficient"] == "True") == (not dominance[:, i].any())
        close([float(c[cohort][f"rank_{n}_pct"]) for n in range(1, 11)], counts[i] / 200)
        assert int(d[cohort]["top5_count"]) == counts[i, :5].sum()
        close(float(d[cohort]["top5_pct"]), counts[i, :5].sum() / 200)
    with pymupdf.open(promoted["figure6"]["canonical_path"]) as doc:
        pdf6 = doc[0].get_text().replace("−", "-")
    heatmap = Counter(f"{fractions[c][k]:.1f}" for c in order for k in CLASSES)
    for base, adapted in zip(order[::2], order[1::2], strict=True):
        heatmap.update(f"{fractions[adapted][k] - fractions[base][k]:+.1f}" for k in CLASSES)
    pdf6_values = Counter(re.findall(r"(?<![\d.])[+-]?\d+\.\d(?![\d.%])", pdf6))
    assert not heatmap - pdf6_values, heatmap - pdf6_values
    for cohort in order:
        for metric, count in (("unique_formula_percent", "n_unique_formula"),
                              ("unique_formula_sg_percent", "n_unique_formula_sg")):
            label = f"{float(div[cohort][metric]):.1f}% ({div[cohort][count]}/{div[cohort]['n']})"
            assert label in pdf6, label
    with pymupdf.open(promoted["figure7"]["canonical_path"]) as doc:
        pdf7 = doc[0].get_text()
    pdf7_values = Counter(re.findall(r"(?<![\d.])\d+\.\d+%", pdf7))
    labels = Counter((f"{v:.4f}%" if 0 < v < .01 else f"{v:.2f}%")
                     for cohort in order for v in (float(a[cohort][k]) for k in (QC, UNIQUE, A3D, ALN, UNION)))
    labels.update(f"{float(d[c]['top5_pct']):.3f}%" for c in order)
    assert not labels - pdf7_values, labels - pdf7_values


def table(header, rows):
    return "\n".join("| " + " | ".join(row) + " |" for row in [header, ["---"] * len(header), *rows]) + "\n"


def write_table(stem, title, lead, sections, sources):
    text = f"# {title}\n\n{lead}\n\n"
    with (OUT / f"{stem}.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["Variant", *sections[0][2]])
        for name, description, headers, rows in sections:
            text += f"## {name}\n\n{description}\n\n" + table(headers, rows) + "\n"
            writer.writerows([[name, *row] for row in rows])
    (OUT / f"{stem}.md").write_text(text + sources + "\n", encoding="utf-8")


def result_cells(value, pos):
    _, scores, ranks, dominance, counts = value
    return ["Yes" if not dominance[:, pos].any() else "No", f"{scores[pos]:.4f}", str(ranks[pos]),
            f"{counts[pos, 0]/200:.3f}", f"{counts[pos, :5].sum()/200:.3f}"]


def exports(order, labels, objectives, div, old_div, fractions, old_fractions, excluded, definitions, results, history):
    rank_headers = ["Pareto-efficient", "Equal-weight score", "Rank", "First (%)", "Top 5 (%)"]
    lead = ("All yields use 2,000 generated structures per set and contributions from final QC-retained structures. "
            "Each criterion is maximized and min–max normalized across the ten sets. Equal-weight scores average the normalized values. "
            "Rank 1 is best. Frequencies use 20,000 Dirichlet weight vectors with all concentration parameters equal "
            "to one (seed 1984). One draw contributes 0.005 percentage points. FT means fine-tuned.")
    sections = []
    for variant in FIGURE_VARIANTS:
        chemical = definitions[variant][-1]
        description = {
            "S1": "The chemical objective sums the configured 3d atomic fractions over retained structures.",
            "S2": "The chemical objective sums the configured lanthanide atomic fractions over retained structures.",
            "S3": "The chemical objective counts retained structures with at least one configured 3d element or lanthanide. "
                  "A structure containing both groups is counted once.",
        }[variant]
        rows = []
        for i, c in enumerate(order):
            chemical_yield = objectives[c][chemical]
            fmt = ".4f" if 0 < chemical_yield < .01 else ".2f"
            rows.append([labels[c], f"{objectives[c][QC]:.2f}", f"{objectives[c][UNIQUE]:.2f}",
                         format(chemical_yield, fmt), *result_cells(results[variant][1], i)])
        sections.append((variant, description, ["Generated set", "QC retention (%)", "Unique formula yield (%)",
                                                  "Chemical yield (%)", *rank_headers], rows))
    write_table("table_s9_multiobjective_scenarios",
                "Table S9. Multiobjective scenarios for the ten generated sets",
                lead + " Figure 7A shows the five underlying yields. Figure 7B–D show the S1 Pareto front, rank "
                "distribution and top-five frequencies, respectively.", sections,
                "[Released inputs](../../reproduced/physical_evaluation/publication_release/source_tables/) · "
                "[Saved Pareto table](../../tables/figure_sources/figure8/figure08_scenario_pareto_v2.csv) · "
                "[Approved Figure 7](../figures/fig07_multiobjective.pdf)")

    sections = []
    for variant in ("A", "B", "C", "S1-2D", "S2-2D", "S3-2D"):
        criteria = [CRITERION_NAMES[key] if key in (QC, UNIQUE) else CRITERION_NAMES[key] + " yield"
                    for key in definitions[variant]]
        description = f"Objectives are {', '.join(criteria[:-1])} and {criteria[-1]}. "
        front = ~results[variant][1][3].any(axis=0)
        description += f"The Pareto front contains {front.sum()} sets."
        rows = [[labels[c], *result_cells(results[variant][1], i)] for i, c in enumerate(order)]
        sections.append((variant, description, ["Generated set", *rank_headers], rows))
    write_table("table_s10_multiobjective_sensitivity",
                "Table S10. Alternative chemical objectives and QC-retention sensitivity",
                lead + " The 2D variants remove the independent QC-retention objective while keeping the same "
                "QC filter and generation denominator for the two remaining yields. Presence yields count accepted "
                "structures with any member of the specified group. Atomic-content yields sum the atomic fractions "
                "for that group over accepted structures.", sections,
                "[Corrected composition inputs](../../reproduced/physical_evaluation/publication_release/composition_publication_dataset.csv) · "
                "[Historical criteria definitions](../../tables/figure_sources/figure8/figure08_criteria_metrics_v2.csv) · "
                "[Historical ablation definitions](../../tables/figure_sources/figure8/figure08_ablation_metrics_v2.csv) · "
                "[Numerical audit](sections_36_37_numerical_replacements.md)")

    rows = [[labels[c], div[c]["n"], div[c]["n_unique_formula"], f"{float(div[c]['unique_formula_percent']):.4f}",
             div[c]["n_unique_formula_sg"], f"{float(div[c]['unique_formula_sg_percent']):.4f}"] for c in order]
    text = "# Figure 6 numerical verification\n\n"
    text += "## Compound-class fractions within each QC-retained set (%)\n\n"
    text += "The ten named classes and the aggregate Other reproduce panel A. Other sums every remaining source class.\n\n"
    text += table(["Generated set", *CLASSES], [[labels[c], *[f"{fractions[c][k]:.4f}" for k in CLASSES]] for c in order])
    text += "\n## FT or Refined minus Base (percentage points)\n\n"
    pairs = list(zip(order[::2], order[1::2], strict=True))
    text += table(["Generator", *CLASSES], [[labels[a].removesuffix(" Base"),
                 *[f"{fractions[b][k]-fractions[a][k]:+.4f}" for k in CLASSES]] for a, b in pairs])
    text += "\n## Formula diversity within each QC-retained set\n\n"
    text += table(["Generated set", "QC retained", "Unique formulas", "Unique formulas (%)",
                   "Unique formula–space group pairs", "Unique pairs (%)"], rows)
    text += ("\nThe CrystalFormer FT exclusion was `" + excluded + "`. The two diversity counts "
             "stay fixed because both keys remain represented. The removed structure reduced the metal count by one. "
             "The percentages in panels C and D use the final retained count for each set.\n\n"
             "[Compound-class source](../../reproduced/physical_evaluation/publication_release/source_tables/fig06_compound_classes.csv) · "
             "[Diversity source](../../reproduced/physical_evaluation/publication_release/source_tables/fig06_diversity_summary.csv)\n")
    (OUT / "figure6_numerical_verification.md").write_text(text, encoding="utf-8")

    write_corrections(order, labels, objectives, div, old_div, fractions, old_fractions, definitions, results, history)


def write_corrections(order, labels, objectives, div, old_div, fractions, old_fractions, definitions, results, history):
    retention = [objectives[c][QC] for c in order]
    unique = [objectives[c][UNIQUE] for c in order]

    def ranks(values):
        assert len(set(values)) == len(values)
        return [sorted(values).index(v) + 1 for v in values]

    r = statistics.correlation(retention, unique)
    rho = statistics.correlation(ranks(retention), ranks(unique))
    old_r = statistics.correlation([int(old_div[c]["n"]) for c in order],
                                   [int(old_div[c]["n_unique_formula"]) for c in order])
    assert f"{r:.3f}" == f"{old_r:.3f}" == "0.845" and f"{rho:.3f}" == "0.915"
    text = ("# Numerical replacements for Sections 3.6 and 3.7\n\n"
            "The comparisons below use the historical figure-source tables and supplied scenario excerpt in Git. "
            "The full editable manuscript was unavailable for a line-by-line check. An arrow gives the historical "
            "value followed by the verified replacement.\n\n"
            "## Section 3.6 · Chemical diversity\n\n"
            "- **CrystalFormer Base.** Retained count remains 1,083. The 582 stoichiometry corrections are part "
            "of 750 formula-label changes. Unique reduced formulas go from **720 (66.48%) to 752 (69.44%)**. "
            "Unique formula–space group pairs go from **939 (86.70%) to 941 (86.89%)**. Class labels and shares remain the same.\n"
            "- **CrystalFormer FT.** Retained count goes from **1,380 to 1,379**. The 680 unique formulas and "
            "1,075 unique formula–space group pairs remain represented, including the excluded Co structure's "
            "keys. The corresponding fractions go from **49.28% to 49.31%** and **77.90% to 77.96%**. The metal "
            "count goes from 202 to 201.\n\n"
            "The table lists the affected Figure 6 class shares and adapted-minus-Base changes at audit precision. "
            "In the approved one-decimal annotations, CrystalFormer FT intermetallic share changes from 45.4% to 45.5%. "
            "The CrystalFormer intermetallic change goes from +16.5 to +16.6 pp, and the metal change goes from −9.8 to −9.9 pp. "
            "The CrystalFormer FT unique-pair fraction label changes from 77.9% to 78.0%.\n\n")
    base, ft = "crystalformer_baseline", "crystalformer_finetuned"
    text += table(["CrystalFormer class", "FT share (%)", "FT minus Base (pp)"], [
        [k.title() if k == "other" else k,
         f"{old_fractions[ft][k]:.4f} → {fractions[ft][k]:.4f}",
         f"{old_fractions[ft][k] - old_fractions[base][k]:+.4f} → {fractions[ft][k] - fractions[base][k]:+.4f}"]
        for k in CLASSES])
    text += ("\n[All Figure 6 values](figure6_numerical_verification.md)\n\n"
             "## Section 3.7 · Multiobjective analysis\n\n")
    changing_yields = {}
    for variant, criteria in definitions.items():
        old, _ = history[variant]
        after, _ = results[variant]
        for cohort in (base, ft):
            i = order.index(cohort)
            for j, criterion in enumerate(criteria):
                if abs(old[i, j] - after[i, j]) > 1e-10:
                    changing_yields[cohort, criterion] = old[i, j], after[i, j]
    assert len(changing_yields) == 5
    for (cohort, criterion), (old, new) in changing_yields.items():
        text += f"- **{labels[cohort]} {CRITERION_NAMES[criterion]}.** {old:.4f}% → {new:.4f}%.\n"
    text += ("\nThe table lists every change at the precision of Tables S9 and S10. All first-place "
             "frequencies, equal-weight ranks and Pareto memberships match the historical results within each "
             "of the nine variants.\n\n")
    changes = []
    for variant in results:
        _, current = results[variant]
        _, old = history[variant]
        np.testing.assert_array_equal(old[2], current[2])
        np.testing.assert_array_equal(old[3].any(axis=0), current[3].any(axis=0))
        np.testing.assert_array_equal(old[4][:, 0], current[4][:, 0])
        for i, cohort in enumerate(order):
            before, after = result_cells(old, i), result_cells(current, i)
            if before != after:
                changes.append([variant, labels[cohort], *[f"{before[j]} → {after[j]}" if before[j] != after[j] else "—"
                                                           for j in (1, 4)]])
    text += table(["Variant", "Generated set", "Equal-weight score", "Top 5 (%)"], changes)
    front = {v: ~computed[3].any(axis=0) for v, (_, computed) in results.items()}
    assert [int(front[v].sum()) for v in ("A", "B", "C", *FIGURE_VARIANTS)] == [5, 5, 7, 6, 4, 2]
    for v in FIGURE_VARIANTS:
        np.testing.assert_array_equal(front[v], front[v + "-2D"])
    refined = order.index("crysjepa_refined")
    assert [results[v][1][2][refined] for v in ("A", "B", "C")] == [7, 5, 4]
    mg, cd = [order.index(c) for c in ("mattergen_baseline", "concdvae_baseline")]
    assert [results[v][1][2][[mg, cd]].tolist() for v in ("S3", "S3-2D")] == [[2, 1], [1, 2]]
    text += ("\n## Historical claims verified on corrected data\n\n"
             f"- **QC retention versus unique-formula yield.** Pearson r changes from {old_r:.9f} to "
             f"{r:.9f} and rounds to **0.845** in both cases. Spearman ρ is {rho:.9f}, reported as **0.915**. "
             "Both measures compare the ten generated sets. Unique-formula yield shares a QC-retention component.\n"
             "- **Alternative objectives.** A → C still expands the Pareto front from **five to seven** sets "
             "and moves Crys-JEPA Refined from **seventh to fourth**. C adds Crys-JEPA Base and Refined to the "
             "five sets shared by A and B. B → C gives the same front expansion and a **fifth-to-fourth** change "
             "for Crys-JEPA Refined. S1 has six efficient sets.\n"
             "- **QC-retention ablation.** In S3, Con-CDVAE Base leads MatterGen Base "
             "(0.8874 and 0.8780). In S3-2D, MatterGen Base leads Con-CDVAE Base (0.8756 and 0.8312). "
             "Pareto membership is identical for each S1–S3 scenario and its 2D version.\n\n"
             "[Table S9](table_s9_multiobjective_scenarios.md) · "
             "[Table S10](table_s10_multiobjective_sensitivity.md) · "
             "[Historical scenario excerpt](../../reproduced/multiobjective/figure8/audit_2026-11-09/manuscript_excerpt_supplied.md) · "
             "[Audit and export script](../../scripts/analysis/audit_sections_36_37.py)\n")
    (OUT / "sections_36_37_numerical_replacements.md").write_text(text, encoding="utf-8")


def main():
    s1 = [row for row in read(SOURCE / "figure08_scenario_rankings_v2.csv") if row["variant"] == "S1"]
    labels = {row[COHORT]: row["label"] for row in s1}
    order = list(labels)
    objectives, *diversity = audit_diversity(order)
    definitions, results, previous = audit_rankings(order, objectives)
    verify_figure_sources(order, objectives, diversity[0], diversity[2], results)
    OUT.mkdir(parents=True, exist_ok=True)
    exports(order, labels, objectives, *diversity, definitions, results, previous)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    OUT = parser.parse_args().output_dir
    main()

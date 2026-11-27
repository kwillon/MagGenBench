"""Write the pilot report using the frozen manifest and computed result tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean

from mvpipeline.enrichment.standardized import read_csv
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR


def run(root):
    output = root / OUTPUT_DIR

    def load(name):
        return json.loads((output / name).read_bytes())

    reference = load("reference_manifest.json")
    stats = load("pilot_statistics.json")
    cost = load("computational_cost_estimate.json")
    source = load("dxmag_source_audit.json")
    formula_audit = load("dxmag_formula_unit_audit.json")
    formula = formula_audit["statistics"]
    main, complete = stats["main"], stats["complete_only"]
    protocol = stats["model_protocol"]
    pilot = cost["pilot"]
    a_rows = read_csv(output / "pilot_hull_mode_a.csv")[1]
    b_rows = read_csv(output / "pilot_hull_mode_b.csv")[1]
    paired = read_csv(output / "paired_mp_chgnet_energies.csv")[1]
    controls = stats["mp_stable_controls"]
    replay_max = max(abs(row["delta_eV_per_atom"]) for row in stats["candidate_replays"])
    control_max = max(abs(row["value_eV_per_atom"]) for row in controls if row["value_eV_per_atom"] is not None)
    conservation_max = [max(float(row["composition_residual"]) for row in rows if row["composition_residual"])
                        for rows in (a_rows, b_rows)]
    missing = sorted({item for row in a_rows
                      if row["calculation_status"] == "missing_elemental_reference"
                      for item in json.loads(row["missing_elemental_references"])})

    def results_line(label, result):
        agreement = result["threshold_agreement"]
        return (
            f"| {label} | {result['paired']} | {1000 * result['mae_eV_per_atom']:.2f} | "
            f"{1000 * result['median_absolute_eV_per_atom']:.2f} | "
            f"{1000 * result['mean_signed_b_minus_a_eV_per_atom']:+.2f} | {result['spearman']:.3f} | "
            f"{result['negative_percent_a']:.1f}% / {result['negative_percent_b']:.1f}% | "
            f"{agreement['25']:.1%} / {agreement['50']:.1%} / {agreement['100']:.1%} | "
            f"{result['decomposition_material_set_agreement']:.1%} |"
        )

    def energy_line(kind):
        diffs = [float(row["chgnet_minus_mp_eV_per_atom"]) for row in paired
                 if kind == "All" or row["run_type"] == kind]
        return f"| {kind} | {len(diffs):,} | {1000 * mean(diffs):+.2f} | {1000 * mean(map(abs, diffs)):.2f} |"

    lines = [
        "# Physical evaluation hull pilot",
        "",
        f"The manifest froze {main['rows']} primary candidates across ten cohorts and "
        f"{stats['diagnostic']['rows']} diagnostic rows before retrieval. Selection uses seed 1984, "
        "equal cohort allocation and balancing by chemical order and magnetic-element family. "
        "The four missing energies, four high-order cases and six metadata conflicts are diagnostics. "
        "Primary and diagnostic results are recorded separately.",
        "",
        "## Reference snapshot and energy alignment",
        "",
        f"MP database {reference['database_version']} returned {reference['reference_entries']:,} "
        f"entries from {reference['nonempty_subsystems']:,} nonempty systems. All "
        f"{reference['downloaded_subsystems']:,} exact subsystem queries completed. "
        f"The snapshot SHA-256 is `{reference['snapshot_sha256']}`. "
        "An empty query result establishes coverage of the query only. "
        f"The primary cases without unary references were missing {', '.join(missing)}.",
        "",
        f"CHGNet used checkpoint {protocol['checkpoint']} with SHA-256 `{protocol['checkpoint_sha256']}`. "
        f"CHGNet {protocol['chgnet']}, PyTorch {protocol['torch']} and pymatgen {protocol['pymatgen']} "
        f"ran static single points on CPU with the {protocol['graph_algorithm']} graph implementation. "
        f"All {len(stats['candidate_replays'])} frozen candidate controls matched within "
        f"{1e6 * replay_max:.2f} μeV/atom maximum absolute deviation. "
        "Mode A uses MP's selected GGA/GGA+U total energies with the stored corrections applied once. "
        "Mode B replaces the reference energies with checkpoint predictions on MP geometries and "
        "uses the same frozen candidate energies as A.",
        "",
        "| Run type | Paired reference structures | Mean CHGNet − MP, meV/atom | MAE, meV/atom |",
        "| --- | ---: | ---: | ---: |",
        *(energy_line(kind) for kind in ("All", "GGA", "GGA+U")),
        "",
        "The paired references reflect the budgeted sampling rule, which favors elemental phases "
        "and whole smaller systems. They are an alignment check. CHGNet 0.3.0 was trained on "
        "MP trajectories, so some reference materials and polymorphs may overlap that training set. "
        "Exact task-level overlap with MPtrj remains unknown.",
        "",
        "## Paired results",
        "",
        "| Main subset | Pairs | MAE | Median abs. diff. | Mean B − A | Spearman | Negative A / B | Agreement 25 / 50 / 100 meV | Decomp. agreement |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        results_line("All evaluable", main),
        results_line("Complete B", complete),
        "",
        "Differences are in meV/atom. Negative fractions use the raw signed distances. "
        "Thresholds use a strict less-than comparison on the nonnegative screening distances. "
        "Decomposition agreement compares sets of MP material IDs. Atomic-fraction weights and "
        "their maximum differences are retained in the result tables. Negative values are evidence "
        "of a model-to-reference discrepancy at that composition, with possible contributions "
        "from candidate geometry, prediction bias and limited phase coverage.",
        "",
        f"Mode A produced {main['a_status']['ok']} primary rows. Mode B produced "
        f"{main['b_status']['ok']} complete results within the downloaded scope and "
        f"{main['b_status']['approximate']} approximate results. Each mode retained "
        f"{main['a_status']['missing_elemental_reference']} missing-element and "
        f"{main['a_status']['pilot_complexity_limit']} high-order primary statuses. "
        "Systems with more than six elements were inventoried without building hulls in this pilot.",
        "",
        f"Using only cached MP-stable phases in mode B changes the paired median absolute distance "
        f"by {1000 * main['stable_only_sensitivity_median_absolute_eV_per_atom']:.2f} meV/atom "
        f"over {main['stable_only_sensitivity_pairs']} primary pairs. This is a sensitivity check "
        "inside the same sampled reference pool. Completeness of the MP-stable-only variant is "
        "recorded separately for each candidate.",
        "",
        "| Cohort | Main rows | Mode A ok | Mode B complete | Mode B approximate | Paired MAE, meV/atom |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        *(f"| {cohort} | {group['rows']} | {group['a_status'].get('ok', 0)} | "
          f"{group['b_status'].get('ok', 0)} | {group['b_status'].get('approximate', 0)} | "
          f"{1000 * group['mae_eV_per_atom']:.2f} |" for cohort, group in stats["cohorts"].items()),
        "",
        f"Mode A verified {len(controls)} MP-stable unary, binary and ternary controls. "
        f"The largest absolute distance among evaluated controls was {control_max:.2e} eV/atom. "
        f"Maximum composition/weight closure residuals for candidates were {conservation_max[0]:.2e} "
        f"in A and {conservation_max[1]:.2e} in B. The local Figure 4D data provide magnetic "
        "quantities only. A matched compatible DFT energy subset remains unavailable.",
        "",
        "## DXMag and metadata provenance",
        "",
        f"The NIMS 2025-06-17 archive has {source['columns']['total magnetization (muB/f.u.)']['negative']} "
        "negative values in the model target column. The target is signed net moment per formula "
        "unit under the source calculation's spin convention. A regression sign cannot assign "
        "orientation or ordering. The raw predictions and signed conversions are preserved. "
        f"All {formula['matching_published_composition_basis']:,} finite nonzero paired source "
        "records checked against the published formula basis satisfy cell moment = moment/f.u. × "
        "atoms per cell / atoms per published formula. "
        f"The largest observed residual was {formula_audit['maximum_absolute_cell_moment_residual_muB']:g} μB. "
        "The exact donor "
        "training-row subset and the extension of its formula convention to atypical or disordered "
        "benchmark compositions are still unverified. "
        "[NIMS DXMag archive](https://www.nims.go.jp/group/spintheory/database/versions/)",
        "",
        "The [composition impact report](composition_discrepancy_impact.md) quantifies the "
        "formula-diversity sensitivity and independently verifies the four isolated-atom failures.",
        "",
        "## Measured cost and full calculation plan",
        "",
        f"Retrieval took {pilot['mp_retrieval_seconds']:.1f} s and {pilot['mp_requests']} requests "
        "including release checks. "
        f"{pilot['successful_chgnet_predictions']:,} reference single points took "
        f"{pilot['sum_inference_seconds']:.1f} cumulative seconds. "
        f"Candidate phase-diagram scoring took {pilot['hull_scoring_seconds']:.1f} s. "
        "The CPU reference sample was limited to 80 sites per cell.",
        "",
        "For a full evaluation, first enumerate and deduplicate phase structures across the "
        "38,413 subsystem keys in a pinned bulk snapshot or batched export. Confirm elemental "
        "reference coverage, especially Yb, and budget high-order hulls separately. Benchmark "
        "inference by cell size and chemistry before using the pilot timings to estimate full "
        "cost. Freeze the complete source and energy caches before comparing generators. "
        "Where a full compatible pool is unavailable, report explicit coverage and distinguish "
        "the resulting approximate hull. Review the pilot and budget before scaling.",
        "",
    ]
    (output / "pilot_report.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    run(parser.parse_args().repo_root)

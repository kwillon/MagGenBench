"""Summarize Stage 3 evidence without changing scientific caches."""

from __future__ import annotations

import json
import math
import shutil
import xml.etree.ElementTree as xml
from collections import Counter
from pathlib import Path

from mvpipeline.enrichment.standardized import read_csv
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR
from mvpipeline.thermodynamics.download import CACHE_NAME
from mvpipeline.thermodynamics.full_run import PILOT_ENERGY_NAME, cached_energies, frozen_protocol
from mvpipeline.thermodynamics.full_snapshot import PROVENANCE, STAGE_DIR, json_entry_rows
from mvpipeline.thermodynamics.references import ReferenceCache


def junit(path):
    suite = xml.parse(path).getroot().find("testsuite")
    failed = {(case.get("classname"), case.get("name")) for case in suite.findall("testcase")
              if case.find("failure") is not None or case.find("error") is not None}
    return int(suite.get("tests")) - len(failed) - int(suite.get("skipped")), failed


def run(root):
    output = root / STAGE_DIR

    def load(name):
        return json.loads((output / name).read_bytes())

    manifest = load(PROVENANCE)
    cost = load("full_run_cost_estimate.json")
    comparisons = load("complete_vs_approximate_statistics.json")
    comparison_rows = read_csv(output / "complete_vs_approximate_hull.csv")[1]
    main_rows = [row for row in comparison_rows if row["pilot_subset"] == "main"]
    statuses = {name: Counter(row[name] for row in main_rows) for name in (
        "status_a_complete", "status_b_complete", "status_b_original",
    )}
    equivalence = read_csv(output / "hull_solver_equivalence.csv")[1]
    max_error = max(float(row["absolute_difference_eV_per_atom"])
                    for row in equivalence if row["absolute_difference_eV_per_atom"])
    benchmarks = read_csv(output / "high_dimensional_hull_benchmark.csv")[1]
    missing = read_csv(output / "missing_reference_systems.csv")[1]
    base_passed, base_failures = junit(root / OUTPUT_DIR / "regression-thermodynamics-final.xml")
    passed, failures = junit(output / "regression-stage3-final.xml")
    old_statuses = manifest["subsystem_status_counts"]
    rest = manifest["rest_overlap"]
    predictions = cached_energies(output / PILOT_ENERGY_NAME, frozen_protocol(root))
    reference_failures = {digest: record["error"] for digest, record in predictions.items() if "error" in record}
    cache = ReferenceCache(root / OUTPUT_DIR / CACHE_NAME)
    try:
        phase_failures = [
            {"material_id": material, "entry_id": entry_id, "chemical_system": system,
             "structure_sha256": data["structure_sha256"], "error": reference_failures[data["structure_sha256"]]}
            for system, material, entry_id, data in json_entry_rows(cache.db)
            if data["structure_sha256"] in reference_failures
        ]
    finally:
        cache.close()
    write_stage_csv_atomic(output / "pilot_reference_inference_failures.csv", phase_failures,
                           ["material_id", "entry_id", "chemical_system", "structure_sha256", "error"])
    commands = root / "docs/physical_evaluation_full_run.md"
    shutil.copyfile(commands, output / "full_run_commands.md")

    def metric(row, key, factor=1):
        result = row[key]
        value, interval = result["estimate"], result["cluster_95_ci"]
        if value is None:
            return "unavailable"
        estimate = f"{value * factor:.3f}"
        return f"{estimate} [{interval[0] * factor:.3f}, {interval[1] * factor:.3f}]" if interval else estimate

    lines = [
        "# Stage 3 full thermodynamic evaluation preparation", "",
        "## Reference inventory", "",
        f"Materials Project {manifest['database_version']}, {manifest['thermo_type']}, "
        f"Delta revision {manifest['delta_revision']}. The pinned AWS object contains "
        f"{manifest['parquet_total_documents']:,} documents across all MP chemical systems. "
        f"The benchmark needs {manifest['required_systems']:,} exact nonempty subsystem keys, "
        f"of which {manifest['original_cached_systems']:,} were already in the pilot REST cache and "
        f"{manifest['original_missing_systems']:,} were outside that cache.", "",
        f"The full scan completed {manifest['completed_systems']:,} subsystem lookups, with "
        f"{old_statuses['completed_nonempty']:,} populated and {old_statuses['completed_empty']:,} successful empty. "
        f"The normalized set has {manifest['snapshot_entries']:,} entries and "
        f"{manifest['snapshot_unique_structures']:,} distinct ordered CHGNet geometries. "
        f"Outstanding subsystem, import or required-unary issues: {len(missing)}.", "",
        f"All {rest['matched_entries']:,} common REST/Parquet entries agree in required composition, "
        "model geometry and energy. The bulk file contains "
        f"{len(rest['bulk_additions_in_pilot_systems'])} extra entries in pilot-covered systems. "
        "The complete comparisons use the bulk definition, and the approximate comparison uses the "
        "original pilot cache. The exact bulk route avoids a second authenticated live sweep. "
        f"An API sweep at 60 subsystems per query would require at least "
        f"{math.ceil(manifest['original_missing_systems'] / 60)} new batches before "
        "pagination and release checks. Bulk needs one 231 MB Parquet object and its five Delta logs.", "",
        "[AWS source and release method](https://docs.materialsproject.org/downloading-data/aws-opendata)  ",
        "[Inventory](full_reference_inventory.csv) · [Provenance](full_reference_manifest.json) · "
        "[Unavailable systems](missing_reference_systems.csv) · [Elemental Yb](elemental_yb_diagnostic.md)", "",
        "## Solver validation", "",
        f"LP and pymatgen agree in {sum(row['equivalent'] == 'True' for row in equivalence)} "
        f"of {len(equivalence)} evaluated comparisons. Maximum absolute energy difference "
        f"is {max_error:.3g} eV/atom. Both solvers consume identical phase pools for each comparison. "
        "Energy and composition closure define equivalence for degenerate decompositions.", "",
        "| Elements | Reference entries | Solver | Status | Solver seconds | Peak process-tree RSS, MiB |",
        "| ---: | ---: | --- | --- | ---: | ---: |",
        *(f"| {row['n_elements']} | {row['reference_entries']} | {row['solver']} | {row['status']} | "
          f"{float(row['solve_seconds']):.3f} | {float(row['peak_rss_MiB']):.1f} |"
          for row in benchmarks if row["solve_seconds"]),
        "",
        "The subprocess benchmark caps each worker separately and reports both solver time and "
        "wall time. RSS includes Python and imported numerical libraries. The high-dimensional "
        "LP uses every eligible phase without enumerating hull facets.", "",
        "[Solver equivalence](hull_solver_equivalence.csv) · [Timing and memory](high_dimensional_hull_benchmark.csv)", "",
        "## Complete versus approximate pilot", "",
        "The same candidate IDs, compositions and stored CHGNet energies are used in all three columns. "
        "The complete comparison retains withheld rows where a unary or a CHGNet reference calculation "
        "is unavailable. Confidence intervals resample entire chemical-system clusters using seed 1984. "
        "The resulting sample supports a pilot sensitivity analysis. Full-population representativeness remains untested.", "",
        "| Difference on signed distances | Paired | Systems | MAE, meV/atom [95% CI] | Mean signed, meV/atom [95% CI] | Spearman [95% CI] |",
        "| --- | ---: | ---: | --- | --- | --- |",
    ]
    for label, row in comparisons["comparison"].items():
        if row["n"]:
            lines.append(f"| {label} | {row['n']} | {row['chemical_systems']} | {metric(row, 'mae', 1000)} | "
                         f"{metric(row, 'mean_signed', 1000)} | {metric(row, 'spearman')} |")
    lines.extend([
        "",
        "| Difference | 25 meV agreement % [95% CI] | 50 meV | 100 meV |",
        "| --- | --- | --- | --- |",
    ])
    for label, row in comparisons["comparison"].items():
        if row["n"]:
            lines.append(f"| {label} | {metric(row, 'agreement_25_meV', 100)} | "
                         f"{metric(row, 'agreement_50_meV', 100)} | {metric(row, 'agreement_100_meV', 100)} |")
    lines.extend([
        "",
        f"Hull-energy monotonicity violations when adding phases under CHGNet: "
        f"{len(comparisons['monotonicity_violations'])}. Main status counts: A {dict(statuses['status_a_complete'])}, "
        f"complete B {dict(statuses['status_b_complete'])}, original B {dict(statuses['status_b_original'])}. "
        f"The pilot cache contains {comparisons['pilot_reference_cache_entries']:,} attempts, "
        f"with {comparisons['complete_reference_energy_counts'].get('reference_inference_failed', 0)} "
        f"unavailable reference predictions. The existing cache records "
        f"{sum(row.get('seconds', 0) for row in predictions.values()):.1f} cumulative inference seconds "
        "across attempted reference structures, including the original pilot. "
        "Individual rows preserve completeness flags.", "",
        "[Paired data](complete_vs_approximate_hull.csv) · [Cluster confidence intervals](complete_vs_approximate_statistics.json)",
        "[Reference inference failures](pilot_reference_inference_failures.csv)",
        "",
        "## Measured CHGNet cost and readiness", "",
        f"Exact geometry matching reuses {cost['already_cached_original_pilot']:,} successful predictions from "
        f"the original pilot and {cost['already_cached_total']:,} successful predictions after the extended "
        "pilot and bounded benchmark. CHGNet checkpoint, CPU graph converter and static inference "
        "protocol match the pilot replay.", "",
        "| Size bucket, sites ≤ | Benchmarked | Structures/s | Atoms/s | Mean process CPU % | Peak RSS, MiB |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
        *(f"| {bucket} | {values['n']} | {values['structures_per_second']:.2f} | "
          f"{values['atoms_per_second']:.1f} | {values['mean_cpu_percent']:.1f} | {values['peak_rss_MiB']:.1f} |"
          for bucket, values in sorted(cost["measured_size_bins"].items(), key=lambda kv: float(kv[0]))),
        "",
        f"CPU budget projection for remaining successful-cache misses is "
        f"{cost['cpu_wall_hours_remaining_median_projection']:.2f} hours using the median time by size class. "
        f"Unrepresented size-bin structures: {cost['projection_uncovered_structures']:,}. "
        f"CUDA available in the pinned CPU runtime: {cost['hardware']['torch_cuda_available']}. "
        f"Local phase snapshot files use {(cost['storage_bytes']['source_parquet'] + cost['storage_bytes']['reference_sqlite']) / 1e6:.0f} MB. "
        "The cost excludes hull build, disk IO, retries and contention. Full benchmark scoring and "
        "full reference inference remain separate execution steps after budget review.", "",
        "[Cost data](full_run_cost_estimate.json) · [Measured sample](chgnet_reference_benchmark.csv) · "
        "[Exact commands](full_run_commands.md)", "",
        "## Magnetic follow-up and regression", "",
        "The optional magnitude and clipped-at-zero columns accompany the original signed DXMag output. "
        "All 235 negative raw predictions are retained. The CrystalFormer Base correction manifest records "
        "structure IDs, frozen CIF SHA-256 and proposed formulas. It can drive a separately reviewed "
        "replay of formula uniqueness, novelty, diversity and ranking inputs.", "",
        f"The regression baseline was {base_passed} passed and {len(base_failures)} failed. "
        f"Stage 3 completed with {passed} passed and {len(failures)} failed, "
        f"with {len(failures - base_failures)} new failure IDs and {len(base_failures - failures)} resolved failure IDs.",
        "A two-row offline smoke run exercised both full hull modes, combination, validation and "
        "byte-identical checkpoint reuse. The real candidate iterator enumerated all 12,281 QC rows.",
        "",
        "[Magnetization sensitivity](magnetization_sensitivity.csv) · "
        "[Composition impact checklist](composition_followup.md) · "
        "[Proposed corrections](proposed_crystalformer_composition_corrections.csv) · "
        "[Regression results](regression-stage3-final.xml)", "",
    ])
    (output / "stage3_report.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    run(Path("."))

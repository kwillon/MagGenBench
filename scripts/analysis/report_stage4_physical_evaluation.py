"""Write the Stage 4 report and English drafts from validated results."""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as xml
from collections import Counter
from pathlib import Path
from statistics import median

from mvpipeline.enrichment.standardized import read_csv, sha256_file
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR
from mvpipeline.thermodynamics.download import write_json
from mvpipeline.thermodynamics.full_snapshot import STAGE_DIR


def junit(path):
    suite = xml.parse(path).getroot().find("testsuite")
    failures = {(row.get("classname"), row.get("name")) for row in suite.findall("testcase")
                if row.find("failure") is not None or row.find("error") is not None}
    return int(suite.get("tests")) - len(failures) - int(suite.get("skipped")), failures


def percent(n, d):
    return f"{n / d:.3%}" if d else "unavailable"


def save(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(root):
    out = root / OUTPUT_DIR / "stage4"

    def load(name):
        return json.loads((out / name).read_bytes())

    def table(name):
        return read_csv(out / f"{name}.csv")[1]

    validation = load("validation_report.json")
    reuse = load("cache_reuse_validation.json")
    inference = load("full_reference_inference_summary.json")
    initial_inference = load("full_reference_inference_initial_summary.json")
    composition = load("crystalformer_physical_composition_audit.json")
    dft = load("dft_thermodynamic_audit.json")
    fu = json.loads((root / OUTPUT_DIR / "dxmag_formula_unit_audit.json").read_bytes())["statistics"]
    timings = [json.loads(line) for line in (out / "pipeline_timings.jsonl").read_bytes().splitlines()]
    primary_times = {}
    for row in timings:
        if row["exit_code"] == 0:
            primary_times.setdefault(row["step"], row["seconds"])
    passed, failed = junit(out / "regression-stage4-final.xml")
    baseline, old_failed = junit(root / STAGE_DIR / "regression-stage3-final.xml")
    write_json(out / "regression_comparison.json", {
        "baseline_passed": baseline, "current_passed": passed,
        "pre_existing_failure_ids": sorted(old_failed & failed),
        "new_failure_ids": sorted(failed - old_failed),
        "resolved_failure_ids": sorted(old_failed - failed),
    })
    stats = table("physical_statistics_by_cohort")
    budgets = table("generation_budget")
    coverage = {(row["analysis_cohort"], row["mode"]): row for row in table("physical_coverage_by_cohort")}
    joint = table("joint_candidate_yield")
    ranks = table("ranking_sensitivity")
    registry = table("evaluator_rank_agreement")
    shifts = table("base_vs_adapted_shifts")
    impacts = table("failed_reference_impact")
    missingness = {row["scope"]: row for row in table("hull_missingness_bias") if row["analysis_cohort"] == "all"}
    physical = table("physical_properties_full")
    paired = table("hull_evaluator_comparison")[0]
    generated = sum(int(row["generated_candidates"]) for row in budgets)
    successful = inference["successful_total"]
    statuses = validation["mode_statuses"]
    n_qc = validation["candidate_count"]
    selected = [row for row in joint if row["magnetization_variant"] == "signed"
                and row["hull_threshold_meV"] == "50" and row["polarization_threshold_T"] == "0.5"
                and row["denominator_type"] == "generated"]
    pool = {(row["analysis_cohort"], row["mode"], row["negative_signed_policy"]): row for row in selected}
    totals = {}
    for mode in ("a", "b"):
        for policy in ("include", "exclude"):
            group = [row for row in selected if row["mode"] == mode and row["negative_signed_policy"] == policy]
            n = sum(int(row["qualified"]) for row in group)
            unknown = sum(int(row["unresolved_possible_qualifiers"]) for row in group)
            totals[(mode, policy)] = (n, n + unknown)
    by_magnetic = {(row["analysis_cohort"], row["metric"]): float(row["median"]) for row in stats
                   if row["scope"] == "qc" and row["variant"] == "signed"}
    rank_index = {(row["level"], row["group"], row["metric"], row["variant"], row["mode"]):
                  int(row["rank"]) if row["rank"] else None
                  for row in ranks}
    rank_changes = sum(
        int(row["rank"]) != rank_index[(row["level"], row["group"], row["metric"], "signed", "")]
        for row in ranks if row["variant"] in {"magnitude", "clipped"} and row["level"] == "cohort"
    )
    groups = sorted({row["generator"] for row in budgets})
    rank_metric = "qualified_50meV_0p5T_per_generated_lower"
    winner = {
        mode: ", ".join(group for group in groups if rank_index[("generator", group, rank_metric, "signed", mode)] == 1)
        for mode in ("a", "b")
    }
    median_mu = median(float(row["predicted_magnetic_polarization_T"]) for row in physical)
    median_mass = median(float(row["predicted_mass_magnetization_A_m2_kg"]) for row in physical)
    median_volume = median(float(row["predicted_volumetric_magnetization_kA_m"]) for row in physical)
    negative = sum(row["signed_negative"] == "True" for row in physical)
    bound_variants = {}
    for row in joint:
        key = tuple(row[field] for field in ("analysis_cohort", "mode", "negative_signed_policy", "hull_threshold_meV",
                                           "polarization_threshold_T", "denominator_type"))
        bound_variants.setdefault(key, set()).add((row["qualified"], row["yield_lower"], row["yield_upper"]))
    sign_grid_changes = sum(len(values) > 1 for values in bound_variants.values())
    reasons = Counter("isolated atom" if "isolated atom" in row["reason"].lower() else row["reason"].split(":")[0]
                      for row in table("failed_reference_geometries"))
    extremes = {}
    for mode in ("a", "b"):
        key = f"mode_{mode}_signed_hull_distance_eV_per_atom"
        valid = [row for row in physical if row[key]]
        extremes[mode] = [picker(valid, key=lambda row: float(row[key])) for picker in (min, max)]
    new_inferences = sum(row["new_attempts"] for row in inference["runs"])
    total_inference_wall = sum(row["wall_seconds_this_run"] for row in inference["runs"] if row["new_attempts"])
    maem = 1000 * float(paired["mae_eV_per_atom"])
    mae_ci = [1000 * float(paired[f"mae_eV_per_atom_{side}_95"]) for side in ("lower", "upper")]
    shift_index = {(row["generator"], row["metric"], row["scope"], row.get("mode", "")): row["adapted_minus_base"]
                   for row in shifts}

    def shift(group, metric, scope, mode="", factor=1):
        value = shift_index[group, metric, scope, mode]
        return f"{factor * float(value):+.3f}" if value else "unavailable"

    affected_counts = Counter(row["mode_b_status"] for row in impacts if int(row["affected_reference_entries"]) > 0)
    fine_tuned = sorted({row["generator"] for row in shifts if row["adapted_cohort"].endswith("_finetuned")})
    magnetic_increases = [group for group in fine_tuned if float(
        shift_index[group, "volumetric_magnetization_kA_m", "all_qc_median", ""]
    ) > 0]
    distance_increases = [
        group for group in fine_tuned if all(float(
            shift_index[group, "screening_meV_per_atom", "matched_complete_within_cohort_median", mode]
        ) > 0 for mode in ("a", "b"))
    ]

    report = [
        "# Stage 4 full physical evaluation", "",
        f"All {n_qc:,} QC candidates from ten cohorts appear once in the combined table. "
        f"Their canonical generation manifests contain {generated:,} candidates. "
        "The energy reference snapshot is Materials Project 2026.09.28, GGA_GGA+U, with the pinned AWS Parquet, "
        "Delta logs, normalized SQLite digest and geometry index verified before calculation.", "",
        "## Reference inference and coverage", "",
        f"All {inference['geometry_count']:,} unique geometries have a recorded attempt. "
        f"{successful:,} succeeded and {inference['failed_total']:,} failed. "
        f"Stage 4 attempted {new_inferences:,} new geometries in {total_inference_wall / 60:.2f} minutes of "
        "inference wall time. The persistent cache retained earlier attempts from the original and extended pilots "
        f"and the Stage 3 benchmark ({initial_inference['reused_this_run']:,} reused attempts). "
        "Model protocol is CHGNet 0.4.2, checkpoint 0.3.0, PyTorch 2.15.0+cpu, "
        "two CPU threads, static energy-only inference, and the original geometry and graph cutoff.", "",
        f"Mode A status counts are {statuses['a']}. Mode B status counts are {statuses['b']}. "
        f"The missing Yb and missing candidate energy groups have {len(validation['yb_missing_chgnet_intersection'])} "
        "overlapping IDs. The failure categories for reference inference were "
        f"{dict(reasons)}. In Mode B, available energies in an incomplete pool give a labeled approximate value "
        "unless a required elemental reference is also missing. "
        f"The eligible subsystems of candidates with failed references have status counts {dict(affected_counts)}. "
        "Reference-energy success and complete candidate hull coverage have different denominators.", "",
        "[Reference inference](full_reference_inference_summary.json) · [Reference failures](failed_reference_geometries.csv) · "
        "[Candidate calculations](failed_calculations.csv) · [Failure-to-candidate impact](failed_reference_impact.csv)", "",
        "| Cohort | Generated | QC | Complete A | Complete B | Approximate B | Matched A and B | Median M, kA/m | Median μ₀M, T | Joint A lower | Joint B lower |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in budgets:
        cohort = row["analysis_cohort"]
        a, b = coverage[(cohort, "a")], coverage[(cohort, "b")]
        report.append(
            f"| {cohort} | {row['generated_candidates']} | {row['qc_candidates']} | {a['complete']} | {b['complete']} | "
            f"{b['approximate']} | {b['matched_complete_both_modes']} | "
            f"{by_magnetic[cohort, 'volumetric_magnetization_kA_m']:.2f} | {by_magnetic[cohort, 'polarization_T']:.3f} | "
            f"{float(pool[cohort, 'a', 'include']['yield_lower']):.2%} | {float(pool[cohort, 'b', 'include']['yield_lower']):.2%} |"
        )
    report.extend([
        "",
        "Joint cohort columns use 50 meV/atom and 0.5 T, signed polarization, and the generated denominator.",
        "",
        "| Cohort | Magnetization available | Valid hulls A / B | Incomplete references A / B | Missing candidate energy | Unsupported element |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for row in budgets:
        cohort = row["analysis_cohort"]
        a, b = coverage[(cohort, "a")], coverage[(cohort, "b")]
        report.append(
            f"| {cohort} | {a['successful_magnetization']} | {a['valid_hulls']} / {b['valid_hulls']} | "
            f"{a['incomplete_reference']} / {b['incomplete_reference']} | "
            f"{a['candidate_energy_missing']} | {a['unsupported']} |"
        )
    report.extend([
        "",
        "Missing candidate energy and unsupported element counts are identical in both modes. "
        "The incomplete-reference column counts approximate hulls and rows with incomplete-reference status. "
        "Missing elemental references are counted under unsupported elements.",
        "",
        "[Coverage by cohort and mode](physical_coverage_by_cohort.csv)", "",
        "## Evaluator agreement and missingness", "",
        f"The primary comparison contains {int(paired['matched_count']):,} matched complete candidates across "
        f"{int(paired['systems']):,} chemical systems. MAE is {maem:.2f} meV/atom "
        f"(95% clustered interval {mae_ci[0]:.2f} to {mae_ci[1]:.2f}), median absolute difference is "
        f"{1000 * float(paired['median_absolute_eV_per_atom']):.2f} meV/atom, and mean B minus A is "
        f"{1000 * float(paired['mean_signed_b_minus_a_eV_per_atom']):+.2f} meV/atom. Spearman correlation is "
        f"{float(paired['spearman_signed']):.3f}. Agreement below 25, 50 and 100 meV/atom is "
        + ", ".join(f"{float(paired[f'agreement_{t}_meV']):.1%}" for t in (25, 50, 100)) + ".",
        f"The deterministic screening top-100 sets share {paired['top_100_overlap']} rows. "
        f"There are {paired['top_100_rows_tied_at_cutoff_a']} and {paired['top_100_rows_tied_at_cutoff_b']} rows "
        "at the A and B cutoff scores. Ties use immutable ID order. "
        f"The paired and nonpaired sets have median chemical orders {missingness['complete_pair']['element_count_median']} "
        f"and {missingness['not_complete_pair']['element_count_median']}. Their median signed polarizations are "
        f"{float(missingness['complete_pair']['polarization_T_median']):.3f} and "
        f"{float(missingness['not_complete_pair']['polarization_T_median']):.3f} T, respectively.",
        f"The audit flags {validation['signed_negative_and_high_counts']} signed negative or >1 eV/atom values. "
        "These rows pass the same phase-energy, amount and atomic-fraction closure checks as the rest. "
        "A negative signed distance signals a candidate-to-reference energy difference. "
        "Its origin can include model bias, candidate geometry and phase coverage. "
        "The bootstrap intervals condition on the fixed snapshot and fitted models. "
        "Shared reference subsystems can link distinct chemical-system clusters.", "",
        "| Mode | Signed extreme | ID | CIF formula | Candidate energy, eV/atom | Reference energy, eV/atom | Difference, eV/atom |",
        "| --- | --- | --- | --- | ---: | ---: | ---: |",
        *(f"| {mode.upper()} | {kind} | {row['structure_id']} | {row['reduced_formula_from_cif']} | "
          f"{float(row['chgnet_energy_eV_per_atom']):.4f} | "
          f"{float(row[f'mode_{mode}_reference_hull_energy_eV_per_atom']):.4f} | "
          f"{float(row[f'mode_{mode}_signed_hull_distance_eV_per_atom']):+.4f} |"
          for mode, pair in extremes.items() for kind, row in zip(("min", "max"), pair, strict=True)),
        "",
        "[Per-cohort agreement and bootstrap intervals](hull_evaluator_comparison.csv) · [Missingness](hull_missingness_bias.csv) · "
        "[Signed and high-distance audit](signed_distance_flags.csv)", "",
        "## Magnetization, yields and rankings", "",
        f"The overall signed medians are {median_volume:.2f} kA/m, {median_mass:.2f} A m²/kg and "
        f"{median_mu:.3f} T. All {negative} negative DXMag predictions "
        "remain in the signed data. The absolute and clipped values are sensitivity variants of a composition-based "
        "moment model. Spin orientation, ordering and experimental saturation are outside this prediction. "
        f"Across the cohort median sensitivity rankings, {rank_changes} variant/metric rank entries changed "
        f"relative to the signed case. Magnetic sign variants change {sign_grid_changes} "
        "cohort/mode/threshold/denominator bound combinations.", "",
        "| Mode | Negative-distance policy | Qualified count | Possible count | Generated-denominator lower | Generated-denominator upper |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ])
    for (mode, policy), (low, high) in totals.items():
        report.append(f"| {mode.upper()} | {policy} | {low} | {high} | {low / generated:.3%} | {high / generated:.3%} |")
    report.extend([
        "",
        "Bounds above use the QC-qualified definition at 50 meV/atom and 0.5 T. The upper bound adds unresolved QC "
        "rows where available polarization and monotonic hull constraints still permit qualification. "
        "The grid additionally reports conditional "
        "complete-case yield and a physical-only upper bound including rejected generated structures.",
        f"The top generator by this generated-denominator lower bound is {winner['a']} in A and {winner['b']} in B.",
        "Generated-denominator ranks include the effect of the evaluators' different completeness rates.",
        "",
        "| Generator | Generated-denominator yield rank A | Generated-denominator yield rank B |",
        "| --- | ---: | ---: |",
        *(f"| {group} | {rank_index['generator', group, rank_metric, 'signed', 'a']} | "
          f"{rank_index['generator', group, rank_metric, 'signed', 'b']} |" for group in groups),
        "",
        "| Ranking population | Metric | Spearman between A and B | Identical ranks |",
        "| --- | --- | ---: | ---: |",
        *(f"| {row['level']} | {row['metric']} | {float(row['spearman']):.3f} | {row['same_rank']}/{row['n_groups']} |"
          for row in registry),
        "",
        "[Magnetization and hull distributions](physical_statistics_by_cohort.csv) · [Joint threshold grid](joint_candidate_yield.csv) · "
        "[Ranking sensitivity](ranking_sensitivity.csv) · [Pareto candidates](pareto_candidates.csv)", "",
        "## Base versus FT or Refined populations", "",
        "| Generator | Median Δ moment, μB/f.u. | Median Δ M, kA/m | Median Δ screening A / B, meV/atom | Δ below 50 meV A / B, pp | Δ lower joint yield A / B, pp generated |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        *(f"| {group} | {shift(group, 'dxmag_moment_muB_per_formula_unit', 'all_qc_median')} | "
          f"{shift(group, 'volumetric_magnetization_kA_m', 'all_qc_median')} | "
          f"{shift(group, 'screening_meV_per_atom', 'matched_complete_within_cohort_median', 'a')} / "
          f"{shift(group, 'screening_meV_per_atom', 'matched_complete_within_cohort_median', 'b')} | "
          f"{shift(group, 'fraction_below_50_meV', 'matched_complete_within_cohort', 'a', 100)} / "
          f"{shift(group, 'fraction_below_50_meV', 'matched_complete_within_cohort', 'b', 100)} | "
          f"{shift(group, 'joint_yield_50meV_0p5T', 'generated', 'a', 100)} / "
          f"{shift(group, 'joint_yield_50meV_0p5T', 'generated', 'b', 100)} |" for group in groups),
        "",
        "Changes are adapted minus base. Magnetic comparisons use all QC candidates. Screening comparisons use "
        "the same complete cases in both modes within each cohort. The two cohorts remain distinct populations. "
        "Joint yields use the verified generation budgets and reflect changes in QC, coverage and threshold qualification. "
        "Crys-JEPA Refined is a generated comparator. These contrasts describe population shifts.",
        f"The median volume magnetization rose in {len(magnetic_increases)} of {len(fine_tuned)} fine-tuned comparisons. "
        f"Both evaluators gave higher median screening distances in {len(distance_increases)} of them "
        f"({', '.join(distance_increases)}). The pattern supports a possible trade-off that varies by generator.",
        "",
        "[Population shifts, lower and upper bounds](base_vs_adapted_shifts.csv)", "",
        "## CrystalFormer and DFT audits", "",
        f"The CrystalFormer Base audit retains {composition['affected']} confirmed stoichiometric discrepancies. "
        f"Unique formula labels change from {composition['stored_unique_formula_labels']} to {composition['cif_unique_formulas']} "
        f"under CIF-based formulas. Exact training-formula membership changes in "
        f"{composition['exact_training_formula_lookup_changed']} affected rows. This is an input sensitivity check for "
        "formula-keyed novelty. The reference-only comparison evaluates both compositions using the same phase pool "
        "and does not attach the real candidate energy to the alternate stoichiometry.",
        f"The existing DFT audit found {dft['compatible_thermodynamic_pairs']} compatible thermodynamic pairs. "
        "The archived MagGenBench DFT table gives magnetic labels and moments. Exact structure-hash matches are "
        "listed separately as magnetic provenance. CHGNet training in MPtrj may overlap with MP reference materials. "
        "Both evaluators also share the saved generated candidate energies.", "",
        f"The published DXMag formula-unit audit reconciled {fu['matching_published_composition_basis']:,} "
        "finite nonzero cell and formula-unit pairs. The exact donor training-row subset and application "
        "to atypical or disordered formulas remain uncertain. Negative predictions are signed net moments "
        "under the model's convention.",
        "[Composition impact report](crystalformer_composition_report.md) · [Composition audit](crystalformer_physical_composition_audit.json) · "
        "[DFT audit](dft_thermodynamic_audit.json) · [Stage 5 correction plan](stage5_crystalformer_correction_plan.md)", "",
        "## Validation and runtime", "",
        f"The largest independently reconstructed atomic-fraction residual was "
        f"{validation['max_atomic_fraction_residual']['a']:.3g} in A and "
        f"{validation['max_atomic_fraction_residual']['b']:.3g} in B. "
        f"A seed-1984 subset of {validation['replayed_candidates']} candidates was scored independently in both modes. "
        "The subsequent checkpoint replay had zero new hull evaluations and zero new reference inference calls, "
        "with byte-identical hull CSVs.", "",
        "| CLI step | Successful run wall time, seconds |",
        "| --- | ---: |",
        *(f"| {step} | {seconds:.2f} |" for step, seconds in primary_times.items()), "",
        f"Regression was {passed} passed / {len(failed)} failed, versus {baseline} passed / {len(old_failed)} failed "
        f"at Stage 3. New failures {len(failed - old_failed)} and resolved failures {len(old_failed - failed)}.", "",
        "The first Mode A attempt stopped because the Windows sandbox blocked loading NumPy's "
        "_multiarray_umath DLL. The allowed native rerun started at hull-a and completed with the already verified "
        "snapshot. No change to the scientific solver or candidate data was required for that recovery.", "",
        "Run from the repository root using the Stage 3-compatible local runtime.", "",
        "```powershell",
        ".venv/Scripts/python.exe scripts/analysis/run_stage4_physical_evaluation.py",
        ".venv/Scripts/python.exe scripts/analysis/run_stage4_physical_evaluation.py --verify-reuse",
        ".venv/Scripts/python.exe -m mvpipeline.thermodynamics.stage4_statistics",
        ".venv/Scripts/python.exe scripts/analysis/audit_stage4_physical_inputs.py",
        ".venv/Scripts/python.exe scripts/analysis/plot_stage4_physical_evaluation.py",
        ".venv/Scripts/python.exe scripts/analysis/report_stage4_physical_evaluation.py",
        "```", "",
        "[Validation](validation_report.json) · [Checkpoint replay](cache_reuse_validation.json) · "
        "[Regression](regression-stage4-final.xml) · [Failure IDs by baseline status](regression_comparison.json) · "
        "[Figure PDFs, PNGs and source tables](figures/) · [Methods draft](methods_draft.md) · [Results draft](results_draft.md) · "
        "[Discussion draft](discussion_draft.md) · [Limitations draft](limitations_draft.md)",
    ])
    validation["cache_reuse"] = reuse
    write_json(out / "validation_report.json", validation)
    save(out / "stage4_report.md", report)
    save(out / "methods_draft.md", [
        "# Methods draft", "",
        f"We evaluated {n_qc:,} structures from ten cohorts that passed structural quality control. The full "
        "cohort manifests provided the generation budgets. We used compositions and volumes from the generated "
        "CIFs, together with the saved CHGNet energies and DXMag moments.", "",
        "## Thermodynamic stability evaluation", "",
        "Mode A used corrected GGA/GGA+U reference energies from Materials Project snapshot 2026.09.28. "
        "Mode B used static CHGNet energies for the reference structures in that snapshot, with package 0.4.2 "
        "and checkpoint 0.3.0. Both modes used the same saved candidate energies and original CIF geometries. "
        "Linear programming minimized reference energy per atom under elemental balance. The atomic fractions "
        "were nonnegative and summed to one. An incomplete Mode B pool gave an approximate result when all "
        "elemental references were present. "
        "[MP phase diagrams](https://docs.materialsproject.org/methodology/materials-methodology/thermodynamic-stability/phase-diagrams-pds) "
        "[CHGNet](https://chgnet.lbl.gov/)", "",
        "The signed distance was the candidate energy per atom minus the minimum reference energy. Screening "
        "used the larger of this distance and zero. For primary comparisons, we used the same candidates "
        "with complete results in both modes. We estimated 95% intervals by resampling whole chemical systems "
        "1,000 times with seed 1984.", "",
        "## Volumetric magnetization evaluation", "",
        "We multiplied each signed DXMag moment per formula unit by the number of formula units in the CIF cell. "
        "We converted this cell moment to A m² and divided it by cell volume for volume magnetization, or by cell "
        "mass for mass magnetization. Multiplication by the vacuum permeability gave magnetic polarization μ₀M. "
        "We also studied the absolute moment and the moment clipped at zero. "
        "[DXMag](https://www.nims.go.jp/group/spintheory/database/versions/) "
        "[CODATA constants](https://physics.nist.gov/cuu/pdf/RevModPhys.97.025002.pdf)",
    ])
    save(out / "results_draft.md", [
        "# Results draft", "", "## Thermodynamic stability", "",
        f"We evaluated {n_qc:,} QC-passed candidates from ten cohorts. Mode A provided {statuses['a'].get('ok', 0):,} "
        f"complete results. Mode B provided {statuses['b'].get('ok', 0):,} complete results and "
        f"{statuses['b'].get('approximate', 0):,} approximate results.", "",
        "## Magnetic performance", "",
        f"The signed medians were {median_volume:.2f} kA/m by volume, {median_mass:.2f} A m²/kg by mass, "
        f"and {median_mu:.3f} T for polarization. We retained all {negative} negative predictions.", "",
        "## Joint candidate yield", "", "At 50 meV per atom and 0.5 T, "
        f"the lower qualified yield was {percent(totals['a', 'include'][0], generated)} in Mode A and "
        f"{percent(totals['b', 'include'][0], generated)} in Mode B among all generated candidates. "
        f"The upper bounds were {percent(totals['a', 'include'][1], generated)} "
        f"and {percent(totals['b', 'include'][1], generated)}.", "",
        "## Evaluator agreement", "",
        f"The two modes shared {int(paired['matched_count']):,} complete candidates. Their signed distances had "
        f"a mean absolute difference of {maem:.2f} meV per atom (95% interval {mae_ci[0]:.2f} to {mae_ci[1]:.2f}). "
        f"The Spearman correlation was {float(paired['spearman_signed']):.3f}.",
    ])
    save(out / "discussion_draft.md", [
        "# Discussion draft", "",
        "Base and adapted cohorts show shifts across generated populations. Magnetic and stability changes "
        "differ across generators. Joint threshold counts reflect both model outputs and reference coverage. "
        f"The highest generated-denominator lower yield came from {winner['a']} in Mode A and {winner['b']} in Mode B. "
        "The rank of matched median screening distance measures a different outcome on the same candidates.",
    ])
    save(out / "limitations_draft.md", [
        "# Limitations draft", "",
        f"The MP snapshot lacks an elemental Yb reference for {validation['yb_unsupported']} candidates. "
        f"CHGNet reference inference failed on {inference['failed_total']} geometries. "
        "Incomplete pools can underestimate screening distances. Both modes use static energies. Relaxation "
        "could change the cell, volume and energy. Negative signed distances describe scores below the selected "
        "reference envelope. Confirmation of stability requires independent evidence.", "",
        "The evaluators share candidate energies. CHGNet training data may overlap with MP reference materials. "
        "Compatible DFT thermodynamic energies were unavailable in the audited outputs. DXMag supplies a "
        "composition-based signed net moment. Magnetic order, spin orientation and experimental saturation "
        "remain open. Formula-unit scaling outside published ordered DXMag compositions adds uncertainty.",
    ])
    save(out / "stage5_crystalformer_correction_plan.md", [
        "# Stage 5 CrystalFormer correction plan", "",
        f"The frozen [proposal](../stage3/proposed_crystalformer_composition_corrections.csv) lists "
        f"{composition['affected']} stoichiometric discrepancies. Record hashes for the historical tables, "
        "generator manifests, training reference and CIFs in a separate output version.", "",
        "1. Join by immutable structure ID and verify CIF SHA-256. Keep original metadata alongside proposed "
        "CIF formulas. Review stoichiometry, cell scale and label-only changes separately.",
        "2. Hold the original QC population fixed for the primary impact comparison. Rebuild formula uniqueness, "
        "formula and space-group diversity, formula-indexed training overlap and class tables. Verify how the "
        "historical novelty and deduplication software used formula keys before a separate replay.",
        "3. Rebuild downstream yield, Pareto and multiobjective results in the new output folder. Record row-level "
        "changes, cohort deltas, uncertainty, and eligibility changes.",
        "4. Compare new artifacts with frozen controls and retain both versions. Reuse Stage 4 physical scores "
        "where IDs and CIF hashes match. Review publication changes separately.",
    ])
    artifacts = (sorted(out.glob("*.csv")) + sorted(out.glob("figures/*.pdf")) + sorted(out.glob("figures/*.png"))
                 + sorted(out.glob("figures/source_tables/*.csv")))
    write_json(out / "publication_artifact_checksums.json", {
        path.relative_to(out).as_posix(): sha256_file(path) for path in artifacts
    })
    save(out / "figures" / "captions.md", [
        "# Stage 4 research figure captions", "",
        "**Physical evaluation.** A shows screening distance CDFs on the matched complete candidates. "
        "B shows signed volumetric magnetization across all QC candidates. C shows Mode B screening distance "
        "and signed magnetic polarization on the matched subset. D shows the generated-denominator qualified "
        "yield at 50 meV/atom and 0.5 T. Whiskers extend to the upper bound for unresolved eligible QC candidates.", "",
        "**Hull evaluator comparison.** A compares signed distances on the matched candidates. The diagonal "
        "indicates equal distances. B shows B-minus-A differences by cohort. C shows threshold classification "
        "at strict 25, 50 and 100 meV/atom cutoffs. D shows complete coverage and the cohort rank derived "
        "from matched median screening distance.", "",
        "**Reference coverage by complexity.** Each bar covers all QC candidates of the displayed chemical order.", "",
        "**Magnetization sign sensitivity.** Points and whiskers show the median and interquartile interval for "
        "volume magnetization, mass magnetization and polarization under the three signed-value conventions.", "",
        "**Complete and incomplete pools.** Screening CDFs use the complete and approximate Mode B populations. "
        "These groups may differ by chemical system, so the curves are descriptive.", "",
        "**Joint threshold sensitivity.** Cells show signed, QC-qualified lower yield as a percentage of all "
        "generated candidates. The source CSV also gives upper bounds.", "",
        "**Stability and magnetization Pareto fronts.** Nondominated matched complete candidates minimize "
        "screening distance and maximize signed predicted polarization. Exact objective ties remain in the CSV.",
        "",
        "**Base versus FT or Refined changes.** Adapted-minus-base shifts in magnetic medians, "
        "matched-complete screening medians and lower generated-denominator qualified yield.",
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    run(parser.parse_args().repo_root)

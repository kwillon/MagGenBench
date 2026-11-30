# Final physical evaluation review

## Protocol decision

Use **Mode B with complete reference pools** as the primary ML screening protocol. Candidate and competing-phase energies use the same CHGNet checkpoint and static single-point protocol. Use **Mode A** as a supplementary comparison against the Materials Project GGA/GGA+U hull. Mode A has higher coverage, but mixing predicted candidate energies with corrected MP energies introduces a difference in energy convention. The same candidate energies enter both modes.

Mode B has 11,211 complete evaluations out of 12,281 QC structures (91.29%). It also has 927 separately labeled approximate results. Mode A has 12,138 complete evaluations (98.84%). The complete populations share 11,211 candidates. Both modes have 139 unsupported Yb cases and four missing candidate energies, with no overlap. The reference inference success rate is 68,975/69,064 (99.87%), with a different denominator.

Neither protocol is calibrated against local independent thermodynamic DFT pairs. Candidate structures are static and the MP structures have database-specific relaxation and energy conventions. Mode B uses a common model and inference protocol across both sets, with potentially different geometry quality and possible overlap between its training data and MP references. Negative signed values indicate energies below the chosen *fixed reference* hull. Structural relaxation, experimental phase stability, and magnetic order are outside this screen. DXMag predicts a composition-based signed moment.

## What was checked

| Area | Stage 4 evidence | Additional final check |
| --- | --- | --- |
| Population | 12,281 unique QC IDs, 10 cohorts | Exact ID set and raw moment comparison against the original magnetic table, tied to Stage 4 SHA-256 |
| Units and formula convention | 56,194 archived nonzero pairs reconciled in the DXMag formula-unit audit | Rebuilt μB/cell, A/m, kA/m and T from each stored value of (Z) and volume for all 12,281 candidates |
| Supercell behavior | Existing structural magnetization and ternary decomposition tests | Scaled formula units and volume by factors of 2, 4 and 8 for every row, with invariant (M) |
| Hull and decomposition | Stage 4 reconstructed phase composition and energies for every scored row and replayed 224 mode evaluations of 112 IDs | Checked all saved nonnegative unit-sum weights, signed candidate-minus-hull energy in eV/atom and the zero-clipped screening field. Maximum reconstructed atomic-fraction residuals from Stage 4 are 7.55 × 10⁻¹⁵ and 1.48 × 10⁻¹⁴ in A and B |
| Coverage and missingness | Separate complete, approximate, no candidate energy and missing elemental reference states | Reconciled all status flags and the absence of numeric scores for the 143 unsupported/missing outcomes in each mode |
| Generation budgets and yields | Original QC manifests and polarization/energy grid | Regenerated canonical ID budgets (20,000 total) and checked 1,920 signed-polarization grid rows for counts, three denominators and bounds under both negative-distance policies |
| Evaluator agreement | Common-sample clustered intervals, threshold agreement and ranked results | Separate common-sample and all-mode-complete summaries, parental-cohort comparisons, B−A strata and physical-space overlap |

The Stage 4 cache replay completed with zero new reference inferences and zero new hull evaluations. Final checks read existing outputs. The signed DXMag predictions retain all 235 negative moments. Their conversion scales the reported moment per formula unit by the number of formula units, then divides by the cell volume in m³ after converting μB to A m². Polarization is μ₀M in T.

## Local reference controls

The frozen Materials Project cells gave 2.252 T for bcc Fe, 1.738 T for hcp Co, 0.692 T for fcc Ni and 0 T for fcc Al when their summed site spin projections were converted using their own volumes. An ordered L1₀ FeNi CIF and spin density from the local NOVAMAG training split gave 1.709 T. Across the five inputs the formula-unit conversion agreed with direct density conversion to 4.45 × 10⁻¹⁶ T. These controls use archived moments or densities. The MP site projections need not equal the total magnetic moment, the FeNi record lacks a state label, and DXMag predictive accuracy remains unmeasured on these reference cells.

The archived DFT map contains 60 FM/AFM energy pairs, 40 with exact Stage 4 input CIF hashes and consistent atom counts. The reported spin-energy differences reconstruct to within 0.005 meV/atom. DFT endpoint geometries, compatible energy settings and competing-phase energies are missing. There are zero qualified independent DFT hull pairs. [Local reference audit](../reproduced/physical_evaluation/final_validation/physical_reference_audit.json)

## Results on the same 11,211 structures

| Metric | Mode A | Mode B |
| --- | ---: | ---: |
| Median screening distance (meV/atom), common complete | 188.92 | 148.97 |
| Median screening distance (meV/atom), all mode-complete | 192.85 | 148.97 |
| Negative signed distances, common complete | 199 | 478 |
| Negative signed distances, all mode-complete | 214 | 478 |
| Qualified, including negatives | 45 (0.401% of common complete) | 969 (8.643%) |
| Qualified, excluding negatives | 38 (0.339% of common complete) | 796 (7.100%) |
| Bounded QC-qualified count per 20,000 generated, including negatives | 45–47 (0.225–0.235%) | 969–973 (4.845–4.865%) |
| Bounded QC-qualified count per 20,000 generated, excluding negatives | 38–40 (0.190–0.200%) | 796–800 (3.980–4.000%) |

The joint rule is screening distance ≤50 meV/atom (with 1e-9 eV/atom numerical tolerance) and signed polarization ≥0.5 T. Mode A's extra 927 complete rows did not add confirmed passes. The upper bounds add unresolved QC candidates only where polarization and any available partial hull still permit qualification. A partial hull can only increase the signed distance as competing phases are added. The common-set contribution uses the same generated denominator and counts confirmed common-set passes only.

With negative signed distances included, all 45 Mode A qualifiers also pass Mode B and another 924 pass only B. With those distances excluded, 23 candidates pass both, 15 pass only A and 773 pass only B.

The common-sample paired MAE is 47.46 meV/atom (95% clustered interval 41.50–53.13). Median absolute difference is 36.85 meV/atom, mean B−A is −44.88 meV/atom, and Spearman's rho is 0.952. Strict threshold agreement at 25, 50 and 100 meV/atom is 86.8%, 79.9% and 80.7%. The deterministic top-100 lists share 56 rows, with large ties at the zero-screening cutoff. The median B−A varies by generator from −72.28 meV/atom for MatterGen to −19.68 for Crys-JEPA. By chemical complexity it is −54.44 meV/atom for binaries (5,331 candidates), −30.00 for ternaries (3,290) and −22.04 for quaternaries (1,022). For example, Fe-containing rows have a median of −77.10 meV/atom (4,538). Element groups overlap and chemical order covaries with composition and generator. These strata describe associations. Coverage is low for the highest orders.

The matched generator order by median screening distance is identical in A and B (MatterGen, Con-CDVAE, Crys-JEPA, CrystalFormer, CrystaLLM). The Stage 4 matched cohort median ranks agree for six of ten cohorts. The joint yield ranking is more sensitive. Under both treatments of negative signed distances, MatterGen ranks first in both modes, CrystalFormer ranks second in A, and Con-CDVAE ranks second in B.

On the common sample, all four FT median magnetization shifts are positive and their nominal 95% clustered intervals are above zero. Crys-JEPA Refined has a negative shift, with its interval below zero. Con-CDVAE and Crys-JEPA have lower median hull distances with intervals below zero in both modes. CrystalFormer and CrystaLLM have positive point estimates in both modes, with intervals spanning zero. MatterGen's small hull shift changes sign between modes and both intervals span zero. These are comparisons of generated populations. The joint chemical-system bootstrap resamples shared exact-system blocks within each generator 1,000 times (seed 1984), preserving systems shared by Base and FT/Refined. The intervals are nominal and conditional on the snapshot, complete-case selection and fixed models.

## Figures and overlap

The revised Figure 1 extends the selected workflow artwork and keeps the magnetic DFT branch distinct. The two Figure 5 variants report their mode-specific complete samples. Panel D includes the common complete contribution and generated-denominator bounds. The existing Stage 4 evaluator comparison is the supplement. Its panels cover agreement, signed differences, strict energy-threshold sensitivity and completeness with cohort ranks.

The PDF renders were inspected for legibility, units, legends and cohort labels. Figure 5 panel CSV identities and values were checked against the complete-mode rows in the frozen table. A second export produced byte-identical copies of all 21 PDFs, PNGs and source CSVs in the preview bundle. The original Figure 1, Figure 5 and historical Figure 5 source retain their baseline bytes.

The original Figure 5 and its source remain the historical absolute-energy and moment analysis. For the physical overlap supplement, the common complete candidates enter both modes. The five family samples are pooled over Base and FT/Refined as in the historical overlap analysis. The new coordinates are `log1p(screening meV/atom)` and signed polarization, standardized once across the two mode populations. We reuse OVL on common 10×10, 15×15 and 20×20 grids and SWD1 with 128 fixed projections. For MatterGen / Con-CDVAE, the 15×15 OVL is 0.568 in A and 0.414 in B, while SWD1 is 0.328 and 0.667. These descriptive estimates are conditional on the same candidate set and depend on grid resolution, transformation and small cohorts.

Stage 4 uses the stored candidate CIF composition for CrystalFormer Base. The discrepancy with historical metadata concerns formula-keyed outputs and the correction stays a separate Stage 5 task. Figure 1 documents the current workflow. Figure 5 reports the Stage 4 identities and CIF-based properties. A future correction that changes cohort eligibility or source joins should rebuild Figure 5 and its ranks.

## Regression

All 57 targeted tests for magnetization, hulls, Stage 4 and Figure 5 passed. The full suite gave 462 passed and the same 16 failures as the Stage 4 baseline. The exact baseline failure IDs matched, with zero new or resolved failures.

| Existing failure group | Count | Impact |
| --- | ---: | --- |
| Figure 4 environment isolation | 1 | Missing local `cifmagfilter` dependency blocks the historical Figure 4 cross-environment check |
| FT annotation and validation cohort registries | 2 | Historical expectations disagree with the registered cohort sets. The final audit uses the ten canonical manifests and exact QC identities |
| Validation wrappers and output guard | 3 | Windows path separators differ from archived wrapper and guard expectations |
| Historical analysis v1 reproduction | 9 | Historical CSV fixture hash mismatch prevents exercising the reproduction path and its downstream checks |
| Publication checksums | 1 | The canonical Figure 1 PDF already differed from the manifest digest at the Stage 4 baseline. The same PDF bytes supplied the new workflow preview |

The Figure 4, historical analysis and checksum failures affect historical scientific reproducibility. The new physical analysis uses the checked Stage 4 files and separate publication previews.

## Before publication

Review the preview figures and captions before selecting replacement artwork. A small static-versus-relaxed follow-up would select 150 common complete structures, 15 per cohort. Within each cohort, sort by Mode B screening distance and structure ID and divide into tertiles. Sample five per tertile with seed 1984. Under one pinned CHGNet checkpoint, compare initial and relaxed candidate energies against the same fixed Mode B reference hull. Retain composition IDs, volumes, convergence, failures and protocol provenance. Recompute magnetic normalization using each relaxed cell volume while holding the composition-based moment fixed. Report paired changes in signed distance, polarization and threshold qualification. A consistently relaxed reference pool would require separate controls. The current analysis uses the existing static results.

## Reproducing the review

Run from the repository root with the existing local scientific runtime. These commands use completed Stage 4 data.

```powershell
.venv/Scripts/python.exe scripts/analysis/validate_final_physical_evaluation.py
.venv/Scripts/python.exe scripts/analysis/audit_final_physical_references.py
.venv/Scripts/python.exe scripts/analysis/plot_final_physical_figures.py
.venv/Scripts/python.exe scripts/analysis/plot_final_physical_figures.py --output-dir reproduced/physical_evaluation/final_validation/reproduction_check
```

All generated files are under `reproduced/physical_evaluation/final_validation/`. The publication preview contains `figure1_physical_workflow`, `figure5_physical_mode_a`, `figure5_physical_mode_b`, and the reused `hull_evaluator_comparison`, each as PDF and PNG with companion CSVs under `publication_preview/source_tables/`. The analytical CSVs include `scientific_checks`, `generation_budget_verified`, `joint_complete_comparison`, `matched_hull_distributions_meV_per_atom`, `matched_joint_selection`, `signed_bias_strata`, `population_shift_confidence`, and `figure5_physical_overlap`. The [B2 text and captions](final_physical_manuscript_notes.md) are separate from the manuscript.

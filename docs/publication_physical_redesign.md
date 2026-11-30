# Physical evaluation publication redesign

All outputs are staged for visual review under [publication_redesign](../reproduced/physical_evaluation/publication_redesign/). The current Figure 5 and its original source table remain the historical absolute-energy and moment analysis. The two redesign alternatives are publication previews.

## Findings from the frozen data

- Across 11,211 paired complete cases, the largest residual in the three signed hull identities was 1.78 × 10⁻¹⁵ eV/atom. There were no duplicate IDs, original CIF byte hashes or exact parsed model-input geometries. The two evaluators used separately keyed checkpoints, opened read-only for the audit. The 900 repeated-composition groups with more than one candidate energy shared the same B−A offset within numerical tolerance. The offset depends on the two phase-pool minima for that composition. [Hull audit](../reproduced/physical_evaluation/publication_redesign/hull_pattern_audit.md)
- The 2,621 high-diagonal cases have both distances at least 1,000 meV/atom and differ by at most 10% of the smaller value. In that set, the standard deviations of A and B−A are 3,836 and 41 meV/atom. The common candidate energy dominates the two distances and cancels in their difference. Symlog visually compresses that difference at the upper end. The 2,363 cases in the 75–125 meV/atom A band span −21.55 to 178.15 meV/atom in B. Fe–Ta (344), Fe–Ge (302), Co–Fe–Ta (132) and Fe–Si (123) are the largest systems there. Reference offsets differ across these compositions. The band remains visible on linear axes. [Candidate identities and diagnostics](../reproduced/physical_evaluation/publication_redesign/hull_pattern_candidates.csv)
- The >3, >5 and >10 T subsets contain 277, 119 and five cases. All 119 above 5 T are elemental Fe (89) or Co (30). The frozen predictor assigns a common per-formula moment within each element. Continuous cell-volume differences explain the polarization spread. The maximum, 12.730 T, combines the Fe scalar with a cell volume of 4.287 Å³/atom. The audit found one source CIF whose Fe₃O₄ filename and Fe₂₄O₈ header conflict with its Fe-only site loop. Stage 4 consistently used the parsed Fe₂₄ sites. The source file and saved result are retained. [Magnetic audit](../reproduced/physical_evaluation/publication_redesign/magnetization_outlier_audit.md)
- The five archived magnetic controls support unit-conversion and physical-scale checks. Accuracy of the composition-only magnetic predictions, the validity of the extremely compressed cells and independent thermodynamic DFT calibration remain open.

## What the figures show

Alternative 1 follows Figure 5's original full-width landscape plus five generator panels, reusing the family palette, Base circles, adapted triangles, open and filled median diamonds, and adaptation arrows. It displays signed complete Mode B hull distances and signed polarization over the full ranges. The OVL/SWD1 analysis uses the same signed symlog hull coordinate as the figure, linear polarization, shared standardization and fixed histogram domains. From common to mode-specific complete coverage, the maximum absolute Mode A change across generator pairs was 0.012 in 15×15 OVL and 0.020 in SWD1. Mode B stays identical because the complete B group equals the common group. The numerical overlap estimates depend on the physical coordinates and grid resolution.

Alternative 2 uses four panels. A compares both protocols on 11,211 common complete candidates, with a low-energy view of the full ECDF source. B uses all 12,281 QC magnetic predictions across ten cohorts. C shows the paired sample's full signed Mode B landscape as unsmoothed binned probability mass. D prints each cohort's confirmed-to-possible yield as counts and percentages of the actual 2,000 generated candidates. The underlying CSV includes both signed-distance policies and the matched contribution. Approximate Mode B rows enter only the unresolved yield bound where the saved lower-limit hull and polarization admit qualification.

The contour, unsmoothed binned and cohort-faceted comparisons share input rows and axes. The binned view was selected for panel C because it directly shows sparse cells, the near-hull selection region and dense bands without contour interpolation or overlapping cohort clouds. The cohort facets remain available as diagnostics for attribution.

The redesigned evaluator supplement shows the low-energy paired region, B−A versus the mean of the two signed distances for each candidate, conditional threshold classification, and complete reference coverage. Full-range signed points and linear, symlog and density views are supplied separately. The threshold CSV carries conditional and full-population fractions. Cohort rankings remain in the Stage 4 ranking table. [Signed offsets by cohort, system and chemical order](../reproduced/physical_evaluation/final_validation/signed_bias_strata.csv) · [Cohort rankings](../reproduced/physical_evaluation/stage4/ranking_sensitivity.csv)

The earlier per-mode [A and B previews](../reproduced/physical_evaluation/final_validation/publication_preview/) remain optional historical sensitivity views, with mode-specific magnetic populations. The integrated polarization panel represents the all-QC magnetic population.

### Display-range audit

An earlier 3,500 kA/m display window could cut actual 95th percentiles. CrystalFormer FT reached 3,946.72 in A and 3,960.71 kA/m in B, and Con-CDVAE FT reached 3,559.05 kA/m in B. The most recent per-mode previews expanded the range. The redesigned interval panel derives its limits from every displayed endpoint. The intentional focus views state their windows and have separate full-range sources.

## Reproduction

Run the audit commands before plotting. They read the frozen data and caches and write only under the redesign directory.

```powershell
.venv/Scripts/python.exe scripts/analysis/audit_publication_hull_patterns.py
.venv/Scripts/python.exe scripts/analysis/audit_publication_magnetization.py --render-qa
.venv/Scripts/python.exe scripts/analysis/plot_publication_physical_redesign.py
.venv/Scripts/python.exe scripts/analysis/plot_publication_physical_redesign.py --output-dir reproduced/physical_evaluation/publication_redesign/reproduction_check
.venv/Scripts/python.exe scripts/analysis/verify_publication_physical_redesign.py
```

The renderer uses the original Figure 5 palette and the publication typography helper. Ebrima Regular is required. PNGs and dense PDF artists export at 450 dpi. Axes, type and other suitable PDF elements stay vector. The verifier consumes the two exported copies and the saved test XML files. See the [canonical style audit](../reproduced/physical_evaluation/publication_redesign/canonical_style_audit.md), [captions](../reproduced/physical_evaluation/publication_redesign/figure_captions_redesign.md) and [regression report](../reproduced/physical_evaluation/publication_redesign/regression_report.md).

# MagGenBench publication release

The [canonical captions](../paper/figures/figure_captions.md) define Figure 5 and strict screening at 100 and 25 meV/atom, respectively. The 50 meV/atom results below record the earlier comparison.

Figure 3–7 and the approved supplementary figures have been promoted to `paper/figures/`. Figure 1 awaits the final Illustrator export. The [publication figure map](../paper/figures/README.md) records the selected files and historical recovery.

## Population and physical results

| Quantity | Historical | Release |
| --- | ---: | ---: |
| Generated candidates | 20,000 | 20,000 |
| QC-retained | 12,281 (61.405%) | 12,280 (61.400%) |
| CrystalFormer FT retained | 1,380 / 2,000 (69.00%) | 1,379 / 2,000 (68.95%) |
| Complete Mode A | 12,138 | 12,137 |
| Complete Mode B and common complete cases | 11,211 | 11,210 |
| Figure 5 out of window | 932 | 931 |

The release marks `crystalformer_ft__cf_repr_ft_v1__s12__000066` rejected for a nonzero same-site periodic image at 0.45054079 Å under the existing 0.7 Å criterion. Its original status and calculated values remain in the archived Stage 4 table. The 12,280 retained property rows are field-for-field identical to that snapshot. The full generated manifest assigns one additional physically impossible distance reason to CrystalFormer FT.

At 50 meV/atom and 0.5 T, the confirmed-to-possible counts remain 45–47 in Mode A and 969–973 in Mode B per 20,000 generated. Excluding negative signed hull distances gives 38–40 and 796–800. All grid yield counts and yield ranks remain unchanged. Among the release common complete cases, the paired MAE is 47.46 meV/atom and mean signed B−A is −44.87 meV/atom. The 927 approximate B rows, 139 Yb-reference failures and four missing candidate energies retain their status. The shaded Figure 5 window contains the same 10,279 points. The removed point was beyond both axes, so the 931 off-window points comprise 655 hull-only, 214 polarization-only and 62 both.

Figure 2 remains the historical artwork. Figure 3 uses the corrected cohort sizes and membership. CrystalFormer FT panel A's nonzero 3d count changes from 1,291 to 1,290 and panel C's applicable count from 1,310 to 1,309. Figure 5 uses the selected A–F design, corrected medians and separate signed and near-hull supplementary exports. Figure 6 uses the refreshed uniqueness, formula–space-group diversity and compound-class shares. Figure 7 uses corrected S1–S3 objective values and the historical 20,000 fixed-seed weights. Supplementary Figure S1 plots saved release PCA outputs with 12,280 composition/symmetry rows and 9,281 magnetic-geometry rows.

## CrystalFormer Base formula correction

All 1,083 Base candidates remain. The corrected derived dataset preserves original metadata, CIF paths and hashes, and distinguishes the **582 stoichiometry changes** from other formula-label changes (**750 labels changed** in total). Unique reduced formulas increase **720→752** (66.48%→69.44%). Formula/space-group pairs increase **939→941** (86.70%→86.89%). Normalized formula membership in the training reference changes for 196 candidates. Exact formula/space-group novelty changes for 44, with novel count **1,041→1,005**. The formula-based compound class stays the same for all Base candidates. The 3d, selected 4d/5d and configured lanthanide fractions were verified against the actual CIF compositions, so no Base magnetic descriptor values change.

The two formula bucket systems change 46 candidate-pair comparisons within the retained Base cohort. A geometry match was found in neither the added nor the removed pairs. This audit controls the available retained set and does not replay historical raw rejections or change dedup decisions. CrystalFormer FT composition shares change through the removed Co. S1–S3 equal-weight ranks and Pareto membership stay fixed, while rank frequencies are updated. [Formula and ranking tables](../reproduced/physical_evaluation/publication_release/source_tables/)

## Protocol for the paper

Use corrected periodic QC with the 0.7 Å rejection threshold. Report complete-reference **Mode B** as the primary CHGNet-based screen because it uses the same checkpoint and static single-point protocol for the candidate and eligible reference phases. Mode A combines CHGNet candidate energies with the MP GGA/GGA+U phase pool and remains sensitivity evidence. Reference completeness and the missing Yb reference limit the available populations. Keep approximate scores labeled and outside confirmed yields. Upper yield bounds allow unresolved QC candidates only where the magnetic threshold and any partial-hull lower bound still permit qualification.

Store signed distances and use `max(0, signed distance)` for the nonnegative screening threshold. A signed negative value is relative to a fixed reference hull. Independent thermodynamic DFT calibration is unavailable. The signed DXMag moment per formula unit is multiplied by the number of formula units to obtain a cell moment. Divide the SI cell moment by cell volume for (M) in A/m, and by cell mass for mass magnetization in A m²/kg. The predicted polarization is μ₀M in T. Composition-dependent moments and volume normalization can inflate polarization for suspiciously compact generated cells. The values remain predictions and have no independent experimental interpretation as saturation magnetization. OVL and SWD1 depend on the coordinate transformation, normalization and population selection.

## Release gates

- Figure 1 remains author-owned. Verify the final SHA-256 after the Illustrator export. The MagGenBench regression has 487 passes and one historical Figure 1 checksum failure. [Regression XML](../reproduced/validation/publication_promotion/regression_maggenbench.xml)
- Canonical Figure 4 uses one archived protocol across all ten cohorts. The CrystalFormer FT statistic changes from 1,841/2,000 to 1,840/1,999 magnetic-like after excluding Co₁₂. Panel D keeps its archived DFT summaries. The historical Q75/Q95 discrepancy remains unresolved. [Figure 4 reconciliation](figures/figure4_release_reconciliation.md)
- Confirm final manuscript citation order for Supplementary S5–S12. The visual proof uses a full width of 178 mm at 300 dpi. Apply the manuscript update map by hand. [Figure 5 size proof](../reproduced/physical_evaluation/publication_release/generator_benchmark/layout_final/preview_178mm/figure5.png) · [Manuscript map](release_manuscript_map.md) · [Figure 1 handoff](release_figure1_author_edits.md)

## Reproduce from the frozen workspace

Start with the completed Stage 3/4 CSVs and the published integration-review data. The release steps below read the original structures, frozen estimates and descriptor tables. They perform no inference, DFT, generation or relaxation.

```powershell
.venv/Scripts/python.exe scripts/analysis/build_physical_publication_release.py
.venv/Scripts/python.exe scripts/analysis/build_crystalformer_release_tables.py
.venv/Scripts/python.exe scripts/analysis/build_release_figure3.py
.venv/Scripts/python.exe scripts/analysis/build_release_figure4_preview.py
.venv/Scripts/python.exe scripts/analysis/render_release_figure6.py
.venv/Scripts/python.exe scripts/analysis/build_paper_multiobjective_figure.py --source-dir reproduced/physical_evaluation/publication_release/source_tables --output-dir reproduced/physical_evaluation/publication_release --audit-dir reproduced/physical_evaluation/publication_release/figure7_audit
.venv/Scripts/python.exe scripts/analysis/audit_figure5_overlap_sensitivity.py --population-csv reproduced/physical_evaluation/publication_release/physical_properties_release.csv --output-dir reproduced/physical_evaluation/publication_release
.venv/Scripts/python.exe scripts/illustrations/plot_paper_pca.py --release-qc-manifest reproduced/physical_evaluation/publication_release/corrected_population_manifest.csv
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --tb=no --junitxml=reproduced/physical_evaluation/publication_release/regression.xml
.venv/Scripts/python.exe scripts/analysis/verify_publication_release.py
```

Figure 6 and Figure 7 protect existing outputs. To repeat those exports alongside the saved versions, use fresh output directories and distinct Figure 7 audit directory. Historical snapshots stay in their original directories with hashes recorded in the release manifest. The local release contains derived CSVs, previews and verification evidence. Git contains code and documentation.

Use `.venv/Scripts/python.exe scripts/analysis/build_physical_publication_release.py --physical-figures-only` to render Figure 5 and both evaluator previews from the existing release CSVs. The model colors use the family swatches from the Figure 3 publication palette. The evaluator density colors and normalization remain as specified above.

See the [magnetization supplement](magnetization_release.md) for signed magnetic properties and volume normalization across all 12,280 structures, with reproduction instructions.

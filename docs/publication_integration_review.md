# MagGenBench publication integration review

The audit is complete for the frozen candidate population. Author approval remains the gate for any replacement of publication artwork or change in reported populations.

## Periodic QC and sensitivity

The audit opened 12,281 original CIFs and checked their saved hashes. An independent Cartesian neighbor search tested all periodic images inside a provable upper bound. It excluded only the same site at translation zero and included same-site images and skew cells. The original distance matrix and the patched QC provided separate comparisons. The patched and independent distances agreed within 7.11 × 10⁻¹⁵ Å. There are 10,491 non-orthogonal cells and 421 structures with a shorter minimum when same-site images are included.

The historical algorithm took the minimum of a site-to-site minimum-image matrix after removing its diagonal. That excludes the origin and all same-site periodic images. For CrystalFormer FT Co₁₂, site 0 has an image at (0, 0, −1) only 0.45054079 Å away, while the nearest distinct site is at 3.579025 Å. This is the only row that would cross the existing 0.7 Å rejection threshold. No retained row newly crosses the 1.2 Å warning threshold alone. The patch preserves both thresholds, compares the distinct-site minimum with the shortest nonzero lattice translation, and handles skew cells where the shortest translation combines basis vectors. The tests cover a Co-like skew cell, a distinct pair across a boundary and a single site with partial periodicity.

Of 7,579 available archived QC distances, nine differ from the legacy reparse by more than 10⁻⁵ Å. The differences are below 0.00065 Å, the legacy and corrected methods agree on these rows, and neither threshold classification changes. Their archived provenance was insufficient to identify the source of those small differences.

| Quantity | Frozen population | Counterfactual periodic QC |
| --- | ---: | ---: |
| Retention, all generated | 12,281 / 20,000 (61.405%) | 12,280 / 20,000 (61.400%) |
| CrystalFormer FT | 1,380 / 2,000 | 1,379 / 2,000 |
| CrystalFormer pooled | 2,463 / 4,000 | 2,462 / 4,000 |
| Complete A / complete B | 12,138 / 11,211 | 12,137 / 11,210 |
| Median volumetric magnetization, kA/m | 128.5592 | 128.5579 |
| Median signed polarization, T | 0.161552 | 0.161551 |
| Median complete screening distance A / B, meV/atom | 192.850 / 148.971 | 192.784 / 148.917 |
| QC-qualified bound A / B at 50 meV/atom, 0.5 T | 45–47 / 969–973 | 45–47 / 969–973 |
| QC-qualified bound excluding negative signed distances | 38–40 / 796–800 | 38–40 / 796–800 |

The other generator counts remain the same. All confirmed counts, upper bounds and yield ranks agree for all existing threshold cells under both treatments of negative distances. Generator ranks by median complete hull distance agree. Stage 4 estimates, CIFs and retained IDs are the frozen historical record. [All rows and sensitivity tables](../reproduced/physical_evaluation/publication_integration_review/)

### Affected figures if the counterfactual were adopted

- Figure 2 structural retention would lose one CrystalFormer FT candidate. The QC category and summary tables would need refresh.
- The candidate is present in the archived CrystalFormer FT descriptors and Figure 5 overlap sample. Figure 3 and any descriptor summaries built from this input would need reconciliation. Figure 6 composition or diversity summaries that consume the retained cohort and downstream Figure 7 rankings would require a membership check before refreshing totals. The audited Figure 4 DFT source maps did not contain this candidate ID.
- The historical Figure 5 preview would still show the same focused points because the candidate exceeds both display limits. Its full-range panel would lose one point, and its complete-cohort medians and OVL/SWD1 population could change. The evaluator focus bins and conditional agreement counts retain their numerators. Full-range density and reference coverage would lose one complete row, and density fractions would use a changed denominator.

## Figure 5 and evaluator preview

The selected shaded Figure 5 keeps the A–F composition and canonical model colors. The single legend identifies open and filled median diamonds. Arrows join the Base and FT/Refined componentwise medians. The highlighted region is the intersection of screening distance ≤50 meV/atom and signed polarization ≥0.5 T. The screen uses max(0, signed distance), with base-10 symlog and a linear threshold of 50 meV/atom. The full-range edition retains signed hull distances and uses a 25 meV/atom linear threshold. In both editions the polarization axis is linear and signed. In the common complete data, 478 negative and one exact-zero Mode B signed distances produce 479 zeros for screening. All signs are retained in the source. Of 932 observations outside the main window, 655 exceed only its hull limit, 214 only its polarization limit, and 63 both. Cohort counts appear in the display CSV.

The evaluator supplement uses the near-hull view as its main preview and provides a separate full-range view. Conditional agreement uses 1,878, 2,981 and 4,527 candidates passing either model at strict thresholds of 25, 50 and 100 meV/atom, respectively. All density panels use bin counts divided by 11,211 and the same log scale across both paper previews, from 1/11,211 to 217/11,211. The near-hull panel contains 6,480 points in its visible bins without renormalization. Differences and coverage retain their original source tables.

| Cohort | Hull limit only | Polarization limit only | Both limits | Total |
| --- | ---: | ---: | ---: | ---: |
| MatterGen Base | 0 | 11 | 0 | 11 |
| MatterGen FT | 0 | 22 | 0 | 22 |
| Con-CDVAE Base | 0 | 0 | 0 | 0 |
| Con-CDVAE FT | 2 | 54 | 9 | 65 |
| CrystalFormer Base | 176 | 14 | 3 | 193 |
| CrystalFormer FT | 327 | 100 | 47 | 474 |
| CrystaLLM Base | 14 | 0 | 0 | 14 |
| CrystaLLM FT | 95 | 5 | 4 | 104 |
| Crys-JEPA Base | 30 | 1 | 0 | 31 |
| Crys-JEPA Refined | 11 | 7 | 0 | 18 |
| Total | 655 | 214 | 63 | 932 |

The exact manuscript insertion width was unavailable in this workspace. The PDF review includes a 178 mm full-width proof at 300 dpi as an explicit assumption. Labels remain distinct and unobstructed at that proof width. The 11.5 pt source axis labels and 9.5 pt ticks scale to about 5.0 and 4.2 pt, respectively. The final publisher placement needs a legibility check, especially if it uses a narrower figure.

## Scientific protocol

Use **Mode B with complete references** for primary consistent CHGNet screening. Candidate and reference phase energies use the same checkpoint and static evaluation protocol. The yield difference is an outcome of the comparison. Mode A remains a supplementary comparison using corrected Materials Project GGA/GGA+U energies for the phase pool.

Retain incomplete coverage and the missing elemental Yb reference as explicit limits. Report approximate Mode B outcomes separately. Both modes use static single-point energies, and compatible independent thermodynamic DFT validation remains unavailable. A negative signed distance indicates a model estimate below the fixed reference hull. It does not demonstrate thermodynamic stability. Polarization is volume dependent and uses a composition-based DXMag prediction. Physically suspicious generated geometries remain in the frozen record, with the periodic-distance sensitivity reported separately. OVL and SWD1 depend on coordinate choice, transformation and scaling. The reported physical values are predictions.

## Reproduce

```powershell
.venv/Scripts/python.exe scripts/analysis/audit_periodic_geometry.py
.venv/Scripts/python.exe scripts/analysis/plot_final_figure5_polish.py --publication-review --output-dir reproduced/physical_evaluation/publication_integration_review
.venv/Scripts/python.exe scripts/analysis/plot_final_figure5_polish.py --publication-review --output-dir reproduced/physical_evaluation/publication_integration_review/reproduction_check
.venv/Scripts/python.exe scripts/analysis/verify_publication_integration_review.py
```

The verifier also consumes the targeted and regression JUnit XMLs and the preceding publication-polish baseline. [Captions](../reproduced/physical_evaluation/publication_integration_review/figure_captions.md) · [Tests and historical failure classification](../reproduced/physical_evaluation/publication_integration_review/regression_report.md)

The repeated export produced identical SHA-256 hashes for all 17 outputs, including nine source CSVs. There were 46 targeted passes and 465 full-suite passes. The 16 failure IDs match the previous baseline.

# Figure 4 release reconciliation

The canonical Figure 4 uses the unified archive protocol for all ten cohorts.
The 16-PDF promotion did not change the frozen Figure 4 tables. The historical
CrystalFormer FT Q75 and Q95 remain unreproducible from the available scores.
The superseded canonical PDF is recoverable from the pinned commit in the
[promotion history](../../paper/figures/promotion_history.csv).

## Canonical unified archive protocol

Panels A–C use the same MP-only SMACT 4.0.2 archive for every cohort. The script verifies each scored identity by dataset, structure ID and CIF SHA-256 against the archived input manifest. All cohorts use linear empirical quantiles and a formula-cluster percentile bootstrap with 1,000 draws and base seed 42 plus cohort index. The baseline has 18,485 scores and the published release has 18,484. CrystalFormer FT contributes the sole removal. Panel D keeps the four published DFT summaries from the same 324 archived records, with 186/231 magnetic confirmations in the magnetic-like DFT subset. [Canonical PDF](../../paper/figures/fig04_magnetic_reference_dft.pdf) · [All-cohort comparison against the historical artwork and archive baseline](../../reproduced/physical_evaluation/publication_release/figure4_unified_archive/figure4_all_cohorts_comparison.csv)

| Cohort | Scored before → after | Magnetic-like before → after (%) |
| --- | ---: | ---: |
| MatterGen Base | 2,000 → 2,000 | 89.550 → 89.550 |
| MatterGen FT | 2,000 → 2,000 | 99.750 → 99.750 |
| Con-CDVAE Base | 2,000 → 2,000 | 62.150 → 62.150 |
| Con-CDVAE FT | 2,000 → 2,000 | 99.950 → 99.950 |
| Crys-JEPA Base | 2,000 → 2,000 | 59.500 → 59.500 |
| Crys-JEPA Refined | 2,000 → 2,000 | 17.200 → 17.200 |
| CrystalFormer Base | 1,997 → 1,997 | 43.515 → 43.515 |
| CrystalFormer FT | 2,000 → 1,999 | 92.050 → 92.046 |
| CrystaLLM Base | 1,577 → 1,577 | 70.831 → 70.831 |
| CrystaLLM FT | 911 → 911 | 88.804 → 88.804 |

The ranking by fraction magnetic-like, the direction of all Base–FT or Refined differences in that fraction, and the leading magnetic reference branch for each cohort agree with the selected artwork. The sign of each cohort's median contrast also agrees. Con-CDVAE FT and MatterGen FT are first and second by magnetic-like fraction. Crys-JEPA Refined remains lower than Base. FiM is the most common assigned magnetic branch in nine cohorts, and FM leads in Con-CDVAE Base. Bootstrap endpoints and the CrystalFormer FT upper quantiles differ from the historical artwork. The preview uses the archive values throughout and can be considered as a replacement on that basis. The historical per-candidate scores are still needed to explain the original quantile discrepancy.

```powershell
.venv/Scripts/python.exe scripts/analysis/build_release_figure4_preview.py --unified
```

## Historical CrystalFormer FT discrepancy

| CrystalFormer FT | Selected artwork | Archive before QC exclusion | Release archive preview | Historical gap (archive − artwork) | Effect of exclusion |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q75 | 2.488816734 | 2.490595287 | 2.490790668 | +0.001778553 | +0.000195381 |
| Q95 | 3.805582060 | 3.805485849 | 3.806195794 | −0.000096210 | +0.000709945 |
| Scored candidates | 2,000 | 2,000 | 1,999 | 0 | −1 |
| Magnetic-like | 1,841 | 1,841 | 1,840 | 0 | −1 |
| Magnetic-like fraction | 92.050% | 92.050% | 92.046% | Within PDF precision | −0.004 percentage points |

[Promoted unified PDF](../../paper/figures/fig04_magnetic_reference_dft.pdf) · [Historical source artwork](../../tables/figure_sources/figure4/Figure4_DFT.pdf) · [Archive-score preview](../../reproduced/physical_evaluation/publication_release/figure4_archive_score_preview/fig04_magnetic_reference_dft.pdf) · [Full-precision comparison](../../reproduced/physical_evaluation/publication_release/source_tables/figure4_crystalformer_ft_release_deltas.csv)

## Source lineage

Commit `ebaaf205` recorded the original-vector publication version, comparisons of the recovered environments and the quantile support ranks. Commit `af4ee17e` added the coauthor's `Figure4_DFT.pdf`, the archived recalculation table and the artwork readback table. The coauthor's script reads Q75 and Q95 from `figure_statistics.csv`, which was recovered from the recalculation because the original auxiliary files were unavailable. The selected native renderer applies the audited PDF readbacks and independently checks those values against `Figure4_DFT.pdf`. Commit `acde450f` finalized the panel-title export. The release preview replaces the CrystalFormer FT row with the archived scores after removing one candidate and retains the other cohorts' selected values. [Figure 4 source history](figure4_supp_provenance.md) · [Native renderer](../../scripts/analysis/plot_figure4_publication.py) · [Historical audit](figure4_reproduction.md)

## What explains the differences

- **Historical Q75.** The discrepancy is already present at 2,000 scores. The selected value falls below both adjacent archive order statistics (2.490399906 and 2.491181431). The strict SMACT 4.0.0 and SMACT 4.0.2 archives give the same linear Q75. A different interpolation between the same support values cannot account for the observed Q75.
- **Historical Q95.** The discrepancy is also present before exclusion. The strict archive's linear Q95 is approximately 3.80507176 and the SMACT 4.0.2 value is 3.805485849. The two archives have identical scored dataset/ID/SHA-256 sequences. Changing the archive's SMACT version shifts Q95 but does not recover the artwork value. Across both quantiles, none of the 13 built-in NumPy methods tested on the SMACT 4.0.2 archive agrees with the selected values within the 0.000005 PDF readback tolerance.
- **Release Q75 and Q95.** Both changes are exactly reproduced by excluding the FiM-like Co₁₂ record, whose saved contrast is 1.310918650. Its scoring alias is `s12_seed112_n100__cf_repr_ft_v1_s12_000066`, linked to `crystalformer_ft__cf_repr_ft_v1__s12__000066` by CIF SHA-256. The record lies below both upper quantiles. After removal, linear interpolation shifts from sorted positions 1499.25 and 1899.05 to 1498.50 and 1898.10 on the shortened list. In the original zero-based order those positions are 1499.50 and 1899.10, which explains both increases. [Excluded score identity](../../reproduced/physical_evaluation/publication_release/source_tables/figure4_excluded_score_identity.csv) · [Archived quantile implementation](../../filter/scripts/plot_mp_only_publication.py)

The verified archived reference pool has 8,000 Materials Project structures, with 2,000 each for AFM, FM, FiM and NM. The archived score uses 15 nearest neighbors in the saved descriptor space; contrast is `d_NM − d_mag`. The archived generator parser excluded 1,515 inputs across CrystalFormer Base, CrystaLLM Base and CrystaLLM FT. It excluded zero CrystalFormer FT inputs. Historical CrystalFormer FT aggregate counts match the archive, but its complete per-candidate scores and runtime lock are unavailable. The evidence leaves the exact cause of each historical gap unresolved.

The generation budget stays **2,000** for CrystalFormer FT. **1,999** is the Figure 4 diagnostic's scored denominator after the additional periodic-QC exclusion. It is distinct from **1,379** CrystalFormer FT structures in the release's retained structural-QC cohort. Thus panel A compares 1,841/2,000 with 1,840/1,999. Panel D's 324 archived DFT records contain neither the excluded ID nor its CIF hash and remain as published. [Archive-score preview builder](../../scripts/analysis/build_release_figure4_preview.py)

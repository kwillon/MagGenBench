# Publication typography review

The review set covers Figures 2–7, the selected S1–S4, the signed Figure 5 supplement, both evaluator views, the volume-normalization supplement, and the new strict screening supplement. The previews use the corrected release artwork where available. Figure 4 uses the unified archive preview. The selected Figure 1 is outside the set.

[Before and after contact sheet](../../reproduced/physical_evaluation/publication_typography/contact_sheet.png) · [178 mm proofs](../../reproduced/physical_evaluation/publication_typography/preview_178mm) · [Font size and verification table](../../reproduced/physical_evaluation/publication_typography/typography_report.csv) · [Per-label measurements](../../reproduced/physical_evaluation/publication_typography/font_sizes_by_label.csv)

The font inventory uses the exported PDF sizes. Some plotting scripts set preliminary sizes that the shared Ebrima export helper later replaces. Each preview retains its source PDF page size, plotted vectors and raster layers. The screening figures use newly rendered quadrant overlays and then undergo the same typography check. The verification checks embedded Ebrima Regular at weight 400, label content, paths including exact colors, and raster images. Existing raster scatter and density layers remain embedded alongside vector text and axes. The separate PNG exports are 450 dpi. The 178 mm proofs are 300 dpi.

## Layout changes

- Figure 3 places generator labels beneath their color swatches. Vertical cohort labels use a one-point increase to fit the narrow space between panels.
- Figure 6 wraps the longer fine-tuned cohort labels in the upper heatmap and keeps numerical annotations aligned to bar ends.
- Figure 7 wraps the cohort labels along the left heatmaps and anchors bar annotations at the end of each bar.
- S3 aligns the agreement-category tick labels to the right of their text, clear of the bars.
- The magnetization supplement puts cohort counts on a second line. The three original panels keep their relative positions and scales.
- Panel letters and titles on the same baseline get individual sizes and spacing. Labels close to page edges use local padding and font adjustments. The per-label CSV records these changes.

[Input CSV and PDF checksums before and after](../../reproduced/physical_evaluation/publication_typography/input_integrity.csv)

## Screening data changes

Both screens use **11,210** candidates with complete Mode B estimates from the corrected **12,280** QC structures. The remaining 1,070 QC candidates lack complete Mode B estimates. All complete predictions are kept in the numerical source table. Mode B uses the same CHGNet energy evaluator for candidates and complete reference pools.

Raising the Figure 5 energy threshold from ≤50 to ≤100 meV/atom moves 254 points from II to I and 1,296 from IV to III. The displayed window still contains 10,279 points, with 931 outside it. The signed full-range comparison retains its original 50 meV/atom guide and is labeled as a historical comparison. The new strict screening supplement displays all 11,210 points with a nonnegative screening energy axis.

| Screen | I | II | III | IV |
| --- | ---: | ---: | ---: | ---: |
| Main Figure 5, previous ≤50 meV/atom and ≥0.5 T | 969 | 1,556 | 1,979 | 6,706 |
| Main Figure 5, updated ≤100 meV/atom and ≥0.5 T | 1,223 | 1,302 | 3,275 | 5,410 |
| Strict, ≤25 meV/atom and >1.5 T | 87 | 392 | 1,758 | 8,973 |

Quadrants use the complete-case denominators. In the sensitivity table, denominators stay fixed at the original complete or QC population of each generator or cohort. Ranks are reported separately by qualifying count, complete-case fraction and confirmed fraction of all QC structures. The table also gives the size of the eligible subset for each scenario.

| Polarization exclusion | Main, keep signed negatives | Main, exclude signed negatives | Strict, keep signed negatives | Strict, exclude signed negatives |
| --- | ---: | ---: | ---: | ---: |
| None | 1,223 | 1,050 | 87 | 77 |
| >3 T | 1,157 | 990 | 49 | 45 |
| >5 T | 1,205 | 1,032 | 79 | 69 |
| >10 T | 1,223 | 1,050 | 87 | 77 |

The main-screen generator ranking by complete-case fraction is unchanged across these scenarios. On the strict screen, excluding predictions above 3 T puts CrystaLLM ahead of MatterGen by complete-case fraction, although MatterGen still has the most qualifying candidates. When that scenario also excludes negative signed distances, Con-CDVAE and Crys-JEPA tie at zero. The 3, 5 and 10 T cutoffs follow the preceding magnetic outlier audit. High polarization can reflect small generated cell volumes. The cutoffs are sensitivity scenarios. [Magnetization outlier audit](../magnetization_release.md#extreme-predictions)

[Quadrant counts and shares by generator and cohort](../../reproduced/physical_evaluation/publication_typography/quadrant_counts.csv) · [Candidate assignments](../../reproduced/physical_evaluation/publication_typography/screening_points.csv) · [Strict candidate list](../../reproduced/physical_evaluation/publication_typography/strict_qualified_candidates.csv) · [Sensitivity counts and ranks](../../reproduced/physical_evaluation/publication_typography/screening_sensitivity.csv)

## Updated captions

**Figure 5. Predicted energy above hull and magnetic polarization.** Panel A shows 11,210 candidates with complete Mode B references. Panels B–F show the five generators. The nonnegative screening energy is max(0, signed reference hull distance). The vertical guide marks 100 meV/atom, and the horizontal guide marks 0.5 T. I, in green, is the target region at energy ≤100 meV/atom and polarization ≥0.5 T. II, in ochre, has high polarization and higher energy. III, in blue, has low polarization and low energy. IV, in grey, has low polarization and higher energy. The hull axis uses a base-10 symmetric logarithmic scale with a linear region up to 50 meV/atom. The polarization axis is linear. Circles show Base and triangles show FT or Refined. Open and filled diamonds show cohort medians. Arrows run from Base to FT or Refined medians. Medians use all complete cases. Of the 931 points outside the plotted window, 655 are outside only the energy range, 214 only the polarization range, and 62 both. All remain in the source table.

**Supplementary figure. Strict physical screening with complete Mode B references.** The panels show all 11,210 complete candidates, pooled in A and split by generator in B–F. The four regions use the same colors as Figure 5. The green target region requires nonnegative screening energy ≤25 meV/atom and predicted polarization strictly >1.5 T. Values at exactly 1.5 T belong to the low-polarization regions. Circles and triangles distinguish Base and FT or Refined; open and filled diamonds represent their medians. Arrows show the median shifts. The hull axis uses the same transformation as Figure 5. The quadrant counts and candidate list use all 11,210 complete cases.

**Supplementary signed full-range comparison.** This companion view shows the signed Mode B hull distances and predicted polarization for all 11,210 complete cases. It retains the original 50 meV/atom and 0.5 T reference guides. The signed hull axis uses a base-10 symmetric logarithmic scale with a linear threshold of 25 meV/atom.

```powershell
.venv/Scripts/python.exe scripts/analysis/build_publication_typography_previews.py
```

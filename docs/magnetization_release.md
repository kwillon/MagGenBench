# Magnetization after volume normalization

## Methods

We included all 12,280 structures that passed corrected periodic QC. All have a saved DXMag moment and a valid magnetic unit conversion. We used no hull filter. For each structure, we multiplied the signed moment in μB per formula unit by the number of formula units per cell, Z. We divided the cell volume by Z for the volume per formula unit and used the atom count from the stored cell composition for the volume per atom. We converted the moment to SI and divided it by the cell volume or cell mass to obtain volumetric or mass magnetization. Predicted magnetic polarization is μ₀M. We checked the conversions against the saved results.

We report the median, the 25th and 75th percentiles, the IQR width and the 5th and 95th percentiles for each quantity. Threshold shares count signed predictions strictly above the threshold and use the full cohort as denominator. [Candidate values](../reproduced/physical_evaluation/publication_release/magnetization_supplement/magnetization_candidates.csv) · [Cohort statistics](../reproduced/physical_evaluation/publication_release/magnetization_supplement/magnetization_cohort_summary.csv) · [Threshold counts and shares](../reproduced/physical_evaluation/publication_release/magnetization_supplement/magnetization_thresholds.csv)

## Results

| Generator | Base → FT or Refined n | Median moment (μB/f.u.) | Median volume (Å³/f.u.) | Median M (kA/m) | Median polarization (T) |
| --- | ---: | ---: | ---: | ---: | ---: |
| MatterGen | 1,657 → 1,376 | 1.901 → 3.273 | 92.57 → 82.54 | 180.7 → 331.3 | 0.227 → 0.416 |
| Con-CDVAE | 1,864 → 1,299 | 1.208 → 3.125 | 175.09 → 95.29 | 58.0 → 295.8 | 0.073 → 0.372 |
| CrystalFormer | 1,083 → 1,379 | 0.536 → 2.309 | 58.03 → 51.18 | 76.3 → 433.0 | 0.096 → 0.544 |
| CrystaLLM | 98 → 217 | 1.445 → 2.821 | 120.65 → 48.53 | 111.4 → 484.9 | 0.140 → 0.609 |
| Crys-JEPA | 1,764 → 1,543 | 0.753 → 0.435 | 100.15 → 79.39 | 62.1 → 39.7 | 0.078 → 0.050 |

MatterGen FT had the highest median moment per formula unit. After volume normalization, CrystaLLM FT and CrystalFormer FT had the highest median polarization. They also had the largest shares above 0.5 T, at 55.8% (121/217) and 53.7% (741/1,379). Across all cohorts, 2,622 (21.35%), 993 (8.09%), 482 (3.93%) and 360 (2.93%) predictions exceeded 0.5, 1, 1.5 and 2 T, respectively. Crys-JEPA Refined had a lower median than Base, while its share above 0.5 T was slightly higher, at 3.56% versus 2.44%.

### Moment and volume contributions

We decomposed the difference in **mean** signed M using every candidate. For each cohort, let m be the moment per formula unit and w = 1/(volume per formula unit). Mean M equals the unit conversion factor times [mean(m) × mean(w) + covariance(m, w)]. We split the change in the product symmetrically by multiplying each variable's change by the average of the two cohorts' means for the other variable. The third term is the change in covariance. The table above uses medians calculated directly from per-candidate values.

| Generator | Change in mean M (kA/m) | Moment term | Inverse-volume term | Covariance term |
| --- | ---: | ---: | ---: | ---: |
| MatterGen | +133.6 | +153.3 | +10.2 | −29.9 |
| Con-CDVAE | +480.4 | +253.6 | +177.5 | +49.2 |
| CrystalFormer | +631.1 | +535.4 | +67.4 | +28.3 |
| CrystaLLM | +581.2 | +179.8 | +384.3 | +17.1 |
| Crys-JEPA | +4.7 | −40.8 | +43.1 | +2.3 |

The moment term was the largest positive term for MatterGen, Con-CDVAE and CrystalFormer. The inverse-volume term was largest for CrystaLLM. For Crys-JEPA, the two terms nearly canceled. The small rise in mean M and the lower median reflect different parts of the distribution. [Full Base and adapted comparison](../reproduced/physical_evaluation/publication_release/magnetization_supplement/magnetization_base_vs_adapted.csv)

### Extreme predictions

There were 276 predictions above 3 T, 118 above 5 T and four above 10 T. CrystalFormer FT supplied 146 of the 276 above 3 T and Con-CDVAE FT supplied 63. The group above 3 T had a median moment of 4.68 μB/f.u. and a median volume of 11.17 Å³/atom. The group at or below 3 T had medians of 1.46 μB/f.u. and 14.42 Å³/atom. The largest value was 12.73 T for an Fe candidate from Con-CDVAE FT with 4.29 Å³/atom. The small volume and the predicted moment both enter this value directly. There were 235 negative predictions, with a minimum of −0.0346 T. All signed values are preserved. [Extreme candidates](../reproduced/physical_evaluation/publication_release/magnetization_supplement/magnetization_extremes.csv) · [Upper-tail counts by cohort](../reproduced/physical_evaluation/publication_release/magnetization_supplement/magnetization_upper_tail_counts.csv)

## Limitations

DXMag is composition-based. The conversion uses the generated cell volume, so a compressed geometry can inflate M and μ₀M even after structural QC. Changes in volume per formula unit also reflect differences in the formulas sampled. The mean decomposition describes independent Base and FT or Refined cohorts and does not establish causal effects. Small cohorts, especially CrystaLLM Base, have fewer candidates. Thermodynamic coverage does not enter this analysis. The magnetic quantities are predictions for generated structures. Experimental saturation magnetization was not measured.

## Three-panel diagnostic caption

**Magnetic moment, volume and predicted polarization after structural QC.** A shows the signed DXMag magnetic moment per formula unit. B shows the volume per formula unit. C shows the signed predicted polarization, μ₀M. The figure includes all 12,280 structures in the ten QC cohorts, regardless of hull coverage. Diamonds show medians. Open diamonds mark Base, and filled diamonds mark FT or Refined. Thick lines span the 25th to 75th percentiles. Thin lines span the 5th to 95th percentiles. A and C use symmetric logarithmic axes with a linear region within ±1 μB/f.u. and ±0.1 T, respectively. B uses a logarithmic axis. The source table retains values outside the plotted percentile intervals.

[Diagnostic PDF](../reproduced/physical_evaluation/publication_release/magnetization_supplement/magnetization_supplement.pdf) · [Original 450 dpi PNG](../reproduced/physical_evaluation/publication_release/generator_benchmark/layout_final/supp_magnetization.png) · [Predicted magnetic polarization distributions (Figure S6)](../paper/supporting_information/supp06_magnetic_polarization.pdf)

```powershell
.venv/Scripts/python.exe scripts/analysis/build_release_magnetization.py
```

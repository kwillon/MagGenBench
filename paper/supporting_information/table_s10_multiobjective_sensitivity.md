# Table S10. Alternative chemical objectives and QC-retention sensitivity

All yields use 2,000 generated structures per set and contributions from final QC-retained structures. Each criterion is maximized and min–max normalized across the ten sets. Equal-weight scores average the normalized values. Rank 1 is best. Frequencies use 20,000 Dirichlet weight vectors with all concentration parameters equal to one (seed 1984). One draw contributes 0.005 percentage points. FT means fine-tuned. The 2D variants remove the independent QC-retention objective while keeping the same QC filter and generation denominator for the two remaining yields. Presence yields count accepted structures with any member of the specified group. Atomic-content yields sum the atomic fractions for that group over accepted structures.

## A

Objectives are QC retention, unique reduced-formula yield and 3d presence yield. The Pareto front contains 5 sets.

| Generated set | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- |
| MatterGen Base | Yes | 0.8450 | 1 | 44.820 | 100.000 |
| MatterGen FT | Yes | 0.6442 | 5 | 6.040 | 52.360 |
| Con-CDVAE Base | Yes | 0.8203 | 2 | 49.140 | 100.000 |
| Con-CDVAE FT | Yes | 0.6400 | 6 | 0.000 | 52.230 |
| CrystalFormer Base | No | 0.3679 | 8 | 0.000 | 0.890 |
| CrystalFormer FT | Yes | 0.6723 | 4 | 0.000 | 98.875 |
| CrystaLLM Base | No | 0.0000 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | No | 0.0653 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | No | 0.7721 | 3 | 0.000 | 70.805 |
| Crys-JEPA Refined | No | 0.4378 | 7 | 0.000 | 24.840 |

## B

Objectives are QC retention, unique reduced-formula yield, 3d presence yield and configured lanthanide presence yield. The Pareto front contains 5 sets.

| Generated set | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- |
| MatterGen Base | Yes | 0.8648 | 2 | 42.210 | 100.000 |
| MatterGen FT | Yes | 0.4832 | 6 | 0.495 | 36.455 |
| Con-CDVAE Base | Yes | 0.8652 | 1 | 57.295 | 100.000 |
| Con-CDVAE FT | Yes | 0.4828 | 7 | 0.000 | 21.760 |
| CrystalFormer Base | No | 0.3746 | 8 | 0.000 | 25.330 |
| CrystalFormer FT | Yes | 0.5075 | 4 | 0.000 | 71.525 |
| CrystaLLM Base | No | 0.0032 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | No | 0.0503 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | No | 0.7995 | 3 | 0.000 | 89.660 |
| Crys-JEPA Refined | No | 0.4858 | 5 | 0.000 | 55.270 |

## C

Objectives are QC retention, unique reduced-formula yield, 3d atomic content yield and configured lanthanide atomic content yield. The Pareto front contains 7 sets.

| Generated set | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- |
| MatterGen Base | Yes | 0.7858 | 1 | 63.845 | 100.000 |
| MatterGen FT | Yes | 0.4832 | 5 | 6.965 | 46.990 |
| Con-CDVAE Base | Yes | 0.6540 | 3 | 17.210 | 79.385 |
| Con-CDVAE FT | Yes | 0.4617 | 7 | 0.000 | 22.930 |
| CrystalFormer Base | No | 0.3783 | 8 | 0.000 | 29.755 |
| CrystalFormer FT | Yes | 0.4819 | 6 | 0.000 | 55.470 |
| CrystaLLM Base | No | 0.0018 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | No | 0.0510 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | Yes | 0.6880 | 2 | 6.795 | 98.255 |
| Crys-JEPA Refined | Yes | 0.5799 | 4 | 5.185 | 67.215 |

## S1-2D

Objectives are unique reduced-formula yield and 3d atomic content yield. The Pareto front contains 6 sets.

| Generated set | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- |
| MatterGen Base | Yes | 0.7105 | 1 | 31.800 | 100.000 |
| MatterGen FT | Yes | 0.6045 | 2 | 37.875 | 59.740 |
| Con-CDVAE Base | Yes | 0.5493 | 5 | 30.325 | 50.540 |
| Con-CDVAE FT | Yes | 0.5828 | 4 | 0.000 | 76.735 |
| CrystalFormer Base | No | 0.2425 | 8 | 0.000 | 5.045 |
| CrystalFormer FT | Yes | 0.5948 | 3 | 0.000 | 94.955 |
| CrystaLLM Base | No | 0.0000 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | No | 0.0666 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | Yes | 0.5483 | 6 | 0.000 | 96.745 |
| Crys-JEPA Refined | No | 0.2507 | 7 | 0.000 | 16.240 |

## S2-2D

Objectives are unique reduced-formula yield and configured lanthanide atomic content yield. The Pareto front contains 4 sets.

| Generated set | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- |
| MatterGen Base | Yes | 0.7953 | 2 | 5.175 | 100.000 |
| MatterGen FT | No | 0.1045 | 8 | 0.000 | 0.000 |
| Con-CDVAE Base | Yes | 0.7587 | 3 | 24.120 | 100.000 |
| Con-CDVAE FT | No | 0.1500 | 7 | 0.000 | 0.000 |
| CrystalFormer Base | No | 0.4337 | 5 | 0.000 | 100.000 |
| CrystalFormer FT | No | 0.1850 | 6 | 0.000 | 0.000 |
| CrystaLLM Base | No | 0.0036 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | No | 0.0196 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | Yes | 0.8250 | 1 | 35.085 | 100.000 |
| Crys-JEPA Refined | Yes | 0.7304 | 4 | 35.620 | 100.000 |

## S3-2D

Objectives are unique reduced-formula yield and configured 3d/lanthanide union presence yield. The Pareto front contains 2 sets.

| Generated set | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- |
| MatterGen Base | Yes | 0.8756 | 1 | 57.390 | 100.000 |
| MatterGen FT | No | 0.5415 | 6 | 0.000 | 36.480 |
| Con-CDVAE Base | Yes | 0.8312 | 2 | 42.610 | 100.000 |
| Con-CDVAE FT | No | 0.5606 | 5 | 0.000 | 67.140 |
| CrystalFormer Base | No | 0.3301 | 8 | 0.000 | 6.710 |
| CrystalFormer FT | No | 0.5876 | 4 | 0.000 | 93.290 |
| CrystaLLM Base | No | 0.0000 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | No | 0.0584 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | No | 0.7721 | 3 | 0.000 | 74.830 |
| Crys-JEPA Refined | No | 0.3492 | 7 | 0.000 | 21.550 |

[Corrected composition inputs](../../reproduced/physical_evaluation/publication_release/composition_publication_dataset.csv) · [Historical criteria definitions](../../tables/figure_sources/figure8/figure08_criteria_metrics_v2.csv) · [Historical ablation definitions](../../tables/figure_sources/figure8/figure08_ablation_metrics_v2.csv) · [Numerical audit](sections_36_37_numerical_replacements.md)

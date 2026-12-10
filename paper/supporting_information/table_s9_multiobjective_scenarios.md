# Table S9. Multiobjective scenarios for the ten generated sets

All yields use 2,000 generated structures per set and contributions from final QC-retained structures. Each criterion is maximized and min–max normalized across the ten sets. Equal-weight scores average the normalized values. Rank 1 is best. Frequencies use 20,000 Dirichlet weight vectors with all concentration parameters equal to one (seed 1984). One draw contributes 0.005 percentage points. FT means fine-tuned. Figure 7A shows the five underlying yields. Figure 7B–D show the S1 Pareto front, rank distribution and top-five frequencies, respectively.

## S1

The chemical objective sums the configured 3d atomic fractions over retained structures.

| Generated set | QC retention (%) | Unique formula yield (%) | Chemical yield (%) | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MatterGen Base | 82.85 | 69.60 | 38.98 | Yes | 0.7679 | 1 | 32.515 | 100.000 |
| MatterGen FT | 68.80 | 20.60 | 57.18 | Yes | 0.6442 | 4 | 25.660 | 65.115 |
| Con-CDVAE Base | 93.20 | 92.10 | 7.50 | Yes | 0.6995 | 2 | 41.825 | 74.275 |
| Con-CDVAE FT | 64.95 | 28.70 | 49.85 | Yes | 0.6152 | 6 | 0.000 | 48.500 |
| CrystalFormer Base | 54.15 | 37.60 | 6.90 | No | 0.3476 | 8 | 0.000 | 0.935 |
| CrystalFormer FT | 68.95 | 34.00 | 47.94 | Yes | 0.6384 | 5 | 0.000 | 97.965 |
| CrystaLLM Base | 4.90 | 1.70 | 2.07 | No | 0.0000 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | 10.85 | 4.95 | 7.42 | No | 0.0668 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | 88.20 | 86.50 | 10.81 | Yes | 0.6800 | 3 | 0.000 | 87.030 |
| Crys-JEPA Refined | 77.15 | 43.35 | 4.30 | No | 0.4398 | 7 | 0.000 | 26.180 |

## S2

The chemical objective sums the configured lanthanide atomic fractions over retained structures.

| Generated set | QC retention (%) | Unique formula yield (%) | Chemical yield (%) | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MatterGen Base | 82.85 | 69.60 | 8.69 | Yes | 0.8245 | 3 | 2.510 | 100.000 |
| MatterGen FT | 68.80 | 20.60 | 0.0045 | No | 0.3109 | 8 | 0.000 | 0.000 |
| Con-CDVAE Base | 93.20 | 92.10 | 5.36 | Yes | 0.8392 | 2 | 40.825 | 100.000 |
| Con-CDVAE FT | 64.95 | 28.70 | 0.02 | No | 0.3267 | 7 | 0.000 | 0.000 |
| CrystalFormer Base | 54.15 | 37.60 | 4.87 | No | 0.4751 | 5 | 0.000 | 78.520 |
| CrystalFormer FT | 68.95 | 34.00 | 0.14 | No | 0.3651 | 6 | 0.000 | 21.480 |
| CrystaLLM Base | 4.90 | 1.70 | 0.08 | No | 0.0024 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | 10.85 | 4.95 | 0.04 | No | 0.0356 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | 88.20 | 86.50 | 7.37 | Yes | 0.8645 | 1 | 31.340 | 100.000 |
| Crys-JEPA Refined | 77.15 | 43.35 | 10.35 | Yes | 0.7597 | 4 | 25.325 | 100.000 |

## S3

The chemical objective counts retained structures with at least one configured 3d element or lanthanide. A structure containing both groups is counted once.

| Generated set | QC retention (%) | Unique formula yield (%) | Chemical yield (%) | Pareto-efficient | Equal-weight score | Rank | First (%) | Top 5 (%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MatterGen Base | 82.85 | 69.60 | 77.90 | Yes | 0.8780 | 2 | 42.975 | 100.000 |
| MatterGen FT | 68.80 | 20.60 | 68.70 | No | 0.6022 | 5 | 0.000 | 46.740 |
| Con-CDVAE Base | 93.20 | 92.10 | 53.25 | Yes | 0.8874 | 1 | 57.025 | 100.000 |
| Con-CDVAE FT | 64.95 | 28.70 | 64.95 | No | 0.6004 | 6 | 0.000 | 30.955 |
| CrystalFormer Base | 54.15 | 37.60 | 24.10 | No | 0.4060 | 8 | 0.000 | 1.225 |
| CrystalFormer FT | 68.95 | 34.00 | 64.60 | No | 0.6335 | 4 | 0.000 | 98.165 |
| CrystaLLM Base | 4.90 | 1.70 | 4.90 | No | 0.0000 | 10 | 0.000 | 0.000 |
| CrystaLLM FT | 10.85 | 4.95 | 10.80 | No | 0.0614 | 9 | 0.000 | 0.000 |
| Crys-JEPA Base | 88.20 | 86.50 | 49.15 | No | 0.8292 | 3 | 0.000 | 88.325 |
| Crys-JEPA Refined | 77.15 | 43.35 | 22.25 | No | 0.5055 | 7 | 0.000 | 34.590 |

[Released inputs](../../reproduced/physical_evaluation/publication_release/source_tables/) · [Saved Pareto table](../../tables/figure_sources/figure8/figure08_scenario_pareto_v2.csv) · [Approved Figure 7](../figures/fig07_multiobjective.pdf)

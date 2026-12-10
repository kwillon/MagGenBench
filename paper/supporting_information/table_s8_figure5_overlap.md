# Table S8. Pairwise overlap and sliced Wasserstein-1 distance between generator families

The analysis used 11,210 structures with complete Mode B estimates. Family sizes after pooling Base and FT or Refined were MatterGen (2,866), Con-CDVAE (2,659), CrystalFormer (2,317), CrystaLLM (314) and Crys-JEPA (3,054). The two properties were predicted nonnegative energy above hull (meV/atom) and signed predicted magnetic polarization (T), standardized over the full eligible population.

| Generator family pair | OVL (15 × 15) | Pointwise 95% CI | SWD₁ | Pointwise 95% CI |
| --- | ---: | --- | ---: | --- |
| MatterGen / Con-CDVAE | 0.890 | [0.872, 0.907] | 0.186 | [0.170, 0.208] |
| MatterGen / CrystalFormer | 0.277 | [0.258, 0.294] | 1.078 | [1.033, 1.121] |
| MatterGen / CrystaLLM | 0.124 | [0.089, 0.156] | 1.317 | [1.203, 1.430] |
| MatterGen / Crys-JEPA | 0.807 | [0.793, 0.820] | 0.347 | [0.330, 0.364] |
| Con-CDVAE / CrystalFormer | 0.290 | [0.269, 0.305] | 1.034 | [0.988, 1.083] |
| Con-CDVAE / CrystaLLM | 0.118 | [0.087, 0.152] | 1.301 | [1.191, 1.416] |
| Con-CDVAE / Crys-JEPA | 0.813 | [0.798, 0.827] | 0.240 | [0.221, 0.261] |
| CrystalFormer / CrystaLLM | 0.675 | [0.596, 0.692] | 0.411 | [0.324, 0.525] |
| CrystalFormer / Crys-JEPA | 0.427 | [0.403, 0.449] | 1.053 | [1.008, 1.100] |
| CrystaLLM / Crys-JEPA | 0.286 | [0.253, 0.320] | 1.275 | [1.150, 1.393] |

**Note.** OVL is the overlap coefficient of two normalized histograms. SWD₁ is the sliced Wasserstein-1 distance across 128 fixed directions in standardized coordinates. The pointwise 95% confidence intervals (CIs) are percentile intervals from 500 within-family bootstrap replicates. The smaller CrystaLLM sample limits precision in comparisons that involve this family. [Methods](figure5_overlap_methods.md) · [Full-precision results](../../tables/figure_sources/figure5_overlap_mode_b/pairwise_overlap.csv)

## Main findings

OVL ranged from 0.118 to 0.890 (median 0.359), and SWD₁ ranged from 0.186 to 1.317 (median 1.044). MatterGen and Con-CDVAE had the greatest overlap and the smallest distance. Con-CDVAE and CrystaLLM had the lowest overlap on the primary grid, while MatterGen and CrystaLLM had the largest distance.

Median OVL was 0.424, 0.359 and 0.340 on the 10 × 10, 15 × 15 and 20 × 20 grids, respectively. Across these resolutions, the largest within-pair change was 0.141. A half-bin shift changed OVL by up to 0.243. Both maxima occurred for MatterGen and Crys-JEPA. MatterGen and Con-CDVAE had the highest overlap at every resolution, after half-bin shifts, and in the median equal-size subsample at each resolution. The pair with the lowest overlap changed between the two CrystaLLM comparisons with MatterGen and Con-CDVAE. [Grid-origin sensitivity](../../tables/figure_sources/figure5_overlap_mode_b/grid_origin_sensitivity.csv) · [Resolution and equal-size sampling results](../../tables/figure_sources/figure5_overlap_mode_b/pairwise_overlap.csv)

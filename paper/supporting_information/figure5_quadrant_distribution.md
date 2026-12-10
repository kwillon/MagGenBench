# Table S11. Distribution of generated structures across the four regions of Figure 5

**Caption.** Counts are based on the 11,210 QC-accepted structures with complete Mode B estimates. Mode B uses consistent CHGNet energies for candidates and reference phases and requires complete reference coverage. Counts span the full range of screening energy and signed predicted magnetic polarization, including the 931 evaluations outside the Figure 5 display window. The screening energy *E*<sub>screen</sub> is the greater of zero and the signed hull distance. Region I has *E*<sub>screen</sub> ≤ 100 meV/atom and *J* ≥ 0.5 T. Region II has *E*<sub>screen</sub> > 100 meV/atom and *J* ≥ 0.5 T. Region III has *E*<sub>screen</sub> ≤ 100 meV/atom and *J* < 0.5 T. Region IV has *E*<sub>screen</sub> > 100 meV/atom and *J* < 0.5 T. Region I yield uses 2,000 generated structures per set and 20,000 overall as its denominators. FT denotes fine-tuned.

| Generated set | QC-accepted structures | Complete evaluations | Region I, n | Region II, n | Region III, n | Region IV, n | Region I yield (% of generated structures) |
|---|---:|---:|---:|---:|---:|---:|---:|
| MatterGen Base | 1,657 | 1,539 | 466 | 16 | 912 | 145 | 23.30 |
| MatterGen FT | 1,376 | 1,327 | 469 | 85 | 727 | 46 | 23.45 |
| Con-CDVAE Base | 1,864 | 1,418 | 2 | 11 | 318 | 1,087 | 0.10 |
| Con-CDVAE FT | 1,299 | 1,241 | 207 | 248 | 437 | 349 | 10.35 |
| CrystalFormer Base | 1,083 | 996 | 2 | 75 | 58 | 861 | 0.10 |
| CrystalFormer FT | 1,379 | 1,321 | 59 | 650 | 35 | 577 | 2.95 |
| CrystaLLM Base | 98 | 97 | 2 | 18 | 1 | 76 | 0.10 |
| CrystaLLM FT | 217 | 217 | 11 | 110 | 2 | 94 | 0.55 |
| Crys-JEPA Base | 1,764 | 1,550 | 4 | 36 | 207 | 1,303 | 0.20 |
| Crys-JEPA Refined | 1,543 | 1,504 | 1 | 53 | 578 | 872 | 0.05 |
| **Total** | **12,280** | **11,210** | **1,223** | **1,302** | **3,275** | **5,410** | **6.12** |

Region IV accounted for 48.3% of complete evaluations and was the largest region overall. MatterGen Base and FT supplied 935 of the 1,223 Region I candidates (76.5%), with yields of 23.30% and 23.45%, respectively. Con-CDVAE showed the largest increase in Region I yield, from 0.10% in Base to 10.35% in FT. CrystalFormer FT contributed 650 candidates to Region II, or 49.9% of that region's total.

The companion CSV gives each region's percentage of complete evaluations and the counts under the restrictive screen (*E*<sub>screen</sub> ≤ 25 meV/atom and *J* > 1.5 T). [Companion CSV](figure5_quadrant_distribution.csv)

The counts were taken from the benchmark and checked against the Figure 5 plot points and candidate master. [Saved quadrant counts](../../reproduced/physical_evaluation/publication_release/generator_benchmark/source_quadrants.csv) · [Benchmark summary](../../reproduced/physical_evaluation/publication_release/generator_benchmark/generator_physical_summary.csv) · [Figure 5 plot points](../../reproduced/physical_evaluation/publication_release/source_tables/figure5_plot_points.csv) · [Physical candidate master](../../reproduced/physical_evaluation/publication_release/candidate_characterization/physical_candidate_master.csv)

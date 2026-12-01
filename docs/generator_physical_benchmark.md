# Generator-level physical benchmark

## Results

The unit of comparison is the cohort. Each of the ten cohorts has 2,000 generated structures. In total, 12,280 structures passed structural QC and 11,210 had complete Mode B estimates. Of the 1,070 QC structures without a complete estimate, 927 have approximate estimates, 139 lack an elemental reference, and four lack candidate energy. The primary condition is energy above hull ≤100 meV/atom and predicted polarization ≥0.5 T. The strict condition is ≤25 meV/atom and >1.5 T.

| Cohort | QC | Complete | Primary / 2,000 | Strict / 2,000 |
| --- | ---: | ---: | ---: | ---: |
| MatterGen Base | 1,657 | 1,539 | 466 (23.30%) | 38 (1.90%) |
| MatterGen FT | 1,376 | 1,327 | 469 (23.45%) | 29 (1.45%) |
| Con-CDVAE Base | 1,864 | 1,418 | 2 (0.10%) | 0 |
| Con-CDVAE FT | 1,299 | 1,241 | 207 (10.35%) | 6 (0.30%) |
| CrystalFormer Base | 1,083 | 996 | 2 (0.10%) | 0 |
| CrystalFormer FT | 1,379 | 1,321 | 59 (2.95%) | 8 (0.40%) |
| CrystaLLM Base | 98 | 97 | 2 (0.10%) | 1 (0.05%) |
| CrystaLLM FT | 217 | 217 | 11 (0.55%) | 5 (0.25%) |
| Crys-JEPA Base | 1,764 | 1,550 | 4 (0.20%) | 0 |
| Crys-JEPA Refined | 1,543 | 1,504 | 1 (0.05%) | 0 |

Confirmed qualifying counts include only complete Mode B evaluations. An upper bound additionally counts QC candidates whose known polarization can pass and whose available partial hull cannot yet rule out qualification. In a fixed energy convention, adding competing phases can only raise the predicted screening distance. Under these assumptions, the main total is 1,223–1,244 and the strict total is 87–87. These are coverage bounds. The table files include all three denominators, separate upper bounds, and median, 25th percentile, 75th percentile and IQR. Energy and quadrants use complete cases. Magnetic estimates are reported for all QC structures and rechecked for the complete cases.

Con-CDVAE had the largest primary yield gain after FT at +10.25 percentage points and +205 candidates. Its median energy fell from 184.1 to 97.4 meV/atom, and its target-quadrant share rose by 16.54 percentage points among complete cases. MatterGen gained only three primary qualifiers after FT despite a +5.06 percentage point gain in the target quadrant. It retained fewer QC and complete candidates. Crys-JEPA Refined had lower median energy than Base, but also lower median magnetization and three fewer primary qualifiers. The comparisons use separate Base and adapted populations.

CrystaLLM FT and CrystalFormer FT had the two highest QC median magnetizations, at 484.9 and 433.0 kA/m. Their median energies were about 6,167 and 2,693 meV/atom. MatterGen FT and Base had the two lowest median energies, at 24.6 and 24.8 meV/atom. These criteria and the two screening yields are ranked independently. Shared counts receive the same competition rank.

The direction of the median magnetization change is the same in the full QC set and in the complete Mode B subset for all five generators. The four FT cohorts gain, while Crys-JEPA Refined falls relative to Base. The comparison table gives both sets of medians and the changes in all four quadrant shares.

## Discussion

The primary rank is sensitive to diagnostic handling in the two MatterGen cohorts. With all complete estimates, FT ranks first at 469 and Base second at 466. At J ≤3 T, Base ranks first at 456 and FT second at 448. Omitting negative signed estimates also puts Base first, at 412 versus 357 for FT. For the strict screen, Base stays first. The ≤3 T filter moves CrystaLLM FT from fifth to third, shifts CrystalFormer FT from third to fourth, and puts Con-CDVAE FT in a tie for fifth. The complete strict count falls from 87 to 49. These diagnostic variants leave the 2,000 generated denominator fixed. The archived Stage 4 threshold grid uses inclusive J cutoffs and its original hull tolerance. It provides a separate sensitivity check. The exact strict >1.5 T rule is used for the main strict results.

There are two distinct reasons to treat very large predicted polarization carefully. The earlier full-QC outlier audit found compressed cells, where dividing by a very small volume increases the polarization. The 38 strict candidates above 3 T are elemental Fe or Co, with volumes 0.896–1.052 times the same-element MP reference. Their median predicted moment is 4.68 μB per atom. Strong compression under the previous 0.85 volume diagnostic does not explain that group. The composition-based DXMag moment is a separate concern. In particular, J ≤3 T removes 20 of MatterGen FT's 29 strict qualifiers. The diagnostic cutoff measures how strongly extreme predictions affect the benchmark.

Xia et al. place polarization on the horizontal axis and energy above hull on the vertical axis in Figure 3C. Figure 3D compares the CGCNN and adaptive genetic algorithm search routes. Both panels use DFT properties for DFT-optimized Fe–Co–B structures, with a region of interest at ≤100 meV/atom and ≥1 T. This illustrates how to show two screening dimensions together. MagGenBench displays ML estimates for generated geometries and evaluates cohort yield at an equal generation budget. The single-cell views in Xia et al. Figure 4 motivate the optional illustration only. [Xia et al., PNAS 2022](https://doi.org/10.1073/pnas.2204485119)

## Limitations

Incomplete reference pools can affect comparisons, and complete-case energy distributions can differ from the full QC distributions. The model-based screening values carry uncertainty from the CHGNet and DXMag estimators and from the generated geometry. Negative signed distances are relative to the available reference hull. A high predicted moment, a favorable screening score, or an example structure does not establish experimental stability, magnetic order or novelty. There is no independent thermodynamic DFT validation. The diagnostic 3 T cutoff is a sensitivity test.

## Supplementary figure captions

**Generator-level physical benchmark.** A compares the four primary screening quadrants in the complete Mode B cases. I meets both limits, II meets only the polarization limit, III meets only the energy limit and IV meets neither. B shows confirmed candidates per 2,000 generated structures. The lighter bars use primary screening and the darker bars use strict screening. Hatching marks Base. C shows the archived energy-threshold sweep at J ≥0.5 T. Dashed lines are Base and solid lines are FT or Refined. D compares ranks under the original primary and strict screens and their diagnostic variants. E ≥0 means that the signed hull distance is nonnegative. Equal counts have the same competition rank.

**Illustrative cells from the saved generation sets.** One compound per cohort is selected if it passes the primary screen, has polarization ≤3 T and a nonnegative signed Mode B estimate, and has no recorded diagnostic physical flag. Selection uses the shortest distance to the middle of the eligible cohort's energy and polarization percentile ranks, with canonical ID as the tie-breaker. Each view shows the saved cell and atomic sites. Cohorts without an eligible compound are marked on the preview. The views illustrate the benchmark population.

## Reproduce from the checkout root

```powershell
.venv/Scripts/python.exe scripts/analysis/build_generator_physical_benchmark.py
.venv/Scripts/python.exe scripts/analysis/build_generator_structure_preview.py
.venv/Scripts/python.exe scripts/analysis/build_generator_publication_typography.py
.venv/Scripts/python.exe -m pytest tests/publication/test_generator_physical_benchmark.py tests/publication/test_candidate_publication.py tests/publication/test_publication_screening.py tests/publication/test_publication_typography.py tests/publication/test_manuscript_figure5_v2.py -q -p no:cacheprovider --junitxml=reproduced/physical_evaluation/publication_release/generator_benchmark/targeted.xml
.venv/Scripts/python.exe scripts/analysis/verify_generator_physical_benchmark.py
```

The first command verifies the archived threshold grid and the earlier primary and strict sensitivity table while aggregating the frozen candidate data. The second command reads only the selected cells from local CIFs and verifies their hashes. The third command reads the latest approved previews and saves a separate set of PDFs, 450 dpi PNGs, 178 mm proofs, measured font sizes and file hashes. It verifies that lettering changes leave page boxes, plot graphics and raster layers identical. Only visual previews of Figure 7 are produced. Its scientific protocol is kept as previously approved.

The final font table records the requested increases and the fitted sizes for each role. Narrow cohort labels in Figure 4 and the evaluator supplements wrap onto two lines. Some long labels in Figure 3, the magnetization supplement and the benchmark rank panel use smaller increases to keep their text clear at 178 mm. Figure 1 and Figure 2 hashes are checked against the inputs.

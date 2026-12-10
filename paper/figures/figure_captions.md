# Publication figure captions

## Figure 2

**Figure 2. Structural quality control across ten generated benchmark sets.**
(A) Retention for the MatterGen, Con-CDVAE, CrystalFormer and CrystaLLM Base
sets. (B) Retention for the four corresponding fine-tuned (FT) sets, in the
same model order and on the same scale as panel A. (C) Retention for Crys-JEPA
Base and Refined (Ref.). Bars are annotated with the number of structures
retained after structural quality control (QC) and the retention percentage.
Retention is calculated as the number with QC status `validated` divided by
the full harmonized benchmark population of the corresponding set (2000
structures), including retained and rejected structures. Raw generation
counts, which may be 2016 before benchmark harmonization, are not used as
these denominators. Family colors are preserved across Base and adapted
variants. (D) Registered primary rejection reasons for the five Base sets,
including Crys-JEPA Base: duplicates, charge-balance failure, crystallographic
information file (CIF) parse errors, implausible interatomic
distances and unrealistic density. Each cell gives the percentage of all
rejected structures in that set assigned the indicated registered primary
reason; the rejected population size is shown beside each row. These are
registered primary reasons, not an exhaustive inventory of every defect in
each structure. Counts in A-C describe structural QC retention and do not
require successful CHGNet energy predictions, DXMag magnetic predictions or
descriptor records.

## Figure 3

**Figure 3. Magnetic-domain composition and local environments across ten
structurally retained benchmark sets (12,280 structures).** Each set starts
from 2000 harmonized benchmark structures; its post-QC population, not
the raw generation count or the number of successful energy/magnetism
predictions, defines the descriptor audit population.
(A) Prevalence (top) and atomic fraction distribution (bottom) for
configured 3d transition metals. (B) The corresponding prevalence and
distribution for configured lanthanides. The boxplots in panels A and B
include only structures with a finite, nonzero value for the respective
atomic fraction.
Atomic fractions use all atoms in each structure as the denominator,
including fractional occupancies. The configured 3d set is Sc, Ti, V, Cr,
Mn, Fe, Co, Ni and Cu; the configured lanthanide set is Ce, Pr, Nd, Sm,
Eu, Gd, Tb, Dy, Ho, Er, Tm and Yb. Prevalence is the number of structures
with a finite positive fraction divided by the number with an available
finite fraction in the same QC-retained set; missing values are excluded
and are not replaced by zeros. The nonzero population size is indicated
by n+. (C) Distribution of the mean magnetic neighbor fraction over
configured magnetic sites, calculated only for applicable records and
including valid zero values. At each central magnetic site, the fraction
is the unweighted number of configured magnetic neighbors divided by its
total MinimumDistanceNN coordination, then averaged equally over central
magnetic sites. The configured magnetic set additionally includes Mo,
Ru, Rh, Pd, Re, Os and Ir. Neighborhoods use periodic structures, a 10 A
cutoff and a relative nearest-neighbor tolerance of 0.1, with
get_all_sites=false and use_weights=false. Applicable records have
magnetic_geometry_status=ok and a finite fraction. The number of
applicable records is indicated by n. Structures without configured
magnetic sites are not-applicable, and missing or failed geometry records are excluded
separately. These elemental and geometric heuristics do not establish
magnetic order or require successful CHGNet or DXMag predictions.
Model-family colors are shared across Base and adapted variants;
Base uses solid fill, and fine-tuned (FT) and Refined variants use the same
family hue with diagonal hatching in both bars and boxes. The shared legend defines these encodings. A dashed separator marks the Crys-JEPA Base
and Refined (Ref.) comparators. Boxes span the interquartile range with
median lines; whiskers extend to the most extreme values within 1.5
interquartile ranges, and outliers are not drawn.

## Figure 4

**Figure 4. MP-only magnetic-reference screening and retrospective DFT comparison.**
Panels A–C use the same archived SMACT 4.0.2 scoring protocol for all ten
cohorts, with 18,484 scored structures after the documented periodic-QC
exclusion. CrystalFormer FT contributes 1,999 of its 2,000 generated structures.
(A) Fraction of scored candidates closer to a magnetic than to the NM reference,
with reduced-formula cluster-bootstrap 95% confidence intervals.
(B) Magnetic-reference contrast, d(NM) - d(magnetic): thin intervals indicate
the 5th-95th percentiles, thick bands the interquartile range, and dark ticks
the medians.
(C) AFM, FM and FiM reference-branch fractions among magnetic-like candidates
(contrast > 0). Class colors have a separate legend.
Reference affinity is not a ground-state prediction.
(D) DFT magnetic confirmation among the selected MP-only magnetic-like
candidates for four Base generators, with Wilson 95% confidence intervals:
MatterGen 52/55, Con-CDVAE 57/73, CrystalFormer 27/45 and CrystaLLM 50/58.
DFT magnetic confirmation uses an absolute maximum local moment above
0.5 mu_B; the updated cohort contains 202 magnetic structures out of 324,
including 186 out of 231 magnetic-like candidates.
The historical DFT cohort was selected with the previous reference model;
this retrospective comparison is not an unbiased independent test of A-C.

## Figure S1

**Figure S1. Organization of the composition/symmetry and magnetic-sublattice geometry descriptor spaces across ten generated sets.**

## Figure S2

**Figure S2. Organization of the magnetically informed descriptor space across eight generated sets.** Panels A and B show
the composition/symmetry and magnetic-sublattice geometry PCA scores. Panel C
shows composition/symmetry centroid shifts for MatterGen, Con-CDVAE and Crys-JEPA.

## Figure S3

**Figure S3. Validation of the magnetic reference space representation against Materials Project annotations.**
(A) Row-normalized confusion matrix comparing the reference space assignments
with the known antiferromagnetic (AFM), ferromagnetic (FM), ferrimagnetic (FiM),
and nonmagnetic (NM) annotations for 8,000 crystal structures.
(B) Overall four-class agreement, magnetic sensitivity, NM specificity,
and binary balanced accuracy.

## Figure S4

**Figure S4. Classification agreement among magnetic reference branches.**
Row-normalized confusion matrix comparing the reference-space assignments with
Materials Project AFM, FM, and FiM annotations when classification is restricted
to the three magnetic reference branches. The overall three-class agreement was
75.18%. Off-diagonal values indicate the proportions of structures assigned to
a different magnetic reference category.

## Figure 5

**Figure 5. Predicted energy above hull and magnetic polarization.** A shows the 11,210 candidates with complete Mode B estimates. B–F show the five generators. The nonnegative screening distance is max(0, signed reference hull distance). The vertical guide marks 100 meV/atom and the horizontal guide marks 0.5 T. I, in green, is the target region at energy ≤100 meV/atom and polarization ≥0.5 T. II, in ochre, has high polarization and higher energy. III, in blue, has low polarization and low energy. IV, in grey, has low polarization and higher energy. The hull axis uses a base-10 symmetric log scale with a linear threshold of 50 meV/atom. Circles show Base and triangles show FT or Refined. Open and filled diamonds show cohort medians, respectively. Arrows run from Base to FT or Refined medians. Medians use all complete cases. The main window leaves 931 observations outside the plot, including 655 outside only the energy range, 214 outside only the polarization range, and 62 outside both.

Counts by generated set for all four regions are reported in [Table S11](../supporting_information/figure5_quadrant_distribution.md).

## Figure 6

**Figure 6. Compound classes and chemical diversity after structural QC.**
(A) Percentages within each of the ten corrected QC cohorts by compound
class. (B) Fine-tuned or Refined minus Base differences, in percentage
points. (C) Unique reduced formulas. (D) Unique reduced-formula and space
group pairs. The bar labels give the percentage and the unique count
divided by the corresponding cohort's QC-retained count.

## Figure 7

**Figure 7. Structural and chemical trade-offs and ranking sensitivity across ten generated sets.**
(A) QC retention, unique reduced-formula yield, 3d atomic-content yield,
configured-lanthanide atomic-content yield, and configured 3d/lanthanide
union-presence yield. Numbers are original percentages; colors are independently
min-max normalized within each metric across all ten sets. All yields use a
nominal harmonized generation budget of 2000 structures per set. Atomic-content
yields sum per-structure atomic fractions over QC-retained structures and divide
by this budget; union-presence yield counts accepted structures containing at
least one element from either configured group, counting each structure once.
(B) QC retention versus unique-formula yield for S1. Marker area increases with
3d atomic-content yield; colors identify generator families, and circles, squares
and diamonds distinguish Base, Fine-tuned and Refined variants. Dark outlines
identify the three-objective S1 Pareto frontier.
(C) S1 rank distributions across 20000 Dirichlet(1,1,1) objective-weight
combinations (seed 1984), applied to min-max-normalized QC retention,
unique-formula yield and 3d atomic-content yield. Color gives the percentage
of weight combinations at each rank (1 = best).
(D) Percentage of the same S1 weight combinations placing each generated set
among the top five, sorted in descending order. Labels retain the 0.005
percentage-point resolution of the sampled weights. Panel D is not a
first-place-frequency plot. Panels B-D concern S1 only; S2/S3 and criterion
ablation are documented in the Supporting Information. Ranking frequencies
describe sensitivity to the selected objectives and weights, not probabilities
of intrinsic superiority. These chemical proxies do not establish magnetic
order, moments or functional performance.

## Figure S5

**Figure S5. Comparison of thermodynamic evaluation protocols in the near-hull region.** (A) Paired signed
hull distances in the near-hull window. (B) Mode B minus Mode A versus the
mean of the two, with the pooled median difference marked by a dashed line.
Both density panels use the same color normalization and the same denominator
of 11,210 paired candidates. (C) Among candidates that pass at least one mode at each
energy threshold, the numbers at 25, 50 and 100 meV/atom are 1,878, 2,981 and
4,527. (D) Coverage is measured against each cohort's structural-QC population.

## Figure S6

**Figure S6. Predicted magnetic polarization distributions.**
The ten cohorts include all 12,280 structures that passed quality control,
regardless of hull coverage. Diamonds show medians. Open diamonds mark Base,
and filled diamonds mark FT or Refined. Thick lines span the 25th to 75th
percentiles, and thin lines span the 5th to 95th percentiles. The dashed guide
marks J = 0.5 T. The horizontal axis uses a symmetric log scale with a linear
range from −0.1 to 0.1 T. Polarization is predicted from the DXMag moment and
the generated cell volume.

## Figure S7

**Figure S7. Generator-level physical screening performance and ranking sensitivity.** A shows the fraction of evaluated structures
in four property regions among structures with complete CHGNet-based hull
estimates (Mode B). Each cohort uses its own number of complete estimates.
Region I meets both standard screening criteria. Region II meets only the
polarization criterion, region III meets only the energy criterion, and
region IV meets neither. B shows the fraction of all 2,000 generated
structures per cohort that meet both criteria for each screen. Lighter
bars show standard screening (Std., energy above hull ≤ 100 meV/atom
and J ≥ 0.5 T). Darker bars show high-magnetization screening (High,
energy above hull ≤ 25 meV/atom and J > 1.5 T). Hatching marks both bars
for every Base cohort, including MatterGen Base. C shows the screening
yield as the energy limit varies at fixed J ≥ 0.5 T. Dashed lines mark
Base, and solid lines mark FT or Refined. D ranks the ten cohorts by
screening yield. Equal yields receive the same rank. Diagnostic columns
apply an additional J ≤ 3 T limit. “Exclude negative ΔE” excludes
structures with negative signed hull distances. The screening denominator
is 2,000 generated structures per cohort throughout.

The focused landscape limits what is visible on the axes. The complete
estimates remain in the full-range figure and the original screening totals.
The separate 3 T diagnostic changes the standard count from 1,223 to 1,157
and the high-magnetization count from 87 to 49. All 38 high-magnetization
qualifiers above 3 T are elemental Fe or Co.

## Signed hull distances across the full range

**Signed hull distances across the full range.** The figure shows all 11,210 candidates with complete Mode B estimates, including extreme and negative predictions. The vertical guides mark zero and 100 meV/atom. The horizontal guide marks 0.5 T. The signed hull axis uses a base-10 symmetric log scale with a linear threshold of 25 meV/atom. The earlier 50 meV/atom version is archived alongside this figure.

## Strict physical screening near the hull

**Strict physical screening near the hull.** The window spans 0–100 meV/atom and 0–3 T. A shows the pooled candidates and B–F show the generators. The green target region requires screening energy ≤25 meV/atom and polarization strictly >1.5 T. II–IV use the same interpretation and colors as in Figure 5. Out of 11,210 complete candidates, 4,323 are visible and 6,887 lie outside the window. Of these, 6,381 exceed only the energy limit, 175 fall outside only the polarization range, and 331 fall outside both ranges. There are 230 predictions below 0 T and 276 above 3 T across the full population. Thirty-eight of the 87 strict qualifiers lie outside the window, all above 3 T. The plotting limits do not filter the candidate table. Circles and triangles show Base and FT or Refined. Open and filled diamonds show full-cohort medians where visible, and the arrows show median shifts. The full-range companion displays the complete distribution.

## Strict screening across the full range

**Strict screening across the full range.** The original full-range strict screen shows all 11,210 complete Mode B candidates using the four quadrants at 25 meV/atom and 1.5 T. The green region uses a strict polarization inequality. It has 87 members. The screening energy is nonnegative, and polarization retains its sign.

## Full-range comparison of thermodynamic evaluators

**Full-range comparison of thermodynamic evaluators.** Panel A shows
signed Mode A and Mode B hull distances on symmetric log axes, including
negative values. Panels B–D use the same paired comparison, thresholds and
coverage definitions as Figure S5.

## Illustrative cells from the saved generation sets

**Illustrative cells from the saved generation sets.** One compound per cohort is selected if it passes the primary screen, has polarization ≤3 T and a nonnegative signed Mode B estimate, and has no recorded diagnostic physical flag. Selection uses the shortest distance to the middle of the eligible cohort's energy and polarization percentile ranks, with canonical ID as the tie-breaker. Each view shows the saved cell and atomic sites. Cohorts without an eligible compound are marked on the preview. The views illustrate the benchmark population.

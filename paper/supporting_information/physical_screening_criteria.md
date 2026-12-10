# Physical screening criteria

Both criteria apply to QC-retained candidates with `complete_mode_b = True`, which requires a successful calculation and complete CHGNet reference coverage. The energy is the nonnegative Mode B energy above hull (`mode_b_screening_hull_distance_eV_per_atom`). The magnetic quantity is signed predicted polarization J (`predicted_magnetic_polarization_T`).

| Category | Descriptor / property | Definition | Unit / range |
| --- | --- | --- | --- |
| Evaluation and diagnostic flags | Standard screening (`primary_qualified`) | A candidate qualifies when energy above hull is ≤100 meV/atom and predicted magnetic polarization is ≥0.5 T. Both boundaries are inclusive. Figure 5 and the generator-level benchmark use this screen. Confirmed qualifiers: 1,223. | E_screen ≤100 meV/atom (≤0.100 eV/atom) and J ≥0.5 T |
| Evaluation and diagnostic flags | High-magnetization screening (`strict_qualified`) | A candidate qualifies when energy above hull is ≤25 meV/atom and predicted magnetic polarization is >1.5 T. The energy boundary is inclusive and the polarization boundary is strict. Figure S7 and the two strict-screening companions use this screen. Confirmed qualifiers: 87. | E_screen ≤25 meV/atom (≤0.025 eV/atom) and J >1.5 T |

Confirmed screening uses the 11,210 complete estimates from 12,280 QC structures. The benchmark reports yield as qualified candidates divided by 2,000 generated structures per cohort. Its upper yield bounds may include unresolved candidates and are reported separately from the confirmed counts. The main rules retain candidates with negative signed hull distances when they meet the polarization condition, because their screening energy is zero. The J ≤3 T limit and the exclusion of negative signed distances are separate benchmark sensitivity checks.

[Qualification implementation](../../scripts/analysis/build_candidate_publication.py) · [Benchmark implementation](../../scripts/analysis/build_generator_physical_benchmark.py) · [Candidate master](../../reproduced/physical_evaluation/publication_release/candidate_characterization/physical_candidate_master.csv) · [Publication captions](../figures/figure_captions.md)

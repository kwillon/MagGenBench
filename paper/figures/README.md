# Publication figures

This index covers the selected main-text and supplementary PDFs. The
[captions](figure_captions.md) use the local publication numbers. The
manuscript is maintained separately.

| Figure | Selected PDF | Frozen numerical inputs and provenance |
|---|---|---|
| 1 | [Pipeline](fig01_pipeline.pdf) | Author-supplied artwork |
| 2 | [Structural QC](fig02_structural_overview.pdf) | [Historical harmonized QC](../../docs/figures/figure2_reproduction.md) |
| 3 | [Magnetic domain](fig03_magnetic_domain.pdf) | Corrected release `source_tables/figure3_release_plot_inputs.csv` and `figure3_release_availability.csv` |
| 4 | [Reference screening and DFT](fig04_magnetic_reference_dft.pdf) | Unified release `figure4_unified_archive/figure4_unified_statistics.csv` and [frozen DFT summary](../../tables/figure_sources/figure4/Figure4D_summary.csv). [Reconciliation](../../docs/figures/figure4_release_reconciliation.md) |
| 5 | [Energy above hull and polarization](fig05_energy_magnetism.pdf) | Release `source_tables/figure5_plot_points.csv` and `figure5_display_counts.csv`. Complete Mode B, ≤100 meV/atom and ≥0.5 T |
| 6 | [Composition and diversity](fig06_diversity_adaptation.pdf) | Release `source_tables/fig06_compound_classes.csv` and `fig06_diversity_summary.csv` |
| 7 | [Multiobjective trade-offs](fig07_multiobjective.pdf) | Release `source_tables/figure08_scenario_{metrics,rankings,pareto}_v2.csv`. Panel D shows S1 Top-5 frequency |
| Main text, number pending | [Generator-level physical benchmark](../supporting_information/generator_physical_benchmark.pdf) | Release `generator_benchmark/` cohort summaries, quadrants, threshold grid and rankings |

The proposed main-text pair is the four-quadrant physical landscape (Figure 5)
and the generator-level physical benchmark.

## Supplementary figures

The selected supplementary PDFs are stored in `paper/supporting_information/`.

The full-range signed landscape (S5) and standalone polarization (S10) are
proposed for Supplementary Information. S11 was the benchmark's previous
supplementary slot. All other slots retain their labels pending first-citation
order. These figures use numbering separate from the historical Supporting
Information tables. Those tables and their citation order are available in
commit `cc20a46f` at `paper/supporting_information/`.

| Figure | Selected PDF | Frozen numerical inputs and provenance |
|---|---|---|
| S1 | [Ten-set descriptor space](../supporting_information/supp01_descriptor_space_ten_sets.pdf) | Release `supplementary_1_preview/{composition,magnetic_geometry}_scores.csv` and saved composition centroids |
| S2 | [Eight-set descriptor space](../supporting_information/supp02_descriptor_space.pdf) | Historical [descriptor-space artwork](legacy/descriptor_space_pca.pdf). The original scores and plotting script were unavailable, so the historical PDF is retained |
| S3 | [Reference-space validation](../supporting_information/supp03_reference_space_validation.pdf) | [Four-class counts](../../tables/figure_sources/figure4/reference_confusion_counts.csv), 8,000 references |
| S4 | [Magnetic-branch agreement](../supporting_information/supp04_magnetic_branch_agreement.pdf) | [Three-branch counts](../../tables/figure_sources/figure4/branch_confusion_counts.csv), 6,000 magnetic references |
| S5 | [Signed hull, full range](../supporting_information/supp_figure5_full_range.pdf) | Release Figure 5 plot points, signed hull distance |
| S6 | [Strict screening, near hull](../supporting_information/supp_strict_screening_zoom.pdf) | Release Figure 5 plot points and `candidate_characterization/strict_zoom_window_counts.csv` |
| S7 | [Strict screening, full range](../supporting_information/supp_strict_screening.pdf) | Release Figure 5 plot points and `candidate_characterization/strict_qualified_candidates.csv` |
| S8 | [Evaluator comparison, near hull](../supporting_information/supp_evaluator_near_hull.pdf) | Release `source_tables/evaluator_*.csv`. Primary supplementary evaluator comparison |
| S9 | [Evaluator comparison, full range](../supporting_information/supp_evaluator_full_range.pdf) | Same evaluated pairs and denominators as S8 |
| S10 | [Predicted magnetic polarization](../supporting_information/supp_magnetic_polarization.pdf) | Release `magnetization_supplement/magnetization_cohort_summary.csv`, all 12,280 QC structures |
| S12 | [Illustrative cohort structures](../supporting_information/supp_generator_structure_preview.pdf) | Release `generator_benchmark/source_structure_preview.csv` |

Release-relative paths above start at
`reproduced/physical_evaluation/publication_release/`. See the
[reproduction instructions](../../docs/figures/README.md) for plotting entry
points. The approved layout and its visual checks are in
`generator_benchmark/layout_final/` under that release directory.

## Checksums and historical recovery

[Promotion history](promotion_history.csv) records the source preview,
pre-promotion and selected SHA-256, and the Git commit and path holding each replaced PDF.
For example, to recover the prior Figure 4 into a separate file using Git Bash:

```bash
git show fe8ad55e3f772f5c8b1ea400f0dfc00c6afb4ecd:paper/figures/fig04_magnetic_reference_dft.pdf > historical_figure4.pdf
git show 96457a21:paper/figures/supp_generator_physical_benchmark.pdf > historical_benchmark.pdf
git show 96457a21:paper/figures/supp_magnetization.pdf > historical_magnetization_decomposition.pdf
```

The three-panel magnetization diagnostic is also available in the release at
`magnetization_supplement/magnetization_supplement.pdf`.

Earlier historical artwork remains in `legacy/`. The
[checksum manifest](SHA256SUMS.txt) covers selected and archived PDFs.
Figure 1 retains its previous expected checksum pending the final author PDF.

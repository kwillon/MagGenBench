# Publication reproduction map

The [canonical figure index](../paper/figures/README.md) names the selected
files and [promotion_history.csv](../paper/figures/promotion_history.csv)
records their approved source and SHA-256. Here, `release/` denotes
`reproduced/physical_evaluation/publication_release/`.

| Canonical result | Frozen input | Plotting entry point |
|---|---|---|
| Figure 1 | Supplied Illustrator export | Author-owned PDF |
| Figure 2 | Historical harmonized QC and features | `scripts/illustrations/plot_manuscript_figure2_v2.py`, see [Figure 2 reproduction](figures/figure2_reproduction.md) |
| Figure 3 | `release/source_tables/figure3_release_{plot_inputs,availability}.csv` | `save_manuscript_figure3` in `src/mvpipeline/analysis/manuscript_figure3_v2.py` |
| Figure 4 | `release/figure4_unified_archive/figure4_unified_statistics.csv` and `tables/figure_sources/figure4/Figure4D_summary.csv` | `combined_figure` in `scripts/analysis/plot_figure4_publication.py`, see [archive protocol](figures/figure4_release_reconciliation.md) |
| Figure 5 and S5–S7 | `release/source_tables/figure5_plot_points.csv`, display counts and `release/candidate_characterization/` screening tables | `figure5` in `scripts/analysis/plot_final_figure5_polish.py` |
| Figure 6 | `release/source_tables/fig06_{compound_classes,diversity_summary}.csv` | Native A/B heatmaps in `scripts/illustrations/plot_fig06_diversity_adaptation_palette_preview.py` and C/D in `src/mvpipeline/analysis/figure6_layout.py` |
| Figure 7 | `release/source_tables/figure08_scenario_{metrics,rankings,pareto}_v2.csv` | `scripts/analysis/build_paper_multiobjective_figure.py` |
| S1 | `release/supplementary_1_preview/` saved scores, centroids and PCA audit | `scripts/illustrations/plot_paper_pca.py --frozen-preview` |
| S2 | `paper/figures/legacy/descriptor_space_pca.pdf` | Retained eight-cohort artwork. The historical rendering inputs are unavailable |
| S3–S4 | `tables/figure_sources/figure4/{reference,branch}_confusion_counts.csv` and prior typography artwork | `scripts/analysis/build_figure4_supp_publication.py` for historical exports. The final package carries the approved S3–S4 PDFs from the typography pass |
| S8–S9 | `release/source_tables/evaluator_*.csv` | `evaluator` in `scripts/analysis/plot_final_figure5_polish.py` |
| S10 | `release/magnetization_supplement/magnetization_cohort_summary.csv` | `plot_summary` in `scripts/analysis/build_release_magnetization.py` |
| S11 | `release/generator_benchmark/` cohort summary, quadrants, threshold grid and rankings | `plot` in `scripts/analysis/build_generator_physical_benchmark.py` |
| S12 | `release/generator_benchmark/source_structure_preview.csv` and the selected CIFs | `scripts/analysis/build_generator_structure_preview.py`. The final package carries its approved typography PDF |

Run from the checkout root with the installed project and Ebrima Regular. The
final layout builder uses saved values and existing approved supplements.
Its output path is separate from the canonical publication directory.

```powershell
.venv/Scripts/python.exe scripts/analysis/verify_publication_promotion.py
.venv/Scripts/python.exe scripts/analysis/build_final_figure_layout.py --output reproduced/publication_layout_recheck
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests
```

The approved package under `release/generator_benchmark/layout_final/`
contains the exact promoted bytes. Use its SHA-256 manifest for byte-level
verification. Older previews and rendering variants have provenance value
as comparison material. The [repository map](compact_repository_tree.md)
shows which directories supply the active or historical results.

The original archived Figure 4 and its comparison rely on the saved MP-only
scores and the SMACT 4.0.2 environment. Keep the environment and local
reference data until offline restoration has been verified.

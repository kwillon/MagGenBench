# Publication reproduction map

The [canonical figure index](../paper/figures/README.md) names the selected
files and [promotion_history.csv](../paper/figures/promotion_history.csv)
records their approved source and SHA-256. Here, `release/` denotes
`reproduced/physical_evaluation/publication_release/`.

| Canonical result | Frozen input | Current plotting command or retained artwork |
|---|---|---|
| Figure 1 | Supplied Illustrator export | Author-owned PDF |
| Figure 2 | Historical harmonized QC and features | `scripts/illustrations/plot_manuscript_figure2_v2.py`, see [Figure 2 reproduction](figures/figure2_reproduction.md) |
| Figure 3 | `release/source_tables/figure3_release_{plot_inputs,availability}.csv` | Publication renderer with `--figures figure3` |
| Figure 4 | `release/figure4_unified_archive/figure4_unified_statistics.csv` and `tables/figure_sources/figure4/Figure4D_summary.csv` | Publication renderer with `--figures figure4`. See the [archive protocol](figures/figure4_release_reconciliation.md) |
| Figure 5 and unnumbered hull and strict-screening companions | `release/source_tables/figure5_plot_points.csv`, display counts and `release/candidate_characterization/` screening tables | Publication renderer with `--figures figure5 supp_figure5_full_range supp_strict_screening_zoom supp_strict_screening` |
| Figure 6 | `release/source_tables/fig06_{compound_classes,diversity_summary}.csv` | Publication renderer with `--figures figure6` |
| Figure 7 | `release/source_tables/figure08_scenario_{metrics,rankings}_v2.csv` and `tables/figure_sources/figure8/figure08_scenario_pareto_v2.csv` | Publication renderer with `--figures figure7` |
| S1 | `release/supplementary_1_preview/` saved scores, centroids and PCA audit | Publication renderer with `--figures supp01` |
| S2 | `paper/figures/legacy/descriptor_space_pca.pdf` | Retained eight-cohort artwork. The historical rendering inputs are unavailable |
| S3–S4 | `tables/figure_sources/figure4/{reference,branch}_confusion_counts.csv` and prior typography artwork | `scripts/analysis/build_figure4_supp_publication.py` for historical exports. The final package carries the approved S3–S4 PDFs from the typography pass |
| [S5, near-hull evaluator comparison](../paper/supporting_information/supp05_evaluator_near_hull.pdf) and [full-range companion](../paper/supporting_information/supp_evaluator_full_range.pdf) | `release/source_tables/evaluator_*.csv` | Publication renderer with `--figures supp_evaluator_near_hull supp_evaluator_full_range` |
| [S6, predicted magnetic polarization distributions](../paper/supporting_information/supp06_magnetic_polarization.pdf) | `release/magnetization_supplement/magnetization_cohort_summary.csv` | Supervisor revision renderer with `--figure polarization` |
| [S7, generator-level physical screening and ranking sensitivity](../paper/supporting_information/supp07_generator_physical_benchmark.pdf) | `release/generator_benchmark/` cohort summary, quadrants, threshold grid and rankings | Supervisor revision renderer with `--figure benchmark` |
| [Illustrative cohort structures](../paper/supporting_information/supp_generator_structure_preview.pdf) | `release/generator_benchmark/source_structure_preview.csv` and the selected CIFs | `scripts/analysis/build_generator_structure_preview.py`. The final package carries its approved typography PDF |

Run from the checkout root with the installed project and Ebrima Regular. The
final layout builder uses saved values and existing approved supplements.
Its output path is separate from the canonical publication directory.

```powershell
.venv/Scripts/python.exe scripts/validation/verify_publication.py
.venv/Scripts/python.exe scripts/publication/render_figures.py --output reproduced/validation/publication_layout_recheck
.venv/Scripts/python.exe scripts/publication/render_figures.py --output reproduced/validation/figure4_recheck --figures figure4
.venv/Scripts/python.exe scripts/publication/render_supervisor_revision.py --output reproduced/validation/supervisor_recheck
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests
```

The approved package under `release/generator_benchmark/layout_final/`
retains its checksum manifest, PNGs, print proofs and historical promotion
paths. The verifier resolves selected PDFs to `paper/figures/` and
`paper/supporting_information/` and
checks superseded layout PDFs against the Git paths in the promotion
history. The saved three-panel magnetic diagnostic is under
`release/magnetization_supplement/`.
New renders record their effective PDF in `render_checks.csv`. This points
to the canonical PDF when the rendered bytes match and to the fresh output
for a distinct candidate preview. The [repository architecture](../ARCHITECTURE.md#artifact-and-provenance-boundaries)
shows which directories supply the active or historical results.

## Supporting Information tables

The [paper artifact index](../paper/README.md) links the standalone Markdown
and CSV files. Table S8 uses the full set of 11,210 complete Mode B estimates
from Figure 5, including points outside the plotted window. The
[source registry](../tables/figure_sources/README.md) records the current
and historical OVL/SWD₁ inputs. The Sections 3.6–3.7 audit uses the saved
Figure 6–7 data and exports Tables S9 and S10 alongside its numerical checks.
Run both scripts into review directories to compare with the saved tables.

[Table S11](../paper/supporting_information/figure5_quadrant_distribution.md)
uses the benchmark's `source_quadrants.csv` and `generator_physical_summary.csv`,
the generation budget and all 11,210 Figure 5 plot points. The publication
verifier checks the counts, percentages and denominators in the
[Table S11 CSV](../paper/supporting_information/figure5_quadrant_distribution.csv).

```powershell
.venv/Scripts/python.exe scripts/analysis/analyze_figure5_overlap_mode_b.py --output-dir reproduced/validation/figure5_mode_b_recheck
.venv/Scripts/python.exe scripts/analysis/audit_sections_36_37.py --output-dir reproduced/validation/sections_36_37_recheck
```

The original archived Figure 4 and its comparison rely on the saved MP-only
scores and the SMACT 4.0.2 environment. Keep the environment and local
reference data until offline restoration has been verified.

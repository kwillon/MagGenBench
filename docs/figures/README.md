# Figure reproduction

Run from the repository root with the project installed, or set `PYTHONPATH=src`.
No model training or new structure generation is needed for publication plots.

- Figure 1 uses the author-supplied Illustrator export. The [canonical figure index](../../paper/figures/README.md) records its checksum status.
- [Figure 2](figure2_reproduction.md) documents the full harmonized QC populations.
- [Figure 3](figure3_reproduction.md): ten-set descriptors and frozen inputs.
- [Figure 4](figure4_release_reconciliation.md): unified MP-only archive, historical Q75/Q95 discrepancy and frozen DFT summary.
- [Historical Figure 4 and S1–S4 provenance](figure4_supp_provenance.md).
- [Historical Figure 4](figure4_reproduction.md): previous statistical vectors and recalculation limitations.
- Figure 5 uses complete Mode B and the 100 meV/atom and 0.5 T limits.
- Figure 6 uses the frozen compound-class and diversity tables via the publication renderer.
- PCA: `python scripts/illustrations/plot_paper_pca.py` exports ten-set alternatives;
  the selected S2 is restored from the eight-set artwork (see current provenance).

The [canonical figure map](../../paper/figures/README.md) identifies selected
PDFs and frozen inputs. See the [reproduction map](../publication_reproduction_map.md)
for the exact commands and input tables. To rebuild the current layout into a
separate review folder:

```powershell
.venv/Scripts/python.exe scripts/publication/render_figures.py --output reproduced/validation/publication_layout_recheck
```

## Figure 7

Frozen inputs retain their historical `figure8` identifiers. The publication
renderer delegates to `scripts/analysis/build_paper_multiobjective_figure.py`
with the corrected release tables. It reuses the saved 20,000-weight S1
distributions (seed 1984). Panel D sums the first five ranks in C.
`scripts/analysis/build_paper_figure08.py` runs the historical analysis.

## Historical design records

The original landscape Figure 3 and the historical energy/moment scatter
for Figure 5 have a separate protocol, with the original scientific and
layout checks. Recover it and the retired Figure 8 wrapper from the milestone:

```text
git show milestone/physical-publication-095f6289:docs/figures/figures_3_5_polish.md
git show milestone/physical-publication-095f6289:scripts/analysis/build_paper_figure08_hybrid.py
```

## Supporting analyses

Frozen OVL/SWD results, projection directions, sample identities and bootstrap
arrays are tracked at `tables/figure_sources/figure5_overlap/`. Validate into a
new directory without replacing selected SI:

```powershell
.venv/Scripts/python.exe scripts/analysis/prepare_figure5_overlap_si.py --output-dir reproduced/supplementary/figure5_overlap/recheck/publication --audit-dir reproduced/supplementary/figure5_overlap/recheck/audit
.venv/Scripts/python.exe scripts/analysis/audit_figure8_sensitivity.py --output-dir reproduced/multiobjective/figure8/sensitivity_recheck --publication-dir reproduced/multiobjective/figure8/sensitivity_recheck/publication
```

Historical audit JSONs retain original paths/hashes. Resolve moved inputs through
`tables/figure_sources/path_relocations.json`; original document hashes can be
checked in checkpoint `0f76fdb4`. Frozen CSV/NPZ values and selected multiobjective PDF bytes (now Figure 7)
are unchanged by reorganization.

## Publication typography

Canonical Figures 2–7 and supplementary PCA now use Ebrima Regular, matching
the read-only Figure 1 reference. Windows builds resolve `C:/Windows/Fonts/ebrima.ttf`;
other environments must provide a locally installed Ebrima Regular via
`MAGGENBENCH_EBRIMA_FONT`. A missing face is an error, never a silent fallback.
Do not copy system fonts into the repository.

The shared implementation is `src/mvpipeline/analysis/typography.py`. Native
plot exporters use its Matplotlib font registration and text-artist settings.
The typography rebuild preserves scientific vector/image layers from the
audited canonical revision, including Figure 4 statistics and the composed
Figure 6 A/B panels; it does not refit PCA or rerun predictions. Figure 6 C/D
are rebuilt from the frozen ten-set diversity table with their original colors,
a 4 pt label offset and a measured right-frame gutter (display limits 0–124).
The shared font hierarchy includes a modest 0.5 pt increase over the initial
Ebrima revision:

```powershell
.venv/Scripts/python.exe scripts/illustrations/restyle_publication_typography.py --source-from-git --output-dir reproduced/validation/figure_typography/recheck
```

Figure 1 is excluded by explicit guards. The old/new text table, embedded-font
checks and numerical-preservation proof are available through
`git show milestone/physical-publication-095f6289:reproduced/figure_typography_audit.md`.
The subsequent font-size and Figure 6 spacing pass is documented in the
[layout audit](../../reproduced/figure_layout_polish_audit.md).

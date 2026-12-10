# MagGenBench Architecture

MagGenBench is organized as a reproducible scientific repository with a small public command surface, reusable package code under `src/mvpipeline`, and explicit separation between current code, generated artifacts, run recipes, and archived provenance.

## Design Goals

- A new contributor should understand the repository structure from `README.md`.
- Current reusable code lives under `src/mvpipeline`.
- Scripts and run recipes are thin orchestration layers.
- Generated tables, figures, run artifacts, scientific data, provenance, current scripts, and legacy scripts have separate roles.
- Current-code areas should not contain unexplained backup, copy, temporary, obsolete, or zero-purpose files.
- Machine-specific absolute paths should not exist in reusable package code.
- The public execution surface should remain small and consistent.

## Active benchmark data flow

The release starts from 20,000 generated candidates across ten Base,
FT or Refined cohorts for MatterGen, Con-CDVAE, CrystalFormer, CrystaLLM and
Crys-JEPA. The original source CIFs live in `samples/`. Cohort manifests
preserve candidate IDs, relative paths and SHA-256.

```text
20,000 generated CIFs and generation manifests
  -> corrected periodic QC, 12,280 retained structures
  -> saved magnetic descriptors and CHGNet/DXMag results
  -> frozen physical evaluation, 11,210 complete Mode B estimates
  -> complete-reference screening and generator-level benchmarking
  -> canonical publication figures and supplementary outputs
```

Complete-reference Mode B uses a consistent CHGNet energy evaluator for
candidate and reference phases. Mode A remains a supplementary comparison.
See the [physical evaluation protocol](docs/physical_evaluation.md),
[release decisions](docs/publication_release_readiness.md),
[generator benchmark](docs/generator_physical_benchmark.md) and
[publication reproduction map](docs/publication_reproduction_map.md).

## Package Responsibilities

`src/mvpipeline` is the current reusable package root.

| Package | Responsibility |
| --- | --- |
| `analysis` | Analysis integration, grouping metadata, frozen Analysis v1 support, Analysis v2 magnetic analysis, PCA, and publication-figure conventions. |
| `annotations` | Annotation preparation and production-manifest helpers for active workflows. |
| `descriptors` | Frozen Descriptor v1 support and Magnetically informed Descriptor v2 calculation and table handling. |
| `enrichment` | Standardized post-v1 enrichment registry, manifest preparation, master-table construction, and invariant checks. |
| `energy` | CHGNet backend adapters and energy-stage result handling. |
| `magnetism` | DXMag backend adapters and magnetism-stage result handling. |
| `io` | Lightweight manifest, CIF, CSV, and table IO helpers. |
| `pipeline` | Shared orchestration primitives for checkpointed batch stages and enrichment run checks. |
| `reproduction` | One-command Analysis v1 reproduction from frozen inputs. |
| `validation` | CIF validation and validation report logic. |
| `dedup`, `novelty`, `report`, `utils` | Supporting duplicate detection, novelty checks, report generation, and shared utilities. |

Generic machinery and production registry data are separated. For example, reusable unified-analysis execution remains distinct from the canonical production cohort registry, and plotting code consumes canonical cohort/group metadata rather than defining scientific cohort identities independently.

## Orchestration Layers

MagGenBench has four orchestration layers:

| Layer | Role |
| --- | --- |
| `maggenbench` | CLI for the frozen Analysis v1 reproduction contract. |
| `mvp` | Existing validation CLI retained for compatibility. |
| `scripts/` | Thin semantic wrappers around reusable package code. |
| `runs/` | Documented active run recipes and provenance for production workflows. |

The supported public commands are:

```bash
maggenbench reproduce analysis-v1
maggenbench figures analysis-v1
mvp
```

Legacy phase names and archived scripts are not part of the public execution surface.

| Script directory | Active role |
|---|---|
| `scripts/analysis/` | Scientific analyses, release source table builders and plotting helpers |
| `scripts/publication/` | Publication rendering from frozen tables |
| `scripts/illustrations/` | Individual native plot builders and historical plot recipes |
| `scripts/validation/` | Structural QC and publication verification |
| `scripts/reproduction/` | Frozen Figure 4 reproduction and environment comparison |
| `scripts/maintenance/` | Repository inventories and selective archive restoration |

Test modules are grouped under `tests/unit/`, `tests/integration/`,
`tests/regression/` and `tests/publication/`. Shared repository-backed
fixtures live in `tests/fixtures/`. The whole benchmark suite runs with
`python -m pytest tests`. CIFMagFilter has its own suite in `filter/tests/`.

## Historical reproducibility contracts

The original eight-cohort Analysis v1 follows generation, validation,
Descriptor v1, saved CHGNet and DXMag enrichment, and the frozen unified
table. The standardized master supplies a separate per-structure contract for
Descriptor v2 and the historical integrated magnetic analyses. The Figure 4
and S2 historical protocols also have their own populations and provenance.

`maggenbench reproduce analysis-v1` is the documented one-command paper-reproduction target for Analysis v1. It regenerates analysis tables/statistics/figures from frozen required inputs without rerunning expensive model generation or enrichment.

The reproducer:

1. Resolves required inputs from the repository or an artifact root.
2. Accepts the historical baseline joined table through `--baseline-joined`.
3. Builds `unified_analysis_v1.csv`.
4. Verifies the frozen SHA-256.
5. Generates the 15 Analysis v1 figure/statistics outputs.

Frozen invariants:

- `10684` production rows.
- `124` columns.
- Unique `sample_uid`.
- `sample_uid == structure_id`.
- Canonical cohort identities, order, and counts: `baseline_master = 4702`, `mattergen_finetuned = 1376`, `concdvae_finetuned = 1299`, `crysjepa_base = 1764`, `crysjepa_refined = 1543`.
- Descriptor v1 status counts: `ok = 10681`, `partial = 3`.
- Energy status counts: `ok = 10680`, `error = 4`.
- Magnetism status counts: `ok = 10684`.
- Descriptor v1 schema and semantics.
- CHGNet and DXMag semantics.
- SHA-256: `a559a092755a91ea2c9035a08a61a41b8279a81b8dbe2ba52cb888cb17b4cb6c`.

## Figure Generation

`maggenbench figures analysis-v1` regenerates the current Analysis v1 visual/statistical outputs from an existing unified CSV. Figure behavior is centralized in `mvpipeline.analysis.figures_v1`; cohort grouping and validation are shared with the canonical analysis metadata.

The figure output contract is the 15-file set documented in `README.md`. Existing visual choices, filenames, cohort order, labels, and calculations are treated as regression-sensitive for Analysis v1.

The [publication reproduction map](docs/publication_reproduction_map.md)
connects each selected PDF to its frozen inputs and current rendering command.

## Current Analysis V2 Magnetic

Current publication analysis consumes `tables/10_analysis_v2_magnetic/analysis_v2_magnetic.csv`, built deterministically from `tables/08_standardized_enrichment/` and `tables/09_descriptor_v2_magnetic/`. It supports structural, magnetic-domain, PCA, energy-magnetism, and diversity analyses. Generated audits, projections, and previews belong under `reproduced/`; manuscript-selected artifacts belong under `paper/`.

PCA centroid shifts are descriptive set-level summaries, not paired structure trajectories or causal effects. Crys-JEPA Refined is a generatively refined comparator set, not a geometry relaxation of individual Base structures.

## Artifact And Provenance Boundaries

Current-code areas:

- `src/mvpipeline`
- active semantic wrappers under `scripts/`
- active run recipes under `runs/`
- tests under `tests/`

Generated or externally supplied areas:

- `tables/`
- `reports/`
- `outputs/`
- `reproduced/`
- full production CIF collections
- large model/checkpoint artifacts
- local logs and caches

Provenance-only areas:

- `archive/`
- run-specific manifests, checksums, and README files

Selected main-text PDFs and captions are indexed in [paper/figures](paper/figures/README.md).
Selected supplementary PDFs and tables are in [paper/supporting_information](paper/README.md#supporting-information-files).
Historical Supporting Information tables and methods are available at Git
commit `cc20a46f` in `paper/supporting_information/`. Tracked frozen
inputs are in `tables/figure_sources/`, alongside the numbered table stages.
The [figure protocols](docs/figures/README.md) identify release inputs and
plotting commands.

| Output under `reproduced/` | Contents |
|---|---|
| `structural_qc/` | Structural retention, rejection diagnostics and workflow outputs |
| `magnetic_descriptors/` | Descriptor releases, FT descriptors and magnetic-domain analyses |
| `reference_evaluation/` | Reference scores, screening statistics and Figure 4 audits |
| `physical_evaluation/` | Physical evaluation stages, cached inputs, checkpoints and the corrected release |
| `diversity/` | Adaptation diversity and Figure 6 checks |
| `multiobjective/` | Frozen scenarios, rankings, Figure 7 and its predecessor |
| `supplementary/` | Supplementary diagnostics, including overlap and PCA |
| `validation/` | Verification logs, publication layout reviews and migration evidence |
| `fig04_mp_only/` and `fig04_mp_only_smact402/` | Two Figure 4 workspaces whose virtual environments depend on their installed paths |

The corrected release lives in `physical_evaluation/publication_release/`.
Its `generator_benchmark/layout_final/` contains the promotion audit,
450 dpi PNGs and 178 mm proofs. Promoted PDF paths resolve to
`paper/figures/` or `paper/supporting_information/`. Local caches and run outputs
include ignored artifacts. `config/reproduced_locations.json` maps old
directory names so frozen source inventories can retain their recorded paths.
`config/artifact_authorities.json` resolves reviewed historical table and
figure paths to their authoritative files. Release-specific tables retain
their population and coverage definitions.

The `MagGenBench-inactive-previews-095f6289.zip` archive is stored alongside
the original checkout. Its nine PNGs were restored to a temporary directory
and verified against the [per-file manifest](reproduced/validation/active_consolidation/external_preview_archive.csv)
before the originals were retired. Verify a copy of the archive against the
[ZIP digest](reproduced/validation/active_consolidation/external_preview_archive.sha256)
before extracting it to a separate directory.

The one-off pre-SSOT cleanup scripts are recoverable from
`checkpoint/ssot-284875b9` at
`scripts/maintenance/{archive_consolidation_artifacts,reconcile_cleanup_artifacts}.py`.

## Documentation by subject

- [Installation and usage](README.md#installation) and [stage runners](docs/stage_runners.md)
- [Scientific methodology](docs/SCIENTIFIC_CONVENTIONS.md) and [descriptor specification](docs/DESCRIPTOR_SPEC.md)
- [Physical evaluation](docs/physical_evaluation.md), [magnetization](docs/magnetization_release.md), and [generator benchmark](docs/generator_physical_benchmark.md)
- [Reproducibility and supplementary figures](docs/publication_reproduction_map.md) and [figure-specific protocols](docs/figures/README.md)
- [Scientific audits](docs/final_physical_validation.md), [Figure 4 reconciliation](docs/figures/figure4_release_reconciliation.md), and [source provenance](docs/provenance.md)

Current code should not import from `archive/`. Historical files remain only to explain how earlier artifacts were produced.

## Environment Boundaries

The lightweight analysis and documentation environment should be able to install the package, run unit tests, rebuild Analysis v1 from frozen inputs, and regenerate figures.

Heavy model environments should remain separate when dependencies conflict:

- CHGNet energy enrichment can use a backend-specific environment.
- DXMag magnetism enrichment can use a backend-specific environment and externally supplied model artifact.
- MatterGen, Con-CDVAE, CrystalFormer, CrystaLLM, and Crys-JEPA generation or refinement workflows can use their own environments or future backend-specific containers where appropriate.

The current Docker/Compose layer implements only the lightweight Analysis v1 surface. It installs MagGenBench as a normal package, exposes the `maggenbench` and `mvp` console entry points, and uses a headless Matplotlib backend. It does not include CHGNet, DXMag, generative-model runtimes, checkpoints, training environments, or production data.

The Compose mount contract follows the same boundary:

- one lightweight analysis/figure environment;
- `/workspace` for the repository checkout and frozen contract files;
- `/artifacts` for externally supplied frozen artifacts, including the explicit `--baseline-joined` CSV;
- `/output` for host-visible reproduced outputs.

`MAGGENBENCH_ARTIFACT_ROOT` is required for the `/artifacts` mount so Compose fails clearly instead of creating or mounting a placeholder artifact directory. `MAGGENBENCH_OUTPUT_ROOT` may use the safe generated-output default.

## Backward Compatibility

The repository still retains compatibility entry points and historical references where they are useful for provenance. Compatibility code should stay thin and should call reusable package modules. New scientific behavior should not be implemented in legacy scripts.

## Extension Guidance

When adding a model, descriptor, or analysis stage:

1. Decide whether it is part of the current public surface, an active run recipe, or archived provenance.
2. Put reusable logic under `src/mvpipeline`.
3. Keep wrapper scripts thin.
4. Use canonical registries for cohort and plotting metadata.
5. Document required external artifacts and environment constraints.
6. Add dependency-light tests with fixtures or fake backends.
7. Preserve frozen scientific contracts unless introducing an explicitly versioned successor.

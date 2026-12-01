# MagGenBench repository map

| Path | Role |
|---|---|
| `paper/figures/` | Canonical Figure 1–7 and S1–S12 PDFs, captions, checksums and promotion history |
| `paper/figures/legacy/` | Historical publication artwork needed for provenance |
| `paper/supporting_information/` in `cc20a46f` | Historical Supporting Information tables, methods and integration notes |
| `docs/` | Scientific protocols, release decisions and reproduction guides |
| `tables/figure_sources/` | Tracked frozen inputs for historical and canonical figures |
| `tables/`, `datasets/`, `adaptation_data/`, `archive/` and `samples/` | Scientific inputs, frozen intermediates, raw CIFs and retained historical artifacts |
| `src/mvpipeline/`, `scripts/` and `tests/` | Pipeline code, command-line helpers and regression suite |
| `filter/` | Separate CIFMagFilter package with its own references, archived workflows and environments |
| `reproduced/physical_evaluation/stage3/` and `stage4/` | Frozen energy and hull inputs, caches, intermediate checkpoints and audits |
| `reproduced/physical_evaluation/publication_release/` | Corrected release population, figure source tables, candidate enrichment and benchmark results |
| `reproduced/physical_evaluation/publication_release/generator_benchmark/layout_final/` | Approved source for the promoted PDFs, plus 450 dpi PNGs, 178 mm proofs and release audit |
| `reproduced/physical_evaluation/publication_{redesign,polish,integration_review,typography}/` and `generator_benchmark/typography_final/` | Earlier layouts, documented comparison inputs and visual checks |
| `reproduced/validation/publication_promotion/` and `reproduced/validation/repository_cleanup/` | Local audit inventories, test XML and cleanup evidence |

Use the [publication reproduction map](publication_reproduction_map.md) to
trace the current figures. Git captures the code, documentation and promoted
PDFs. The local release and verification evidence also depend on ignored
artifacts under `reproduced/`.

## Documentation by purpose

- [Installation and usage](../README.md) and [repository architecture](../ARCHITECTURE.md).
- [Stage runners](stage_runners.md) and [scientific conventions](SCIENTIFIC_CONVENTIONS.md).
- [Physical evaluation methodology](physical_evaluation.md), [release decisions](publication_release_readiness.md) and [candidate characterization](candidate_characterization.md).
- [Publication reproduction](publication_reproduction_map.md), [figure-specific protocols](figures/README.md) and [canonical captions](../paper/figures/figure_captions.md).
- [Historical Figure 4 reconciliation](figures/figure4_release_reconciliation.md), [magnetization](magnetization_release.md) and [generator benchmark](generator_physical_benchmark.md).

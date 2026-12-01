# MagGenBench repository map

| Path | Role |
|---|---|
| `paper/figures/` | Canonical Figure 1–7 and S1–S12 PDFs, captions, checksums and promotion history |
| `paper/figures/legacy/` | Historical publication artwork needed for provenance |
| `paper/supporting_information/` | Supporting Information tables, methods and integration notes |
| `docs/` | Scientific protocols, release decisions and reproduction guides |
| `tables/figure_sources/` | Tracked frozen inputs for historical and canonical figures |
| `tables/`, `datasets/`, `adaptation_data/`, `archive/` and `samples/` | Scientific inputs, frozen intermediates, raw CIFs and retained historical artifacts |
| `src/mvpipeline/`, `scripts/` and `tests/` | Pipeline code, command-line helpers and regression suite |
| `filter/` | Separate CIFMagFilter package with its own references, archived workflows and environments |
| `reproduced/physical_evaluation/stage3/` and `stage4/` | Frozen energy and hull inputs, caches, intermediate checkpoints and audits |
| `reproduced/physical_evaluation/publication_release/` | Corrected release population, figure source tables, candidate enrichment and benchmark results |
| `reproduced/physical_evaluation/publication_release/generator_benchmark/layout_final/` | Approved source for the promoted PDFs, plus 450 dpi PNGs, 178 mm proofs and release audit |
| `reproduced/physical_evaluation/publication_{redesign,polish,integration_review,typography}/` and `generator_benchmark/typography_final/` | Earlier layouts, documented comparison inputs and visual checks |
| `reproduced/publication_promotion/` and `reproduced/repository_cleanup/` | Local audit inventories, test XML and cleanup evidence |

Use the [publication reproduction map](publication_reproduction_map.md) to
trace the current figures. Git captures the code, documentation and promoted
PDFs. The local release and verification evidence also depend on ignored
artifacts under `reproduced/`.

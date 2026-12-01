# MagGenBench active repository consolidation

The consolidation branch is `codex/repository-consolidation`. Its base is
`milestone/physical-publication-095f6289`, which preserves the scientific
release at `095f6289`. Local `main` was advanced to that milestone before
the new branch was created.

| Inventory | Milestone | Consolidation |
|---|---:|---:|
| Top-level directories in the local `reproduced/` tree | 56 | 10 |
| Tracked Python files under `scripts/` | 114 | 113 |
| Tracked documents under `docs/` | 37 | 35 |
| MagGenBench test modules | 73 | 73 |
| Regression scenarios | 488 | 488 |

Fifty directories moved into scientific groups. The [repository architecture](../../../ARCHITECTURE.md)
shows the new tree and its responsibilities. The two Figure 4 standalone
workspaces retain their original paths because their installed virtual
environments depend on those locations. The retired Figure 8 wrapper and the
historical Figure 3/5 styling protocol remain recoverable from the milestone.

Nine outdated PNGs were moved to `MagGenBench-inactive-previews-095f6289.zip`,
alongside the original checkout. All nine were extracted and validated
independently before their original paths were retired. See the [file hash
manifest](external_preview_archive.csv) and [ZIP hash](external_preview_archive.sha256).
The ZIP is 4,135,911 bytes.

## Reproducibility

The [publication map](../../../docs/publication_reproduction_map.md) links the
selected PDFs to their frozen tables and commands. The native Figure 2 command
reproduced all ten historical QC denominators and 12,281 retained structures
into an independent output directory. The current Figure 3–7 commands rendered
from the corrected release. Figure 4 uses the unified MP-only archive and frozen
DFT summary. The earlier CrystalFormer FT Q75/Q95 discrepancy remains documented
in the [reconciliation](../../../docs/figures/figure4_release_reconciliation.md).
Figure 1 is author-supplied. S2 retains its historical artwork because its
original plotting inputs are unavailable.

The full publication preview command verified 17 outputs and 184 protected
inputs. The publication verifier checked 25 PDF manifest entries, 168 inputs,
cohort counts and screening thresholds. The final file sweep matched SHA-256
for all 60,991 protected files, including six relocated files in that inventory.
The byte checks cover the present Figure 1 PDF. Its expected manifest checksum
remains the pending author exception.

## Tests

| Check | Passed | Failed |
|---|---:|---:|
| Targeted after `reproduced/` consolidation | 25 | 1 |
| Targeted after script reorganization | 15 | 0 |
| Targeted after test reorganization | 37 | 1 |
| Full MagGenBench regression | 487 | 1 |

All 488 full-suite case identities and outcomes match the baseline after removing
the new directory prefixes from their test module paths. Parameterized IDs and
class names were included in the comparison. The only failure is the existing
Figure 1 checksum mismatch in `test_all_publication_pdf_checksums`.
The local per-scenario comparison, JUnit XML and full checksum inventory are
available beside this report.

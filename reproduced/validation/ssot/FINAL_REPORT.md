# MagGenBench single source of truth

The checkpoint is `checkpoint/ssot-284875b9` on
`codex/repository-consolidation`. Before interruption, the inventories and
CIF restore archive were prepared, the two copied CIF collections were retired and the
first manifest tests passed. After resumption, the 20,000 historical IDs and
hashes were checked, the restoration command was tested and the CIF, table,
publication, Python, test and documentation stages were completed.

| Inventory | Before | After | Extra byte copies before → after |
|---|---:|---:|---:|
| CIF | 60,035 | 20,035 | 40,013 → 13 |
| CSV | 1,511 | 1,495 | 800 → 785 |
| PDF | 323 | 288 | 77 → 42 |
| PNG | 549 | 501 | 188 → 140 |
| Active Python scripts | 113 | 112 | — |
| Active Markdown under `docs/` | 35 | 32 | — |
| Benchmark test modules | 73 | 73 | — |

The audited data and output roots contain 89,937 → 49,840 files outside the
SSOT verification directory and installed environments. Logical size fell from
3,212,087,151 to 3,075,767,970 bytes. The 40,099 retired paths held 136,325,302
bytes. Three external ZIPs total 53,469,413 bytes. Actual filesystem allocation
and net free-space change were not measured before the run.

The unique CIF SHA-256 count remains 20,022, including 20,000 original
generator CIFs. The unique PDF and PNG hash counts remain 246 and 361.
CSV byte hashes decrease from 711 to 710 because an archived copy of the
historical generation budget uses different line endings. Its cells, columns,
row order, IDs, units and population match the authoritative source. Ten other
table groups were consolidated by exact file bytes.

## Figure 4 input pairs

| Pair | Matched dataset and structure IDs | Exact SHA-256 matches | Extra copies after |
|---|---:|---:|---:|
| `samples/` and `fig04_mp_only/` | 20,000 | 20,000 | 0 |
| `samples/` and `fig04_mp_only_smact402/` | 20,000 | 20,000 | 0 |
| `fig04_mp_only/` and `fig04_mp_only_smact402/` | 20,000 | 20,000 | 0 |

Each of the ten source cohorts has 2,000 original CIFs. New preparation
reuses the IDs and SHA-256 hashes without materializing another CIF collection.
All archived payloads were verified and the documented restore command
restored and checked 2,000 Crys-JEPA Base inputs. Current Figure 4 rendered
from cached data. The SMACT 4.0.2 installation remains in place.

## Verification

The protected baseline covered 60,991 rows. The audit redirected 40,005
of those historical paths and verified 21,023 unique authoritative paths,
including the additional authorities in the deduplication actions. The
publication verifier checked 25 PDF manifest entries, 168 inputs, cohort
counts and thresholds. The full review rendered or resolved 17 PDFs. The new
renderer reused the published PDF for ten byte-identical outputs.

Eleven duplicate Python helper implementations were replaced with shared
functions. The generator benchmark and publication checks share release
thresholds and palette values. Six test-local helpers now use two shared
fixtures. Targeted results were 6 for CIF and filter guards, 11 for tables,
45 for Python and screening, and 36 for shared fixtures. The full
MagGenBench suite returned 487 passes and the known Figure 1 checksum failure.
All 488 scenario IDs and outcomes match the baseline.

## Recovery and provenance

- [Canonical source registry](canonical_source_registry.csv)
- [Deduplication actions and per-cohort counts](deduplication_actions.csv)
- [Rollback archives, hashes and embedded per-path manifests](rollback_manifest.csv)
- [Remaining blockers](remaining_blockers.md)
- [Reproduction commands](../../../docs/publication_reproduction_map.md)

The ZIPs are located beside the original checkout. Run
`python scripts/maintenance/restore_ssot_archive.py ARCHIVE DESTINATION --sha256 HASH`
with the hash from the rollback manifest. Use `--prefix` to restore one
workspace or cohort into a separate directory. Supporting Information changes,
the working-tree test relocation and untracked archive figures were kept
outside the SSOT commits. No canonical PDF, scientific calculation, source
CIF or manuscript changed.

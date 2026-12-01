# Remaining SSOT boundaries

- **CIFs.** The two active Figure 4 generator input collections now resolve to
  `samples/`. The 35 other inventoried CIFs are test fixtures, copies retained
  in historical pytest evidence, two periodic geometry controls, or bundled
  ASE mineral test data in the frozen CHGNet runtime. The 13 extra byte instances
  occur outside the generator input collections. Preserve the controls and the
  runtime contents with their own provenance.
- **Tables.** Keep historical and corrected QC populations, static Mode A and
  Mode B, matched coverage and strict screening separate. The two
  `evaluator_rank_agreement.csv` editions happen to have identical cells but
  refer to different Stage 4 and corrected-release populations. Keep the two
  Figure 2 rejection exports and original line-ending hashes as part of their
  separate approved provenance. Historical `reproduction_check/` files are
  independent-run evidence consumed by old verification scripts. Of six exact-cell
  groups with different file bytes, the generation budget was consolidated,
  two scientific provenance pairs and three synthetic test groups were retained.
  Fifteen byte groups include empty, ragged, or non-UTF-8 CSVs, so comparison
  used byte hashes for those and left their semantics unchanged.
- **Publication artifacts.** Promoted PDF copies resolve to the checksum-pinned
  PDFs in `paper/figures/`. The remaining repeats include prior validation
  and independently regenerated packages whose dated checksums and scripts
  refer to their local outputs. Preserve author inputs, diagnostic variants
  and the approved 450 dpi PNGs and 178 mm proofs. The original S2 plotting
  inputs are unavailable.
- **Figure 4 environment.** Installed interpreters and package launchers keep
  their original paths. Direct use of frozen configs with flattened filenames
  requires the external CIF ZIP restoration. The current Figure 4 renderer
  uses the archived tables and cached scores. It does not need those copies.
- **Author handoff.** The Figure 1 checksum discrepancy is the existing
  baseline failure. Supporting Information deletions, the working-tree test
  relocation and the untracked archive figures remain outside the SSOT commits.

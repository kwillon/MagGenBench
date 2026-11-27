# Full thermodynamic evaluation

Run from the repository root on the physical evaluation branch. The full run
uses the existing enrichment and magnetization snapshots and preserves the pilot
artifacts. Generated Stage 3 files live under `reproduced/physical_evaluation/stage3/`.

## Phase inventory and reference provenance

The pinned source is the Materials Project thermo Delta table at revision 4,
release `2026.09.28`, partition `GGA_GGA+U`. The concrete object URL, Parquet
SHA-256, Delta log checksums, normalized payload digest and subsystem
statuses are recorded in `full_reference_manifest.json`. Install PyArrow in
the environment used for the unattended snapshot command. The already
prepared Windows checkout has it in the separate `bulk_runtime` directory.
The command reads the existing Parquet and SQLite snapshot on subsequent runs.
[Materials Project AWS Open Data](https://docs.materialsproject.org/downloading-data/aws-opendata)

```powershell
$env:PYTHONPATH = (Resolve-Path reproduced/physical_evaluation/stage3/bulk_runtime).Path
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.full_run snapshot
```

The compatible REST fallback, if a matching release is still served, is the
existing `MPClient` with `MP_API_KEY` in the process environment, exact-system
batches, and a version check around each batch. Use a separate cache for that
source and compare its partition coverage and entry identities before reuse.
The bulk route transfers one 231 MB object and preserves successful zero-row
subsystems after an uninterrupted scan. A single analysis binds its phase pool
to one release and one compatible thermo type.

## Full scoring commands

Run the following after review of the measured workload and approval of the
full reference inference budget. The output commands are independent except
that mode B scoring consumes the CHGNet cache, and `combine` and `validate`
consume both mode tables. The pinned CHGNet CPU environment matches the pilot
checkpoint and replay proof. The prepared checkout has it in the optional
`chgnet_runtime` directory. In another checkout, expose an identically pinned
CHGNet environment before the inference command.

```powershell
# Rebuild or verify the pinned bulk cache with PyArrow available.
$env:PYTHONPATH = (Resolve-Path reproduced/physical_evaluation/stage3/bulk_runtime).Path
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.full_run snapshot

# Mode A uses stored MP2020-compatible corrected total energies.
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.full_run hull-a

# Mode B reference single points. This is the full compute step.
$env:PYTHONPATH = (Resolve-Path reproduced/physical_evaluation/chgnet_runtime).Path
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.full_run infer --scope full --batch-size 128

# Mode B hull, combined physical evaluation, and coverage report.
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.full_run hull-b
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.full_run combine
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.full_run validate
```

Reference inference traverses deterministic batches and checkpoints each
attempt in SQLite. The cache binds the ordered geometry, weights and runtime
protocol. It reuses equivalent exact CHGNet inputs across the REST and
Parquet representations after matching cell, periodicity, ordered fractional
positions, species and occupancies. Previously failed calculations remain
recorded. Re-running the same commands continues at pending structures or
candidate IDs. Changed energy coverage invalidates the affected run
signature. The mode tables retain all QC candidates, including missing
energies, unsupported compositions, absent unary references, and incomplete
subsystem or inference coverage.

## Solver and reporting

The linear program minimizes energy per atom over all accessible competing
reference phases, constrained by elemental atomic fractions and unit sum.
The default full-run solver uses the HiGHS method in SciPy. A decomposition
coefficient is the fraction of all atoms assigned to the corresponding phase.
To convert these coefficients to relative molar formula-unit coefficients,
divide each coefficient by the number of atoms in its chosen reference
formula unit and renormalize. For an exact composition with a degenerate
optimum, any optimum matching the energy and composition is valid.

The full pipeline writes `full_hull_mode_a.csv`, `full_hull_mode_b.csv`,
`full_physical_evaluation.csv`, and `full_coverage_validation.csv`.
Both modes preserve signed distances and a separate nonnegative screening
distance. An incomplete reference pool or absent elemental reference has an
explicit status. Coverage quantifies the available compatible phase inventory
of this MP release. The pilot comparison keeps the original restricted
reference pool as an additional sensitivity case.

The optional magnetization sensitivity table includes signed inputs,
absolute magnitudes, and zero-clipped values. The signed net scalar cannot
resolve magnetic orientation or ordering. The proposed CrystalFormer formula
manifest is a separate review input for future controlled recomputation.

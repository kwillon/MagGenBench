# Physical evaluation

## Predicted magnetization

Run from the checkout root with the project package and pymatgen available.
The run used pymatgen 2026.10.24. The commands work on Windows PowerShell with
the project's local virtual environment.

```powershell
.venv/Scripts/python.exe -m pytest tests/unit/test_physical_magnetization.py -q -p no:cacheprovider
.venv/Scripts/python.exe -m mvpipeline.magnetism.physical_batch
.venv/Scripts/python.exe scripts/analysis/audit_physical_evaluation_inputs.py
```

The commands create three files in `reproduced/physical_evaluation/`.

| File | Contents |
| --- | --- |
| `predicted_magnetization.csv` | One row per QC-passed structure, grouped by cohort as in the enrichment snapshot. Includes the DXMag scalar, CIF path and SHA-256, geometry label, formula-unit basis, cell metrics, calculation status and error message. |
| `reference_system_inventory.csv` | One row per required exact chemical system, including all nonempty subsystems. Counts candidates, checked CHGNet energies, parent systems and metadata hits. |
| `reference_audit.json` | Input SHA-256 values, model metadata, stage comparisons, CIF identity and composition checks, failed CHGNet IDs, and reference inventory totals. |

The full magnetization run produced 12,281 successful rows in each of two
runs. Both CSV files had SHA-256
`690129c0f75f24b47274c9501f1225bfad0f60a06f86dd50fe081f003b462b8b`.

For a parsed cell with volume \(V\) in Å³, composition mass \(W\) in atomic
mass units, and \(Z\) formula units, let \(m\) be the raw DXMag prediction in
\(\mu_B\) per formula unit. The predicted cell moment is \(mZ\) in \(\mu_B\).
The SI cell moment is \(mZ\mu_B\), with
\(\mu_B=9.2740100657\times10^{-24}\;\mathrm{A\,m^2}\).
The volumetric prediction is \(M=mZ\mu_B/(V\,10^{-30})\) in A/m and
\(M/1000\) in kA/m. The polarization is \(\mu_0M\) in T, with
\(\mu_0=1.25663706127\times10^{-6}\;\mathrm{H/m}\).
The mass prediction is \(mZ\mu_B/(Wm_u)\) in A·m²/kg, with
\(m_u=1.66053906892\times10^{-27}\;\mathrm{kg}\).
[CODATA 2022](https://physics.nist.gov/cuu/pdf/RevModPhys.97.025002.pdf)

DXMag's stored target is the median total moment in \(\mu_B\)/f.u. grouped by
formula. The calculation uses pymatgen's `get_integer_formula_and_factor()`
on the elemental composition of the parsed cell. For example, an ideal Heusler
cell containing \(X_8Y_4Z_4\) has four units of \(X_2YZ\). This convention
scales cell volume, composition mass, and cell moment equally under a change
of cell. Pymatgen uses its chemical formula conventions and rationalizes
fractional occupancies. The repository's training provenance establishes the
target unit but supplies no per-training-row mapping to independently verify
the formula basis for disordered or atypical compositions. Six candidate
cells have a noninteger formula-unit factor under this convention.
[DXMag training contract](magnetism_contract.md#verified-dxmag-runtime-profile)
[DXMag Computational HeuslerDB](https://www.nims.go.jp/group/spintheory/database/)

The output is predicted volumetric or mass magnetization based on a
composition-only regression and the as-generated structure. It provides no
evidence for saturation, magnetic ordering, temperature dependence or the
orientation of a magnetic moment. All 235 negative regression outputs remain
signed throughout the conversion.

## Input and geometry audit

The canonical input is `tables/08_standardized_enrichment/standardized_enrichment.csv`.
The four baseline models use the split of
`tables/04_magnetic_screening/baseline_master_production_annotations.csv`.
The other six cohorts use the production annotations from the standardized
cohort registry. Stage sources are the `standardized/<cohort>_chgnet.csv` and
`standardized/<cohort>_dxmag.csv` files in tables 06 and 07, with
`phase5b_<cohort>_*` stage files for CrystalFormer FT and CrystaLLM FT.
The older eight-cohort documentation is historical. The actual table 08
snapshot contains all ten cohorts.

All 12,281 `structure_id` values match `sample_uid` and are unique across
the joined QC and prediction sources. All 12,281 CIF paths and CIF hashes are
unique in the checkout. The CHGNet and DXMag stage files agree with the
joined snapshot to within CSV rounding. The largest differences are
`5.68e-14` eV for the total energy and `8.88e-16` μB for the moment.
The audit maps server paths by the exact
`samples/...` suffix and parses those local CIFs with the pipeline's
`Structure.from_file` convention. CrystaLLM FT IDs may contain the generation
prompt. For example, `crystallm_ft__Co2FeAl__14` is a Co3Si structure by
its atomic positions. The audit also found 1,038 CrystalFormer Base
annotations with different absolute cell compositions, including 582 with
different elemental ratios. Use the parsed cell composition and volume.
The saved CHGNet totals agree with the parsed cell atom count times the
per-atom energy for all 12,277 successful predictions.

The enrichment recipe predicts from the manifest CIFs via single-point
inference. Crys-JEPA Refined identifies a generated cohort. The geometry
label for this release is `as_generated_cif`. The repository's archived
relaxation input table is unrelated to these predictions. The current local
CIF hashes attest to the files used by this run. Historical input CIF hashes
and CHGNet package versions were not recorded in the stage CSVs.

The CHGNet backend maps the stored `default` selector to checkpoint
`0.3.0` and reads the intensive `e` output of `predict_structure(task="e")`.
The stored unit `eV` applies to the total column and the `eV_per_atom`
column is intensive. CHGNet 0.3.0 uses MPtrj labels from September 2022 MP
GGA/GGA+U calculations with MP2020 compatibility corrections. MagGenBench
does not add these corrections during inference. The checkpoint SHA-256 of
the historical server runs is unavailable. The four stored CHGNet failures
are graph-construction errors caused by isolated atoms, three in CrystalFormer
Base and one in CrystaLLM Base. All four have valid DXMag conversions.
[CHGNet model documentation](https://chgnet.lbl.gov/)

## Thermodynamic reference inventory

| Elements | QC structures | Exact candidate systems | Required systems including subsystems |
| ---: | ---: | ---: | ---: |
| 1 | 1,071 | 78 | 85 |
| 2 | 5,504 | 1,041 | 3,007 |
| 3 | 3,612 | 2,360 | 12,474 |
| 4 | 1,287 | 1,204 | 12,039 |
| 5 | 440 | 439 | 6,948 |
| 6 | 224 | 224 | 2,818 |
| 7 | 100 | 100 | 835 |
| 8 | 35 | 35 | 179 |
| 9 | 6 | 6 | 26 |
| 10 | 2 | 2 | 2 |
| **Total** | **12,281** | **5,489** | **38,413** |

Each required unary system needs a compatible elemental reference and
competing elemental phases. Multielement systems need all accessible phases
at their compositions and those of every nonempty subset. A complete query
with zero returned phases, a failed query, a missing elemental reference, and
a set of valid entries with failed CHGNet inference are distinct coverage
states.

The local `tables/mp_reference_for_benchmark.cache.json` contains 4,488
formula keys, 950 nonempty lists and 3,755 distinct MP material IDs. Its
lattice and symmetry metadata touch 789 required systems, including 74 of
85 elemental systems, and 728 exact candidate systems. The historical builder
queried by exact formula and retained lattice parameters, space group and
IDs. The cache has no atomic sites, compatible energies, calculation IDs or
MP release identifier. The packaged 8,000-member CIFMagFilter reference is
a label-stratified descriptor model. Local training and NOVAMAG adaptation
datasets have separate sampling purposes. None of these sources supplies a
versioned, coverage-audited thermodynamic phase inventory. The local Figure
4D DFT table provides magnetic moments and labels without compatible total
energies. The audit ran offline with zero MP API requests.

## Hull pilot protocol

1. Acquire a small, versioned reference snapshot for the pilot using an
   authorized MP account or a compatible exported dataset. Record the database
   release, query date and parameters, client and schema versions, source
   material and calculation IDs, run type, uncorrected energy, adjustments,
   corrected energy, composition, source structure hash and retrieval status.
   Cache by exact subsystem. Deduplicate entries by calculation identity and
   retain polymorphs, deprecated-entry policy and empty-query provenance.
2. **A, fixed MP hull.** Build each hull from MP `GGA_GGA+U` compatible entries
   whose correction convention matches CHGNet's label scale. Use corrected
   totals from the thermo dataset once and keep the reference hull fixed.
   Test energy alignment using paired CHGNet single points and MP energies
   on the same reference geometries, including elements, metallic and oxide
   phases, and GGA+U cases. Report bias and spread by chemistry on held-out
   systems. Withhold A for systems without established compatibility. Report
   residual model and candidate-geometry errors explicitly.
   [Materials Project phase diagrams](https://docs.materialsproject.org/methodology/materials-methodology/thermodynamic-stability/phase-diagrams-pds)
3. **B, CHGNet hull.** Evaluate elemental and compound reference structures
   with CHGNet 0.3.0 using the same single-point energy convention as the
   candidates. Pin the checkpoint file hash, package versions and execution
   settings. First check against frozen energies on a matched candidate
   subset. Include MP polymorphs above the DFT hull. An optional DFT-stable
   subset can be evaluated as a separate sensitivity check. Tag MP source
   geometries and generated candidate geometries explicitly. Any relaxation
   experiment needs separate geometries, energies, volumes and a consistent
   candidate/reference relaxation protocol.
4. Select about 150 candidates with seed `1984` from a stable sort by cohort,
   system and ID. Allocate about 15 per cohort, stratify by 1, 2, 3 and 4+
   elements where available and report empty strata. Include graph-error
   and rare high-order systems as explicit coverage cases. A ten-element
   system alone requires 1,023 subset checks. Add registered reference
   controls for elemental and known stable phases with valid energies.
5. For each mode, use `PhaseDiagram` with candidate `PDEntry` energy
   \(E_\mathrm{atom}N_\mathrm{atoms}\), in eV per represented cell.
   Compute formation energy against that mode's elemental references and
   store hull energy and signed distance in eV/atom, using
   `get_decomp_and_e_above_hull(..., allow_negative=True, check_stable=False)`
   on the fixed references. Record phase entry IDs and decomposition weights
   on the atomic-fraction basis. Check weight sum and reconstructed elemental
   fractions against the candidate. Store `max(signed_distance, 0)` as a
   separate screening column. A negative distance can reflect energy-model
   bias, geometry or incomplete reference coverage and does not establish a
   stable phase. Keep every calculation status, including unavailable A or B,
   in the pilot table.
6. Repeat with the frozen manifest and reference snapshot. Report sign and
   threshold agreement, signed distance residuals, differences in
   decomposition, reference coverage, and errors by cohort and system
   order. Use paired compatible DFT energies where available and identify
   overlap with the CHGNet training data for reference controls. Review the
   pilot and compute budget before a full run.

For cost planning, the full job has 38,413 unique exact subsystem keys and
up to 5,489 candidate-system diagrams per mode. Prefer a bulk snapshot or
batched retrieval over a call per key, with a completeness record per key.
A needs reference parsing, alignment controls and phase-diagram construction.
B adds one inference per distinct reference structure after deduplication.
If there are \(N\) such structures and measured throughput is \(r\)
structures/s, inference wall time is approximately \(N/r\) seconds on that
hardware before IO and hull building. For illustration, 10,000 structures
at 1–10 structures/s take 17 minutes to 2.8 hours. Neither \(N\) nor \(r\)
is measured here. Time reference retrieval, inference and high-order hull
construction independently in the pilot. Any approved full run should use
versioned reference and phase-diagram caches, resumable per-structure records
and explicit coverage and failure statistics.

### Executed pilot

Run from the checkout root. The magnetization CSV and initial audit are read
from the completed first-stage run. The first command writes the pilot
manifest once. The online downloader reads the key only from the process
environment. It materializes atomic structures and versioned corrected entries
from the MP thermo endpoint. The historical formula/lattice cache lacks
these inputs.

```powershell
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.download --inventory-only
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.download --batch-size 60
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.pilot --infer --reference-limit 1200 --site-limit 80 --threads 2
.venv/Scripts/python.exe scripts/analysis/audit_dxmag_formula_units.py
.venv/Scripts/python.exe scripts/analysis/report_physical_composition_impact.py
.venv/Scripts/python.exe scripts/analysis/report_thermodynamic_pilot.py
```

The pilot separates 150 primary candidates from 14 diagnostic rows. It
retrieved 9,400 entries using 155 API requests against release `2026.09.28`.
The 4,348 subsystem queries include the explicit successful empty queries.
The response requires a calculation identity and a thermodynamic energy match
after honoring the serialized correction. The downloader validates page counts
and IDs, rechecks the database version before checkpointing batches and
stores structure, phase, correction and retrieval provenance in SQLite.

The model runtime used CHGNet `0.4.2`, checkpoint `0.3.0`, PyTorch
`2.15.0+cpu` and pymatgen `2026.10.24`. The Windows build omitted the
optional Cython graph extension and used CHGNet's upstream Python graph
implementation. The published package source and unmodified checkpoint
were checked by SHA-256. Twenty candidate single points replay the frozen
predictions across all cohorts within `2e-5` eV/atom. Both modes reuse the
frozen candidate energies after this gate. The reference inference cache is
keyed by the structure hash and the checkpoint/runtime protocol.
[Upstream graph implementation](https://github.com/CederGroupHub/chgnet/blob/v0.4.2/chgnet/graph/converter.py)

The primary paired subset covers 144 candidates, including 35 with all
downloaded MP structures evaluated in both modes. The other 109 Mode B
distances are approximate under the reference inference budget. Both modes
withheld six primary results, three for missing Yb elemental references and
three for the six-element pilot complexity cap. The 14 diagnostics remain
outside the primary aggregate. Signed distances, reference flags, products,
atomic-fraction coefficients, and failures remain in the candidate tables.
The `pilot_report.md` and `pilot_statistics.json` artifacts record the
main and complete-case statistics, per-cohort results, and stable-only
sensitivity check. MP/CHGNet alignment on paired reference structures measures
model bias on that reference sample and may include MPtrj training overlap.

With the two SQLite caches, pilot manifest, reference manifest and
`chgnet_pilot_protocol.json` available, the following commands regenerate
the scientific tables without an API key, API access, or a CHGNet runtime.
Keep the pinned versions of pymatgen, NumPy and SciPy for exact reproduction.
The `reference_manifest.json` checksums bind the pilot rows and canonical
cached reference snapshot. The report reads the local DXMag evidence JSONs.

```powershell
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.download --offline
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.pilot
.venv/Scripts/python.exe scripts/analysis/report_thermodynamic_pilot.py
```

The [official DXMag June 2025 archive](https://www.nims.go.jp/group/spintheory/database/versions/)
has 791 negative values in `total magnetization (muB/f.u.)`. The cell and
per-formula-unit columns equal the published composition conversion for all
56,194 finite nonzero pairs. Of these cells, 18,108 use one formula unit
and 38,086 use two. The inputs measure signed net
moment under the source spin convention. Raw regressions and their signed
magnetization conversions retain this target. Spin orientation and magnetic
ordering remain undetermined. The DXMag audit JSONs record
the public release and checks, while the repository's donor provenance
continues to describe the model target.

CrystalFormer Base metadata preserve the same element sets but give 582
different atomic-fraction vectors and 456 proportional whole-cell formulas.
At fixed QC and space groups, the raw metadata gives 720 distinct formula
keys and 939 formula/space-group pairs, against 752 and 941 from parsed CIFs.
The compound-class labels agree in the controlled comparison. See the
generated `composition_discrepancy_impact.md` for downstream dependencies
and the four independently verified CHGNet graph failures.

## Regression evidence

Stage 3 adds a version-pinned bulk reference inventory, an exact LP solver
for high-dimensional compositions, a paired complete-pool sensitivity
experiment and resumable commands for both full-run modes.
[Full-run protocol and commands](physical_evaluation_full_run.md)

The main suite yielded 420 passed and 16 failed before the change, then 438
passed and the same 16 failed after it. The 18 added cases cover analytical
SI conversion, zero and invalid inputs, formula normalization and occupancy,
primitive and supercell invariance, and a CIF-to-CSV batch with retained errors.
Baseline failures involve historical cohort registry expectations, Windows
path and checksum handling, a publication PDF checksum, and a Figure 4 test
that imports CIFMagFilter. Bare root discovery raised six import errors for
the separately configured CIFMagFilter package. Running CIFMagFilter from
its own directory with `PYTHONPATH=src` yielded 31 passed.
`baseline.xml`, `baseline-main.xml`, `regression-main.xml` and `filter.xml`
are in the local `reproduced/physical_evaluation/` directory.

The thermodynamic pilot adds nine passing tests. The final main suite has
447 passes and the original 16 failures, with identical failing test IDs.
See `regression-thermodynamics-final.xml`. An offline pilot pass reproduced
the case manifest, reference manifest, hull and comparison CSVs, coverage,
alignment CSV, statistics JSON, and original magnetization CSV byte for byte.

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --junitxml=reproduced/physical_evaluation/baseline.xml
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --junitxml=reproduced/physical_evaluation/baseline-main.xml
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --junitxml=reproduced/physical_evaluation/regression-main.xml
Push-Location filter
$env:PYTHONPATH = (Resolve-Path src).Path
../.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --junitxml=../reproduced/physical_evaluation/filter.xml
Pop-Location
```

## Stage 4 full physical evaluation

The full runner reads the frozen Stage 3 snapshot and seeds a separate Stage 4
reference energy cache. Its commands run from the checkout root and write
under `reproduced/physical_evaluation/stage4/`. The snapshot command verifies
the original MP 2026.09.28 `GGA_GGA+U` Parquet, Delta logs, geometry index,
and normalized SQL payload. Stage 4 leaves the existing pilot outputs,
candidate energies, magnetization table and manuscript figures in place.

```powershell
.venv/Scripts/python.exe scripts/analysis/run_stage4_physical_evaluation.py
.venv/Scripts/python.exe scripts/analysis/run_stage4_physical_evaluation.py --verify-reuse
.venv/Scripts/python.exe -m mvpipeline.thermodynamics.stage4_statistics
.venv/Scripts/python.exe scripts/analysis/audit_stage4_physical_inputs.py
.venv/Scripts/python.exe scripts/analysis/plot_stage4_physical_evaluation.py
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --junitxml=reproduced/physical_evaluation/stage4/regression-stage4-final.xml
.venv/Scripts/python.exe scripts/analysis/report_stage4_physical_evaluation.py
```

The runner invokes `snapshot`, `hull-a`, `infer --scope full --batch-size 128`,
`hull-b`, `combine`, and `validate` on the existing module with
`--output-dir reproduced/physical_evaluation/stage4`. Use
`--from-step <step>` after a process interruption. The runner exposes the
isolated `reproduced/physical_evaluation/chgnet_runtime` directory during
inference when it exists. The historical-compatibility gate uses twenty
static CHGNet replay controls in all ten cohorts. The pinned reference
model uses CHGNet 0.4.2, checkpoint 0.3.0, the original legacy graph
implementation, two CPU threads, and a 6 Å atom graph cutoff.

The completed full run attempted 69,064 unique reference geometries and
retained 68,975 energies and 89 reference failures. The initial run made
59,634 new attempts and reused 9,430 checkpoints in 3,928.43 seconds of
inference wall time on CPU. Its original metrics are preserved in
`full_reference_inference_initial_summary.json`. For an existing run,
start at `--verify-reuse` and then run the analyses. Verification refuses
unresolved hull or reference checkpoint work before starting calculations.

At candidate elemental fractions \(x\), both modes minimize
\(H(x)=\sum_j w_j E_j\), where \(E_j\) is the eligible reference phase
energy per atom. The LP constraints are \(w_j\geq 0\),
\(\sum_j w_j=1\) and \(\sum_j w_j x_j=x\), where \(x_j\) is the
elemental fraction vector of phase \(j\). The signed hull distance is the
candidate energy per atom minus \(H(x)\). The screening distance is the
maximum of zero and the signed distance. Formation energies use the
elemental ground-state energies in each reference convention. The
decomposition weights are atomic fractions. Mode A consumes the MP-corrected
totals. Mode B takes reference single points under the pinned protocol.
The model comparison uses shared candidate energies and original CIF
compositions. Training overlap with MP data remains possible.

The combined output retains all 12,281 QC IDs, including missing candidate
energies and the missing elemental Yb reference. Mode B scores available
phases in an incomplete pool when all elemental references are present and
labels the score approximate. These rows are outside the matched complete
analysis. The validation independently reconstructs the energy and
composition of each reported decomposition, checks the CHGNet unit
conversion, and replays a seed-1984 subset. Checkpoint verification reruns
both hull commands and inference and requires zero new calculations and
identical hull hashes.

Mode A has 12,138 complete candidates. Mode B has 11,211 complete and
927 approximate candidates. Both modes retain the same 139 rows with
missing elemental Yb and four separate rows with missing candidate energies.
Complete Mode B candidate coverage is 11,211/12,281. Reference-energy
success instead uses 68,975/69,064.

The primary uncertainty intervals use 1,000 bootstrap samples of exact
candidate chemical-system clusters with seed 1984, conditional on the fixed
snapshot and models. The joint grid uses no higher than the screening
threshold, with a 1e-9 eV/atom numerical tolerance, and at least the
polarization threshold. The standalone below-threshold fractions use strict
inequalities. Generated denominators come from distinct IDs in the full QC
manifests. Upper and lower bounds preserve unresolved cases where observed
magnetization and, if available, the approximate hull distance permit
qualification. The physical-only upper sensitivity allows rejected
structures to qualify. Signed, magnitude, and clipped polarization are
separate representations. Their predicted values are based on a
composition-only moment model.

The Base versus FT or Refined analysis reports adapted-minus-base shifts.
Magnetic medians use the QC populations. The two hull evaluators use the
same complete candidates within each cohort. The contrasts describe
population shifts. A separate Stage 5 plan covers the proposed CrystalFormer
formula corrections and the checks required before updating downstream metrics.

See the generated `stage4_report.md` for measured runtime, reference and
candidate coverage, ten-cohort results, and known limitations. The generated
`methods_draft.md` and `results_draft.md` give concise English draft text.
Research PDFs, PNG previews, and their source CSVs are written under the Stage 4
`figures/` directory.

## Final validation and publication previews

Use complete-reference Mode B as the primary internal ML screen. Candidate
and reference energies use the same static CHGNet protocol. Mode A is the
supplementary comparison to the MP GGA/GGA+U reference energy convention.
Report both the common 11,211 complete cases and mode-specific coverage.
The signed distance retains values below the fixed reference hull. The
nonnegative screening distance is used for screening thresholds and
explicitly labeled in plots. A signed negative value alone does not establish
stability, and DXMag conversion gives predicted magnetization and
polarization for the stored cell.

The [final validation report](final_physical_validation.md) gives the
scientific checks, coverage-aware comparison, and reproduction commands for
the separate Figure 1 and Figure 5 preview directory. See the
[proposed captions and short B2 text](final_physical_manuscript_notes.md).

The [periodic-QC sensitivity and release report](publication_release_readiness.md)
records the Co self-image at 0.451 Å and its effect on retention. The
historical 12,281-row stage, 50 meV/atom previews and overlap sensitivities
remain available in the original scientific audits. These documents also
record the Fe/Co volume controls, the signed-hull comparison and candidate
outlier provenance.

```text
git show checkpoint/ssot-284875b9:docs/publication_integration_review.md
git show checkpoint/ssot-284875b9:docs/publication_physical_redesign.md
git show checkpoint/ssot-284875b9:docs/physical_plausibility_publication_polish.md
```

The [current publication map](publication_reproduction_map.md) supplies
the commands, frozen source tables and author handoff for the selected package.

# Publication release regression

The full suite ran on Windows with Python 3.14.3. Of the 481 tests, 480 passed and one failed. The integration baseline had 465 passes and 16 failures. The test IDs match the baseline exactly, with 15 failures resolved and no new failures or skips. [Baseline XML](../reproduced/physical_evaluation/publication_integration_review/regression.xml) · [Release XML](../reproduced/physical_evaluation/publication_release/regression.xml)

| Prior failing checks | Count | Cause and repair |
| --- | ---: | --- |
| Historical analysis v1 reproduction | 9 | The synthetic input fixture and the mock output builder used text-mode writes on Windows. They translated the LF and CRLF bytes that the test manifest hashed. The test helper now writes the exact UTF-8 bytes used to compute the fixture SHA-256. The production hash and invariant checks still run. |
| Fine-tuned annotation registry | 1 | The test described the older two-cohort registry. It now checks the exact four entries and the paths, model identity, run IDs and expected sizes for CrystalFormer FT and CrystaLLM FT. |
| Validation registry | 1 | The test omitted the registered CrystaLLM FT wrapper. It now checks that wrapper, its exact defaults and its output guard setting. |
| Validation command and output guard | 3 | The tests expected POSIX separators for native subprocess paths and the Windows output-guard message. They now compare exact native path strings and keep the argument order, working directory, environment, runner checks and guard condition. |
| Figure 4 environment score identity | 1 | The comparison test uses existing scored tables, but importing the module also imported the scoring-only `cifmagfilter` package. The scoring CLI now imports it when invoked. The disjoint and partial identity checks still run. |
| Publication PDF manifest | 1 | Figure 1 still has its existing SHA-256 mismatch. This is an author-owned artifact and the manifest needs reconciliation after manual approval. |

The separate `filter/.venv` already provides Python 3.12.13 and `cifmagfilter` 1.0.0. Both CLI extraction and model imports worked in that environment. The extraction and scoring workflow was outside the release regression and was not rerun. The filter package declares Python 3.11–3.13, so the Python 3.14 suite can test the paired score contract independently. [Filter package requirements](../filter/pyproject.toml) · [Environment comparison](../scripts/reproduction/check_figure4_environment.py)

## Remaining author action

`tests/publication/test_publication_artifacts.py::test_all_publication_pdf_checksums` fails for `paper/figures/fig01_pipeline.pdf`. An independent check hashed all 17 PDFs listed in the manifest and confirmed that the other 16 match. Figure 1's current digest is `6749b08ec700f9764070e6f1fa83aa62a6e2f6bc4a65d752258fa19d5e927691`. The manifest records `1aced36188b3e5e36f319eae3e063794aac894e9ac342b2dd6ce68f587bba409`. The author should reconcile the approved Illustrator export and its manifest entry after updating the figure. The release test should then be rerun. [Publication manifest](../paper/figures/SHA256SUMS.txt)

## Reproduce

```powershell
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --junitxml=reproduced/physical_evaluation/publication_release/regression.xml
```

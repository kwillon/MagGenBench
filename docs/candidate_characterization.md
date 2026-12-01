# MagGenBench candidate characterization

The package uses the corrected structural-QC population. It joins the release properties, composition correction, magnetization supplement and periodic distance audit by canonical structure ID. The join requires unique IDs and verifies the stored CIF SHA-256 whenever both inputs provide it. Blank values are missing. Explicit status fields distinguish missing energy, missing elemental references, approximate hulls and unassessed novelty.

## What was already calculated

The release already contained the candidate CHGNet energies, signed DXMag moments, all cell-to-SI conversions, both signed and nonnegative hull distances, reference coverage and the saved LP decomposition. The LP coefficients describe fractions of atoms. The corrected composition table provides the reduced formula and saved space group. The magnetic supplement provides atoms per cell and volumes per atom and per formula unit. The periodic audit provides the minimum periodic contact. When the limiting contact is a self-image, its distance is also available as the nearest self-image distance.

The master table combines these values with the release QC status and the physical plausibility diagnostics. For CrystalFormer Base, the formula uses parsed CIF sites and the generator metadata is kept in separate fields. Missing hull fields remain blank. No decomposition data are inferred for unsolved cases. The earlier analysis used the labels from the original generation metadata in some tables. The current chemical grouping consistently uses the corrected reduced formula.

## Additional characterization

Density and signed moment per atom use the saved mass, volume, moment and atom count. For audited outliers these agree with the independent CIF values. The code checks the full-cell magnetic moment, M, mass-normalized magnetization and μ₀M against the archived predictions. The small-volume flag uses the established 0.85 ratio to the same-element MP reference for elemental Fe and Co. The 0.85 ratio was the middle cutoff in the previous 0.75/0.85/0.95 sensitivity grid. Other compositions have `not_assessed`. Polarization above 3 T remains a diagnostic flag. Negative signed hull estimates have their own fields, since they are measured relative to a fixed reference hull.

Formula novelty uses exact relative elemental amounts in the archived MP thermo snapshot 2026.09.28 (GGA/GGA+U, Delta revision 4). The formula–space-group comparison uses the separate archived MP benchmark metadata, whose release version was not recorded. A pair can be absent from that local metadata while present elsewhere in MP. When the metadata has no entries for an exact composition, the formula–space-group novelty value is blank.

Structural matching was restricted to the strict candidates. The earlier generated-structure deduplication and Figure 3 composition matches compare generated structures, and the DFT identity joins preserve provenance to archived DFT rows. The new comparison uses only locally archived geometries of exactly the same elemental composition. Pymatgen StructureMatcher uses the MagGenBench tolerances ltol 0.2, stol 0.3 and angle tolerance 5°. It compares elemental occupancies and checks both matching directions. Primitive-cell reduction compares conventional cells and supercells that reduce to a common primitive cell. The explicit approximate supercell search is disabled, as in the repository's deduplication protocol. The scaled comparison can identify a known structure type even when cell volume differs. The second comparison keeps the original lattice scales. An archived match under either comparison is reported together with the separate result without scaling. Failed comparisons and incomplete coverage have explicit statuses. The pair evidence identifies each MP material and entry tested.

Thermodynamic or experimental validation, absolute structural novelty, general small-volume flags for compounds, and nonlimiting self-image distances were unavailable from the saved evidence. The 12,193 candidates outside strict structural matching retain a `not_assessed` status. The available MP pool uses one thermo snapshot and does not cover every material database or later MP release. A structure match does not establish the magnetic state of the candidate. A negative signed estimate does not establish stability. The signed magnetic and hull values remain predictions for unrelaxed generated structures.

## Verified populations and reference outcomes

| Metric | Strict | Strict with diagnostic ≤3 T |
| --- | ---: | ---: |
| Candidates | 87 | 49 |
| Elemental | 39 | 1 |
| Binary | 48 | 48 |
| Three or more elements | 0 | 0 |
| Unique formulas and compositions | 15 | 13 |
| Unique formula–space-group pairs | 67 | 42 |
| Known-reference structure matches | 48 | 16 |
| No match in available reference pool | 33 | 27 |
| Unresolved structural match | 6 | 6 |
| Diagnostic physical flags | 38 | 0 |
| Negative signed Mode B distance | 10 | 4 |

All expected population and formula counts agree with the corrected release. The match evidence contains 457 candidate–reference pairs. Both scale settings give identical binary outcomes for these pairs. The six unresolved cases lack exact-composition reference geometry in the archive. They comprise five Fe₂Co structures and one BeFe structure. The diagnostic flags in the table identify high polarization, a negative DXMag prediction or an available same-element volume ratio below 0.85. None of the 49 remaining candidates had an available Fe or Co volume control. Their zero diagnostic-flag count therefore does not establish independent physical validity.

All 38 strict candidates above 3 T are elemental Fe or Co. Of those, 32 match known reference structures and six have no match in the available pool. Their minimum volume ratio to the same-element control is 0.896, so the extreme signal in this selected group is not flagged by the earlier 0.85 volume diagnostic. Their median predicted moment is 4.68 μB per atom. The supplement's cutoff shows how the extreme predictions affect the composition and reference-match counts. It does not impose a new physical limit.

## Scientific summary

The corrected QC set has 12,280 structures. Complete Mode B estimates are available for 11,210. MatterGen produced the most qualifiers in the primary screen (935 of 1,223) and the strict screen (67 of 87). CrystalFormer, Con-CDVAE and CrystaLLM produced 8, 6 and 6 strict qualifiers, respectively. Crys-JEPA produced none.

The all-QC magnetization supplement gives the highest median volumetric magnetization to CrystaLLM FT (484.9 kA/m), followed by CrystalFormer FT (433.0 kA/m). MatterGen FT had the highest median DXMag moment per formula unit (3.273 μB/f.u.). Volumetric magnetization uses the moment divided by the volume per formula unit for each structure. A large predicted moment alone does not guarantee a high value after volume normalization.

The 87 strict candidates cover 15 compositions. Elemental Fe and Co account for 32 and 6 candidates, respectively, and make up all 38 strict predictions above 3 T. Their atomic volumes range from 0.896 to 1.052 times the same-element MP control. Their median predicted moment is 4.68 μB per atom. All volume ratios are above the earlier diagnostic cutoff of 0.85. Strong volume compression alone does not explain this strict high-polarization group. In the ≤3 T diagnostic group, 48 of 49 structures are binary compounds, with FeCo, FePd and FeRh the most common.

The local MP geometry comparison found matches for 48 of the 87 strict candidates and 16 of the 49 diagnostic candidates. The same candidates matched when lattice scaling was disabled. The comparison found no match in the available pool for 33 and 27 candidates, respectively. In both sets, six candidates lacked exact-composition reference geometries: five Fe₂Co and one BeFe. These outcomes are limited to the archived MP snapshot and the stated matching tolerances. The candidates remain model predictions. The study has no independent thermodynamic DFT validation or measurements of their magnetic properties.

## Reproduce from the checkout root

```powershell
.venv/Scripts/python.exe scripts/analysis/build_candidate_publication.py
.venv/Scripts/python.exe scripts/analysis/build_candidate_publication_figures.py
.venv/Scripts/python.exe -m pytest tests/publication/test_candidate_publication.py tests/publication/test_publication_screening.py tests/unit/test_physical_magnetization.py tests/publication/test_publication_typography.py tests/publication/test_manuscript_figure5_v2.py -q -p no:cacheprovider --junitxml=reproduced/physical_evaluation/publication_release/candidate_characterization/targeted.xml
.venv/Scripts/python.exe scripts/analysis/verify_candidate_publication.py
```

The first command performs the limited reference matching. The final verifier rebuilds the property joins and the candidate selections, validates the saved matches against the per-pair evidence, verifies source file hashes and records the output hashes. It uses no new structure matching. The figure command exports only Figure 5, the strict zoom, and the updated signed full-range figure. It copies the two historical full-range files byte for byte.

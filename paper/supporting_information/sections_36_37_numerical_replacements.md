# Numerical replacements for Sections 3.6 and 3.7

The comparisons below use the historical figure-source tables and supplied scenario excerpt in Git. The full editable manuscript was unavailable for a line-by-line check. An arrow gives the historical value followed by the verified replacement.

## Section 3.6 · Chemical diversity

- **CrystalFormer Base.** Retained count remains 1,083. The 582 stoichiometry corrections are part of 750 formula-label changes. Unique reduced formulas go from **720 (66.48%) to 752 (69.44%)**. Unique formula–space group pairs go from **939 (86.70%) to 941 (86.89%)**. Class labels and shares remain the same.
- **CrystalFormer FT.** Retained count goes from **1,380 to 1,379**. The 680 unique formulas and 1,075 unique formula–space group pairs remain represented, including the excluded Co structure's keys. The corresponding fractions go from **49.28% to 49.31%** and **77.90% to 77.96%**. The metal count goes from 202 to 201.

The table lists the affected Figure 6 class shares and adapted-minus-Base changes at audit precision. In the approved one-decimal annotations, CrystalFormer FT intermetallic share changes from 45.4% to 45.5%. The CrystalFormer intermetallic change goes from +16.5 to +16.6 pp, and the metal change goes from −9.8 to −9.9 pp. The CrystalFormer FT unique-pair fraction label changes from 77.9% to 78.0%.

| CrystalFormer class | FT share (%) | FT minus Base (pp) |
| --- | --- | --- |
| intermetallic | 45.4348 → 45.4677 | +16.5336 → +16.5665 |
| oxide | 1.8841 → 1.8854 | -9.8426 → -9.8413 |
| metal | 14.6377 → 14.5758 | -9.8314 → -9.8933 |
| chalcogenide | 1.2319 → 1.2328 | -7.5400 → -7.5392 |
| salt/ionic compound | 11.1594 → 11.1675 | +8.7587 → +8.7668 |
| halide | 2.2464 → 2.2480 | -1.9087 → -1.9071 |
| boride | 2.7536 → 2.7556 | +2.0149 → +2.0169 |
| pnictide | 5.3623 → 5.3662 | +2.0382 → +2.0421 |
| silicide | 8.6957 → 8.7020 | +6.6643 → +6.6706 |
| oxyhalide | 0.2174 → 0.2175 | -0.1520 → -0.1518 |
| Other | 6.3768 → 6.3814 | -6.7349 → -6.7303 |

[All Figure 6 values](figure6_numerical_verification.md)

## Section 3.7 · Multiobjective analysis

- **CrystalFormer Base unique reduced-formula yield.** 36.0000% → 37.6000%.
- **CrystalFormer FT QC retention.** 69.0000% → 68.9500%.
- **CrystalFormer FT 3d atomic content.** 47.9917% → 47.9417%.
- **CrystalFormer FT configured 3d/lanthanide union presence.** 64.6500% → 64.6000%.
- **CrystalFormer FT 3d presence.** 64.5500% → 64.5000%.

The table lists every change at the precision of Tables S9 and S10. All first-place frequencies, equal-weight ranks and Pareto memberships match the historical results within each of the nine variants.

| Variant | Generated set | Equal-weight score | Top 5 (%) |
| --- | --- | --- | --- |
| S1 | MatterGen FT | — | 65.020 → 65.115 |
| S1 | CrystalFormer Base | 0.3417 → 0.3476 | 0.365 → 0.935 |
| S1 | CrystalFormer FT | 0.6388 → 0.6384 | 98.645 → 97.965 |
| S1 | Crys-JEPA Refined | — | 26.165 → 26.180 |
| S2 | CrystalFormer Base | 0.4692 → 0.4751 | 76.375 → 78.520 |
| S2 | CrystalFormer FT | 0.3653 → 0.3651 | 23.625 → 21.480 |
| S3 | MatterGen FT | — | 46.610 → 46.740 |
| S3 | CrystalFormer Base | 0.4001 → 0.4060 | 0.475 → 1.225 |
| S3 | CrystalFormer FT | 0.6339 → 0.6335 | 99.060 → 98.165 |
| S3 | Crys-JEPA Refined | — | 34.575 → 34.590 |
| A | MatterGen FT | — | 52.315 → 52.360 |
| A | CrystalFormer Base | 0.3620 → 0.3679 | 0.350 → 0.890 |
| A | CrystalFormer FT | 0.6727 → 0.6723 | 99.460 → 98.875 |
| B | MatterGen FT | — | 36.330 → 36.455 |
| B | Con-CDVAE FT | — | 21.720 → 21.760 |
| B | CrystalFormer Base | 0.3701 → 0.3746 | 24.095 → 25.330 |
| B | CrystalFormer FT | 0.5078 → 0.5075 | 72.935 → 71.525 |
| B | Crys-JEPA Refined | — | 55.260 → 55.270 |
| C | MatterGen FT | — | 46.915 → 46.990 |
| C | Con-CDVAE Base | — | 79.380 → 79.385 |
| C | Con-CDVAE FT | — | 22.895 → 22.930 |
| C | CrystalFormer Base | 0.3738 → 0.3783 | 28.630 → 29.755 |
| C | CrystalFormer FT | 0.4823 → 0.4819 | 56.755 → 55.470 |
| C | Crys-JEPA Refined | — | 67.170 → 67.215 |
| S1-2D | CrystalFormer Base | 0.2336 → 0.2425 | 2.765 → 5.045 |
| S1-2D | CrystalFormer FT | 0.5953 → 0.5948 | 97.235 → 94.955 |
| S2-2D | CrystalFormer Base | 0.4249 → 0.4337 | — |
| S3-2D | CrystalFormer Base | 0.3212 → 0.3301 | 3.780 → 6.710 |
| S3-2D | CrystalFormer FT | 0.5879 → 0.5876 | 96.220 → 93.290 |

## Historical claims verified on corrected data

- **QC retention versus unique-formula yield.** Pearson r changes from 0.845152142 to 0.844653763 and rounds to **0.845** in both cases. Spearman ρ is 0.915151515, reported as **0.915**. Both measures compare the ten generated sets. Unique-formula yield shares a QC-retention component.
- **Alternative objectives.** A → C still expands the Pareto front from **five to seven** sets and moves Crys-JEPA Refined from **seventh to fourth**. C adds Crys-JEPA Base and Refined to the five sets shared by A and B. B → C gives the same front expansion and a **fifth-to-fourth** change for Crys-JEPA Refined. S1 has six efficient sets.
- **QC-retention ablation.** In S3, Con-CDVAE Base leads MatterGen Base (0.8874 and 0.8780). In S3-2D, MatterGen Base leads Con-CDVAE Base (0.8756 and 0.8312). Pareto membership is identical for each S1–S3 scenario and its 2D version.

[Table S9](table_s9_multiobjective_scenarios.md) · [Table S10](table_s10_multiobjective_sensitivity.md) · [Historical scenario excerpt](../../reproduced/multiobjective/figure8/audit_2026-11-09/manuscript_excerpt_supplied.md) · [Audit and export script](../../scripts/analysis/audit_sections_36_37.py)

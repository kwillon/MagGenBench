# Figure 6 numerical verification

## Compound-class fractions within each QC-retained set (%)

The ten named classes and the aggregate Other reproduce panel A. Other sums every remaining source class.

| Generated set | intermetallic | oxide | metal | chalcogenide | salt/ionic compound | halide | boride | pnictide | silicide | oxyhalide | other |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MatterGen Base | 48.8232 | 14.7858 | 0.9053 | 1.6898 | 2.1123 | 4.1642 | 2.1123 | 3.8021 | 2.4744 | 4.5866 | 14.5444 |
| MatterGen FT | 55.0145 | 0.0000 | 1.5988 | 0.1453 | 17.4419 | 0.0000 | 2.5436 | 5.3779 | 12.7907 | 0.0000 | 5.0872 |
| Con-CDVAE Base | 14.4313 | 20.9764 | 1.9313 | 14.4313 | 1.6094 | 14.0021 | 0.3219 | 4.2918 | 0.6974 | 13.5193 | 13.7876 |
| Con-CDVAE FT | 18.6297 | 0.0000 | 4.8499 | 1.7706 | 14.2417 | 0.0000 | 27.7136 | 9.5458 | 6.3125 | 0.0000 | 16.9361 |
| CrystalFormer Base | 28.9012 | 11.7267 | 24.4691 | 8.7719 | 2.4007 | 4.1551 | 0.7387 | 3.3241 | 2.0314 | 0.3693 | 13.1117 |
| CrystalFormer FT | 45.4677 | 1.8854 | 14.5758 | 1.2328 | 11.1675 | 2.2480 | 2.7556 | 5.3662 | 8.7020 | 0.2175 | 6.3814 |
| CrystaLLM Base | 29.5918 | 45.9184 | 0.0000 | 0.0000 | 0.0000 | 12.2449 | 8.1633 | 0.0000 | 4.0816 | 0.0000 | 0.0000 |
| CrystaLLM FT | 74.1935 | 0.0000 | 2.3041 | 0.9217 | 0.0000 | 0.4608 | 3.2258 | 0.4608 | 18.4332 | 0.0000 | 0.0000 |
| Crys-JEPA Base | 30.3288 | 16.3265 | 1.7007 | 13.1519 | 4.7052 | 11.2812 | 2.1542 | 4.0249 | 4.9887 | 3.0612 | 8.2766 |
| Crys-JEPA Refined | 76.0855 | 0.0000 | 20.2203 | 0.3240 | 0.0000 | 0.1296 | 0.3889 | 0.9073 | 0.0648 | 0.0000 | 1.8795 |

## FT or Refined minus Base (percentage points)

| Generator | intermetallic | oxide | metal | chalcogenide | salt/ionic compound | halide | boride | pnictide | silicide | oxyhalide | other |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MatterGen | +6.1914 | -14.7858 | +0.6936 | -1.5445 | +15.3296 | -4.1642 | +0.4314 | +1.5759 | +10.3163 | -4.5866 | -9.4571 |
| Con-CDVAE | +4.1984 | -20.9764 | +2.9186 | -12.6607 | +12.6323 | -14.0021 | +27.3917 | +5.2540 | +5.6151 | -13.5193 | +3.1486 |
| CrystalFormer | +16.5665 | -9.8413 | -9.8933 | -7.5392 | +8.7668 | -1.9071 | +2.0169 | +2.0421 | +6.6706 | -0.1518 | -6.7303 |
| CrystaLLM | +44.6017 | -45.9184 | +2.3041 | +0.9217 | +0.0000 | -11.7841 | -4.9375 | +0.4608 | +14.3515 | +0.0000 | +0.0000 |
| Crys-JEPA | +45.7567 | -16.3265 | +18.5197 | -12.8279 | -4.7052 | -11.1516 | -1.7653 | -3.1176 | -4.9239 | -3.0612 | -6.3972 |

## Formula diversity within each QC-retained set

| Generated set | QC retained | Unique formulas | Unique formulas (%) | Unique formula–space group pairs | Unique pairs (%) |
| --- | --- | --- | --- | --- | --- |
| MatterGen Base | 1657 | 1392 | 84.0072 | 1599 | 96.4997 |
| MatterGen FT | 1376 | 412 | 29.9419 | 966 | 70.2035 |
| Con-CDVAE Base | 1864 | 1842 | 98.8197 | 1849 | 99.1953 |
| Con-CDVAE FT | 1299 | 574 | 44.1878 | 574 | 44.1878 |
| CrystalFormer Base | 1083 | 752 | 69.4367 | 941 | 86.8883 |
| CrystalFormer FT | 1379 | 680 | 49.3111 | 1075 | 77.9550 |
| CrystaLLM Base | 98 | 34 | 34.6939 | 51 | 52.0408 |
| CrystaLLM FT | 217 | 99 | 45.6221 | 141 | 64.9770 |
| Crys-JEPA Base | 1764 | 1730 | 98.0726 | 1733 | 98.2426 |
| Crys-JEPA Refined | 1543 | 867 | 56.1892 | 901 | 58.3927 |

The CrystalFormer FT exclusion was `crystalformer_ft__cf_repr_ft_v1__s12__000066`. The two diversity counts stay fixed because both keys remain represented. The removed structure reduced the metal count by one. The percentages in panels C and D use the final retained count for each set.

[Compound-class source](../../reproduced/physical_evaluation/publication_release/source_tables/fig06_compound_classes.csv) · [Diversity source](../../reproduced/physical_evaluation/publication_release/source_tables/fig06_diversity_summary.csv)

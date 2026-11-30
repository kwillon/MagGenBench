# Figure 5 publication preview and physical plausibility

The [publication polish outputs](../reproduced/physical_evaluation/publication_polish/) use the frozen Stage 4 data. They retain the original candidate IDs, scores and CIFs. Figure 5 is a preview for author review. The selected publication figures and manuscript remain in their original locations.

## Physical plausibility

The diagnostic thresholds of 3, 5 and 10 T organize the audit. They are not universal material limits. At screening distance ≤50 meV/atom and signed polarization ≥0.5 T, the complete Mode A sample has 45 confirmed qualifiers under all three high-polarization exclusions. Mode B has 969, of which 50 exceed 3 T, 13 exceed 5 T and zero exceed 10 T. Diagnostic removal reduces the Mode B counts to 919, 956 and 969, respectively. With negative signed hull distances excluded as well, A stays at 38 and B changes from 796 to 752, 783 and 796. The primary generator order remains the same across these cuts. At 1.5 T, some other energy-threshold cells have rank changes. The audit records each affected cell.

Local bcc Fe and hcp Co provide elemental comparisons of volume per atom. Among the high-polarization Fe/Co candidates, all 53 below 85% of their corresponding prototype volume failed the screening cut of 100 meV/atom in both modes. At the broader diagnostic cut of 95% of prototype volume, six candidates still meet the joint threshold in B and zero in A. This is evidence that the existing hull score can often flag severe compression in this specific population. The score is an indirect filter without a geometric guarantee.

The extreme Fe cell reaches 12.730 T at 4.287 Å³ per atom. The shortest periodic neighbor distance in that cell is about 1.506 Å. For a Co cell the shortest distance is 0.451 Å, a periodic image of the same site. The original distinct-site QC calculation reported 3.579 Å for that cell, since its diagonal exclusion bypassed the same-site image. Its scores are about 7.82 eV/atom in A and 7.74 eV/atom in B. The current audit records the issue separately and leaves historical QC unchanged.

For the paper, separate predicted signed DXMag polarization from measured saturation. Explain that the elemental Fe/Co moment is composition-based and fixed across polymorphs, while very small cell volumes can inflate its normalized value. Distinguish periodic geometry checks from thermodynamic screening. Both hull protocols are static and depend on reference coverage. A negative signed distance indicates a score below the fixed reference hull. It cannot establish stability independently.

See the full [physical plausibility audit](../reproduced/physical_evaluation/publication_polish/physical_plausibility_audit.md) and associated candidate and threshold tables for assumptions, coverage, and denominators.

## Figure design and quantitative overlap

The final Figure 5 extends the minimal redesign. Panel A is the full landscape. Equal-size panels B–F present the five generators in the original order with Base circles, FT/Refined triangles, and median shifts computed from the complete cohorts. Shared axis labels and a single legend keep the page compact. The more opaque points and slightly larger CrystaLLM markers improve visibility of sparse cohorts. The original Figure 5 palette, regular Ebrima, 14.5 pt panel labels, 11.5 pt axis labels, 9.5 pt ticks, and 450 dpi PNG output are retained.

The main Mode B view uses screening distance max(0, signed) from 0 to 7,000 meV/atom and signed polarization from −0.05 to 3 T. The hull axis is symlog with a 50 meV/atom linear threshold to give the low-hull region more space. 10,279 of 11,211 complete points are displayed. Of the 932 outside the window, 655 exceed only the hull limit, 214 exceed only the magnetic limit, and 63 exceed both. CrystaLLM contributes 196 visible points out of 314. Both the lightly shaded and unshaded editions use the same points and limits. The full-range signed edition shows all 11,211 values. The supplement uses the existing audited density and coverage tables and the exact reference color ramp from the selected S3 renderer. Its focus and full-range versions differ in panel A's window.

The OVL and SWD1 audit reproduced the 40 prior signed-space comparisons exactly and isolates changes due to the reference population, signed or zero-clipped hull values, hull-axis transforms, normalization, and outlier exclusions. Changing from matched to mode-specific complete coverage shifts the 15×15 OVL by at most 0.012 in Mode A and produces the same results in B. Changing from signed to zero-clipped coordinates can shift it by up to 0.146. Exclusion above 3 T shifts SWD1 by up to 0.182 in the nonnegative screening space. These results are sensitive to the coordinate transformation and outlier policy. [Overlap audit and method](../reproduced/physical_evaluation/publication_polish/figure5_ovl_swd1_audit.md)

## Reproduce

```powershell
.venv/Scripts/python.exe scripts/analysis/audit_physical_plausibility.py
.venv/Scripts/python.exe scripts/analysis/plot_final_figure5_polish.py
.venv/Scripts/python.exe scripts/analysis/audit_figure5_overlap_sensitivity.py
.venv/Scripts/python.exe scripts/analysis/plot_final_figure5_polish.py --output-dir reproduced/physical_evaluation/publication_polish/reproduction_check
.venv/Scripts/python.exe scripts/analysis/audit_figure5_overlap_sensitivity.py --output-dir reproduced/physical_evaluation/publication_polish/reproduction_check
.venv/Scripts/python.exe scripts/analysis/verify_final_figure5_polish.py
```

The audit reuses the existing >3 T records and reparses those CIFs for the additional periodic distances. These commands require the completed Stage 4 and publication redesign CSVs. The verifier also uses the saved targeted and regression XML files. [English B2 captions](../reproduced/physical_evaluation/publication_polish/figure_captions.md) · [Regression report](../reproduced/physical_evaluation/publication_polish/regression_report.md)

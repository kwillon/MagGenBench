# Figure 1 Illustrator handoff

Edit the selected Figure 1 artwork in Illustrator. Record the new PDF SHA-256 after the author approves the exported artwork.

| Existing area | Proposed artwork text |
| --- | --- |
| Training data | **Curated magnetic-domain adaptation data**. **NOVAMAG consortium, 2019 (v1.0)**. **1,426 curated structures**. If split sizes are shown, use **1,139 train · 142 validation · 145 test**. |
| Training data footnote, if space permits | **Prepared inputs; checkpoint-specific training provenance varies by model.** Put the CrystalFormer variant sizes in the caption or Methods. |
| Structural QC | **Periodic geometry QC**. **Check distinct sites and nonzero periodic images**. If a distance cutoff is shown, use **Reject <0.7 Å**. |
| CHGNet property branch | **Static CHGNet candidate energy** → **Reference phases and LP hull** → **Predicted energy above hull**. Mark **Mode B: complete CHGNet reference pools** and **Mode A: corrected MP reference energies**. |
| DXMag property branch | **DXMag moment per formula unit** → **Cell moment from formula units per cell** → **Volume- and mass-normalized magnetization**. Add **Predicted polarization μ₀M**. |
| Population-level landscape | **Joint physical screening**. Use **Energy above hull and predicted magnetic polarization** for the property comparison. |
| Candidate-level DFT | **Magnetic DFT comparison**. Keep this branch separate from the thermodynamic hull, and label its output **Magnetic state and moment**. |

The prepared split consists of 1,426 records traced to the 2019 NOVAMAG consortium deposit, DOI 10.5281/zenodo.3241267. Replace the current MAGNDATA/NovoMag/NEMAD list inside the adaptation input block with the verified NOVAMAG label. The mixed intermediate includes NEMAD rows, but the released prepared split contains none. MAGNDATA contribution to the released split is unverified. A separate 2025 Novomag database is a different deposit. The CrystalFormer representation uses 1,134 training, 142 validation and 145 test examples after a five-row training exclusion. Exact training inputs for individual checkpoints remain unverified where the model-specific archives lack linkage. Keep materials reference pools and adaptation inputs separate. [Prepared dataset and provenance](../adaptation_data/README.md) · [Source manifest](../adaptation_data/provenance/sources.json)

## Proposed caption

**Figure 1. MagGenBench workflow and physical screening.** Generated structures are harmonized as CIFs and screened using structural quality control, including minimum distances to nonzero periodic images. The released magnetic-domain adaptation dataset contains 1,426 curated structures from the 2019 NOVAMAG consortium deposit. The thermodynamic branch scores candidates against competing reference phases using a composition-constrained hull. The primary Mode B screen uses static CHGNet energies for both candidates and reference phases. Mode A compares candidate predictions to corrected Materials Project reference energies. The magnetic branch converts the DXMag moment per formula unit to a cell moment and then to volumetric and mass magnetization and predicted polarization. The joint screen combines energy above hull and predicted polarization. The separate DFT branch concerns candidate magnetic states and moments.

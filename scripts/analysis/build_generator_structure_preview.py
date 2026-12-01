"""Illustrate representative saved cells without recomputing candidate properties."""

import argparse
from itertools import product
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from build_generator_physical_benchmark import COHORT, ENERGY, MASTER, ORDER, OUT, POL
from mvpipeline.analysis.publication_style import GENERATOR_COLORS
from mvpipeline.analysis.typography import apply_ebrima_typography
from mvpipeline.enrichment.standardized import sha256_file
from mvpipeline.magnetism.physical_batch import sample_cif_path
from mvpipeline.pipeline.enrichment_annotations import default_structure_loader


def build(output):
    source = sha256_file(MASTER)
    data = pd.read_csv(MASTER, low_memory=False)
    # Select from nonnegative signed estimates so the display does not rely
    # on a below-reference score or on the high-polarization diagnostic group.
    eligible = data.loc[data.primary_qualified & ~data.elemental_material & data[POL].le(3)
                        & data.physical_plausibility_assessment_status.eq("screened_without_independent_physical_validation")
                        & data.mode_b_negative_signed_hull_distance.eq(False)]
    examples, records = {}, []
    for key, label in ORDER.items():
        pool = eligible.loc[eligible[COHORT].eq(key)]
        record = {"analysis_cohort": key, "cohort_label": label, "n_eligible": len(pool),
                  "structure_id": "", "formula": "", "cif_path": "", "cif_sha256": "", "energy_meV": "", "polarization_T": ""}
        if not pool.empty:
            values = pool[[ENERGY, POL]]
            ranks = values.rank(pct=True, method="average")
            row = pool.assign(distance=(ranks-.5).pow(2).sum(axis=1)).sort_values(["distance", "structure_id"]).iloc[0]
            path = sample_cif_path(row.cif_path)
            assert sha256_file(path) == row.cif_sha256
            structure = default_structure_loader(str(path))
            examples[key] = (structure, row.generator, row.corrected_reduced_formula)
            record.update(structure_id=row.structure_id, formula=row.corrected_reduced_formula, cif_path=path.as_posix(),
                          cif_sha256=row.cif_sha256, energy_meV=row[ENERGY]*1000, polarization_T=row[POL])
        records.append(record)
    apply_ebrima_typography()
    fig = plt.figure(figsize=(12, 6), layout="constrained")
    elements = sorted({site.species_string for structure, _, _ in examples.values() for site in structure})
    colors = dict(zip(elements, plt.get_cmap("tab20").colors))
    for i, (key, label) in enumerate(ORDER.items(), 1):
        ax = fig.add_subplot(2, 5, i, projection="3d", proj_type="ortho")
        ax.set_axis_off()
        ax.set_title(label, fontsize=14, pad=2)
        if key not in examples:
            ax.text2D(.5, .47, "No eligible example", transform=ax.transAxes, ha="center", fontsize=12)
            continue
        structure, generator, formula = examples[key]
        ax.title.set_color(GENERATOR_COLORS[generator])
        positions = (structure.frac_coords % 1) @ structure.lattice.matrix
        corners = np.array(list(product((0, 1), repeat=3)))
        xyz = corners @ structure.lattice.matrix
        for i, j in zip(*np.where(np.triu(np.abs(corners[:, None]-corners).sum(axis=2) == 1)), strict=True):
            ax.plot(*xyz[[i, j]].T, color=".5", lw=.9)
        for element in sorted({site.species_string for site in structure}):
            mask = [site.species_string == element for site in structure]
            ax.scatter(*positions[mask].T, color=colors[element], s=41, edgecolors="white", linewidths=.5)
        for set_limits, projection in zip((ax.set_xlim, ax.set_ylim, ax.set_zlim), xyz.T, strict=True):
            set_limits(projection.min()-.2, projection.max()+.2)
        ax.set_box_aspect(np.ptp(xyz, axis=0)+.4)
        ax.view_init(elev=22, azim=-59)
        ax.text2D(.5, -.045, formula, transform=ax.transAxes, ha="center", fontsize=13)
    output.mkdir(parents=True, exist_ok=True)
    name = "supp_generator_structure_preview"
    fig.savefig(output / f"{name}.pdf", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(output / f"{name}.png", dpi=450)
    plt.close(fig)
    pd.DataFrame(records).to_csv(output / "source_structure_preview.csv", index=False, lineterminator="\n")
    assert sha256_file(MASTER) == source
    assert all(sha256_file(Path(r["cif_path"])) == r["cif_sha256"] for r in records if r["cif_path"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    build(parser.parse_args().output)

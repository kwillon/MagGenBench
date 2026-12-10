"""Compare generator families on the complete Mode B population of Figure 5."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from mvpipeline.analysis.figure5_overlap import (
    COHORTS, FAMILIES, compare_families, standardize,
)

RELEASE = Path("reproduced/physical_evaluation/publication_release")
POINTS = RELEASE / "source_tables/figure5_plot_points.csv"
PROPERTIES = RELEASE / "physical_properties_release.csv"
QC = RELEASE / "corrected_population_manifest.csv"
OUTPUT = Path("reproduced/supplementary/figure5_overlap_mode_b")
ID = "structure_id"
ENERGY = "screening_b_meV_per_atom"
RELEASE_ENERGY = "mode_b_screening_hull_distance_eV_per_atom"
POLARIZATION = "predicted_magnetic_polarization_T"
COVERAGE = "mode_b_reference_coverage"
STATUS = "mode_b_calculation_status"
FAMILY = "generator"
COHORT = "analysis_cohort"
FAMILY_BY_COHORT = dict(zip(COHORTS, np.repeat(FAMILIES, 2), strict=True))


def read_indexed(path, fields):
    data = pd.read_csv(path, usecols=[ID, *fields])
    ids = data[ID]
    if ids.isna().any() or ids.str.strip().eq("").any() or not ids.is_unique:
        raise ValueError(f"{path} contains missing or duplicate structure IDs")
    return data.set_index(ID)


def load_population():
    points = read_indexed(POINTS, [COHORT, FAMILY, ENERGY, POLARIZATION, COVERAGE, "shown_in_focus"])
    release = read_indexed(PROPERTIES, [COHORT, FAMILY, RELEASE_ENERGY, POLARIZATION, COVERAGE, STATUS, "cif_sha256"])
    qc = read_indexed(QC, [COHORT, "cif_sha256", "release_qc_status"])
    retained = qc.loc[qc.release_qc_status.eq("validated")]
    if len(release) != 12280 or set(release.index) != set(retained.index):
        raise ValueError("Physical properties must match the corrected QC population")
    pd.testing.assert_frame_equal(release[[COHORT, "cif_sha256"]], retained.loc[release.index, [COHORT, "cif_sha256"]])

    complete = release.loc[release[COVERAGE].eq("complete") & release[STATUS].eq("ok")]
    if len(points) != 11210 or set(points.index) != set(complete.index):
        raise ValueError("Figure 5 points must contain every complete Mode B estimate")
    complete = complete.loc[points.index]
    pd.testing.assert_frame_equal(points[[COHORT, FAMILY, COVERAGE]], complete[[COHORT, FAMILY, COVERAGE]])
    np.testing.assert_allclose(points[ENERGY], 1000 * complete[RELEASE_ENERGY], rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(points[POLARIZATION], complete[POLARIZATION], rtol=1e-12, atol=1e-12)
    if not points[COHORT].map(FAMILY_BY_COHORT).eq(points[FAMILY]).all() or set(points[COHORT]) != set(COHORTS):
        raise ValueError("Unexpected generator family or cohort in Figure 5")
    if not np.isfinite(points[[ENERGY, POLARIZATION]].to_numpy()).all() or points[ENERGY].lt(0).any():
        raise ValueError("Expected finite polarization and finite nonnegative screening energy")
    return points


def main(output):
    points = load_population()
    fields = [ENERGY, POLARIZATION]
    z, mean, std = standardize(points[fields].to_numpy())
    groups = [z[points[FAMILY].eq(family)] for family in FAMILIES]
    repeats, projections, seed = 500, 128, 1984
    result, shifts, samples, grids, directions = compare_families(z, groups, repeats, projections, seed)
    metadata = {
        "source_sha256": {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (POINTS, PROPERTIES, QC)},
        "axes": dict(zip(fields, ("meV/atom", "T"), strict=True)),
        "energy_transform": "linear before standardization",
        "population": len(points),
        "cohort_sizes": points.groupby(COHORT, sort=False).size().to_dict(),
        "family_sizes": dict(zip(FAMILIES, (len(group) for group in groups), strict=True)),
        "outside_figure_window": int(points.shown_in_focus.eq(False).sum()),
        "polarization_above_3T": int(points[POLARIZATION].gt(3).sum()),
        "range": {field: [float(points[field].min()), float(points[field].max())] for field in fields},
        "mean": dict(zip(fields, mean.tolist(), strict=True)),
        "std": dict(zip(fields, std.tolist(), strict=True)),
        "standardization_ddof": 0,
        "primary_bins": 15,
        "edges": {str(bins): [edge.tolist() for edge in edges] for bins, edges in grids.items()},
        "directions": directions.tolist(),
        "projections": projections,
        "bootstrap_repeats": repeats,
        "projection_seed": seed,
        "bootstrap_seed": seed + 1,
        "balanced_subsample_seed": seed + 2,
        "numpy_version": np.__version__,
        "pandas_version": pd.__version__,
    }
    output.mkdir(parents=True, exist_ok=True)
    result.to_csv(output / "pairwise_overlap.csv", index=False, lineterminator="\n")
    shifts.to_csv(output / "grid_origin_sensitivity.csv", index=False, lineterminator="\n")
    np.savez_compressed(output / "resampling_distributions.npz", **samples)
    (output / "analysis_parameters.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    main(parser.parse_args().output_dir)

"""Summarize signed magnetic properties for the corrected structural-QC population."""

import argparse
from functools import lru_cache
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pymatgen.core import Composition

from mvpipeline.analysis.publication_style import GENERATOR_COLORS, apply_publication_style
from mvpipeline.analysis.typography import prepare_figure_typography
from mvpipeline.magnetism.physical import (
    ANGSTROM_CUBED_TO_M_CUBED, BOHR_MAGNETON_A_M2, VACUUM_PERMEABILITY_H_PER_M,
)

RELEASE = Path("reproduced/physical_evaluation/publication_release")
COHORT = "analysis_cohort"
FAMILY = "generator"
STATE = "analysis_state"
BASE_STATES = {"base", "baseline"}
MOMENT = "magnetism_predicted_moment_value"
Z = "formula_units_per_cell"
CELL_MOMENT = "predicted_cell_moment_muB"
V_CELL = "unit_cell_volume_A3"
V_FU = "volume_per_formula_unit_A3"
V_ATOM = "volume_per_atom_A3"
MAG = "predicted_volumetric_magnetization_kA_m"
MASS_MAG = "predicted_mass_magnetization_A_m2_kg"
POL = "predicted_magnetic_polarization_T"
METRICS = (MOMENT, Z, CELL_MOMENT, V_FU, V_ATOM, MAG, MASS_MAG, POL)
QUANTILES = [.05, .25, .5, .75, .95]
QUANTILE_NAMES = ["p05", "p25", "median", "p75", "p95"]
TO_KA_M = BOHR_MAGNETON_A_M2 / ANGSTROM_CUBED_TO_M_CUBED / 1000


@lru_cache(maxsize=None)
def cell_atoms(formula):
    return Composition(formula).num_atoms


def load_candidates(release):
    identities = ["structure_id", COHORT, FAMILY, STATE]
    columns = identities + ["cif_sha256", "cell_composition", "formula_unit", V_CELL, "unit_cell_mass_kg",
                            "magnetism_status", "calculation_status", "magnetism_moment_unit",
                            "magnetism_moment_normalization", MOMENT, Z, CELL_MOMENT, MAG, MASS_MAG, POL]
    data = pd.read_csv(release / "physical_properties_release.csv", usecols=columns)
    qc = pd.read_csv(release / "corrected_population_manifest.csv")
    qc = qc.loc[qc.release_qc_status.eq("validated"), ["structure_id", COHORT, "cif_sha256"]]
    keys = ["structure_id", COHORT, "cif_sha256"]
    pd.testing.assert_frame_equal(data[keys].sort_values("structure_id").reset_index(drop=True),
                                  qc[keys].sort_values("structure_id").reset_index(drop=True))
    assert len(data) == 12280 and data.structure_id.is_unique and data[COHORT].nunique() == 10
    assert data[["magnetism_status", "calculation_status"]].eq("ok").all().all()
    assert data.magnetism_moment_unit.eq("muB").all()
    assert data.magnetism_moment_normalization.eq("per_formula_unit").all()
    data["atoms_per_cell"] = data.cell_composition.map(cell_atoms)
    divisors = data[[Z, V_CELL, "unit_cell_mass_kg", "atoms_per_cell"]]
    assert np.isfinite(divisors).all().all() and divisors.gt(0).all().all()
    data[V_FU] = data[V_CELL] / data[Z]
    data[V_ATOM] = data[V_CELL] / data.atoms_per_cell
    assert np.isfinite(data[list(METRICS)]).all().all()
    for col, expected in (
        (CELL_MOMENT, data[MOMENT] * data[Z]),
        (MAG, TO_KA_M * data[MOMENT] / data[V_FU]),
        (MASS_MAG, BOHR_MAGNETON_A_M2 * data[CELL_MOMENT] / data.unit_cell_mass_kg),
        (POL, VACUUM_PERMEABILITY_H_PER_M * 1000 * data[MAG]),
    ):
        np.testing.assert_allclose(data[col], expected, atol=1e-11, rtol=1e-10)
    return data.drop(columns=["magnetism_status", "calculation_status"])


def cohort_summary(data):
    result = []
    for (family, state, cohort), group in data.groupby([FAMILY, STATE, COHORT], sort=False):
        quantiles = group[list(METRICS)].quantile(QUANTILES).T.set_axis(QUANTILE_NAMES, axis=1)
        result.append(quantiles.assign(generator=family, analysis_state=state, analysis_cohort=cohort,
                                       n_candidates=len(group), iqr=quantiles.p75 - quantiles.p25))
    return pd.concat(result).rename_axis("metric").reset_index()


def threshold_summary(data, thresholds):
    return pd.DataFrame(
        {COHORT: cohort, FAMILY: group[FAMILY].iat[0], STATE: group[STATE].iat[0],
         "threshold_T": threshold, "n_candidates": len(group),
         "n_above": int(group[POL].gt(threshold).sum()), "fraction_above": group[POL].gt(threshold).mean()}
        for cohort, group in data.groupby(COHORT, sort=False) for threshold in thresholds
    )


def adaptation_summary(data):
    rows = []
    for family, group in data.groupby(FAMILY, sort=False):
        is_base = group[STATE].isin(BASE_STATES)
        base = group.loc[is_base]
        adapted = group.loc[~is_base]
        assert base[COHORT].nunique() == adapted[COHORT].nunique() == 1
        inverse_volume = [1 / frame[V_FU] for frame in (base, adapted)]
        moments = [frame[MOMENT] for frame in (base, adapted)]
        mean_moment = np.array([series.mean() for series in moments])
        mean_inverse = np.array([series.mean() for series in inverse_volume])
        cov = np.array([(m * w).mean() - m.mean() * w.mean() for m, w in zip(moments, inverse_volume)])
        # Symmetric product decomposition, with a separate within-cohort association term.
        effects = TO_KA_M * np.array([
            (mean_moment[1] - mean_moment[0]) * mean_inverse.mean(),
            (mean_inverse[1] - mean_inverse[0]) * mean_moment.mean(),
            cov[1] - cov[0],
        ])
        delta = adapted[MAG].mean() - base[MAG].mean()
        np.testing.assert_allclose(effects.sum(), delta, atol=1e-10, rtol=1e-10)
        row = {FAMILY: family, "base_n": len(base), "adapted_n": len(adapted),
               "base_mean_M_kA_m": base[MAG].mean(), "adapted_mean_M_kA_m": adapted[MAG].mean(),
               "delta_mean_M_kA_m": delta, "moment_component_kA_m": effects[0],
               "inverse_volume_component_kA_m": effects[1], "covariance_component_kA_m": effects[2],
               "base_mean_inverse_V_fu_A3_inv": mean_inverse[0],
               "adapted_mean_inverse_V_fu_A3_inv": mean_inverse[1]}
        for key in METRICS:
            before, after = base[key].median(), adapted[key].median()
            row.update({f"base_median_{key}": before, f"adapted_median_{key}": after,
                        f"delta_median_{key}": after - before})
        rows.append(row)
    return pd.DataFrame(rows)


def _plot_intervals(ax, rows, scale, linear, ticks):
    for y, row in enumerate(rows.itertuples(index=False)):
        color = GENERATOR_COLORS[row.generator]
        ax.hlines(y, row.p05, row.p95, color=color, lw=1.25)
        ax.hlines(y, row.p25, row.p75, color=color, lw=5)
        ax.scatter(row.median, y, s=29, marker="D", zorder=3, edgecolor=color,
                   facecolor="white" if row.analysis_state in BASE_STATES else color)
    ax.set_xscale(scale, **({"linthresh": linear} if linear else {}))
    if linear:
        ax.axvline(0, color=".55", lw=.75)
    lo, hi = ax.get_xlim()
    visible = [tick for tick in ticks if lo <= tick <= hi]
    ax.set_xticks(visible, [f"{tick:g}" for tick in visible])
    ax.grid(axis="x", alpha=.2)


POLARIZATION_PANEL = (POL, "Predicted magnetic polarization (T)", "symlog", .1, [0, .05, .1, .2, .5, 1, 2, 4])


def plot_summary(summary, output, *, publication_layout=False):
    apply_publication_style()
    fig, axes = plt.subplots(1, 3, figsize=(12, 5.3), sharey=True)
    fig.subplots_adjust(left=.19 if publication_layout else .20, right=.98,
                        bottom=.15, top=.87, wspace=.19 if publication_layout else .18)
    separator = "\n" if publication_layout else "  "
    labels = [f"{r.generator} {state_label(r.analysis_state)}{separator}(n={r.n_candidates:,})"
              for r in summary.loc[summary.metric.eq(MOMENT)].itertuples(index=False)]
    panels = ((MOMENT, "DXMag magnetic moment (μB/f.u.)", "symlog", 1, [0, .5, 1, 2, 4]),
              (V_FU, "Volume per formula unit (Å³/f.u.)", "log", None, [10, 25, 50, 100, 250]),
              POLARIZATION_PANEL)
    for ax, letter, (metric, xlabel, scale, linear, ticks) in zip(axes, "ABC", panels, strict=True):
        rows = summary.loc[summary.metric.eq(metric)].reset_index(drop=True)
        _plot_intervals(ax, rows, scale, linear, ticks)
        ax.set_xlabel(xlabel, labelpad=8 if publication_layout else None)
        ax.set_title(letter, loc="left")
    axes[0].set_yticks(range(len(labels)), labels)
    axes[0].invert_yaxis()
    for ax in axes:
        ax.tick_params(axis="y", length=0)
    prepare_figure_typography(fig)
    if publication_layout:
        for ax in axes:
            ax.tick_params(axis="x", labelsize=12, pad=5)
            ax.tick_params(axis="y", labelsize=12.5, pad=9)
            ax.xaxis.label.set_size(13)
            ax._left_title.set_size(18.5)
    fig.savefig(output / "magnetization_supplement.pdf", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(output / "magnetization_supplement.png", dpi=300)
    plt.close(fig)


def plot_polarization(summary, output, *, output_stem="supp06_magnetic_polarization"):
    """Render the saved polarization panel for the complete structural-QC population."""
    metric, xlabel, scale, linear, ticks = POLARIZATION_PANEL
    rows = summary.loc[summary.metric.eq(metric)].reset_index(drop=True)
    apply_publication_style()
    fig, ax = plt.subplots(figsize=(7, 5.3))
    fig.subplots_adjust(left=.30, right=.97, bottom=.13, top=.91)
    _plot_intervals(ax, rows, scale, linear, ticks)
    ax.axvline(.5, color=".35", ls="--", lw=1, zorder=1.5)
    guide = ax.annotate("J = 0.5 T", (.5, 1), xycoords=ax.get_xaxis_transform(),
                        xytext=(0, 7), textcoords="offset points", ha="center", va="bottom")
    ax.set_yticks(range(len(rows)), [
        f"{r.generator} {state_label(r.analysis_state)}\n(n={r.n_candidates:,})"
        for r in rows.itertuples(index=False)
    ])
    ax.invert_yaxis()
    ax.set_xlabel(xlabel, labelpad=8)
    prepare_figure_typography(fig)
    ax.tick_params(axis="x", labelsize=12, pad=5)
    ax.tick_params(axis="y", labelsize=12.5, pad=9, length=0)
    ax.xaxis.label.set_size(13)
    guide.set_size(12)
    fig.savefig(output / f"{output_stem}.pdf", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(output / f"{output_stem}.png", dpi=450)
    plt.close(fig)


def state_label(state):
    return {"base": "Base", "baseline": "Base", "fine_tuned": "FT", "refined": "Refined"}[state]


def run(release, output):
    data = load_candidates(release)
    order = {family: i for i, family in enumerate(GENERATOR_COLORS)}
    data = data.sort_values([FAMILY, STATE], key=lambda s: s.map(order) if s.name == FAMILY else ~s.isin(BASE_STATES))
    summary = cohort_summary(data)
    thresholds = threshold_summary(data, (.5, 1, 1.5, 2))
    adaptation = adaptation_summary(data)
    extremes = data.loc[data[POL].gt(3) | data[POL].lt(0)].sort_values(POL)
    output.mkdir(parents=True, exist_ok=True)
    for name, table in (("magnetization_candidates", data), ("magnetization_cohort_summary", summary),
                        ("magnetization_thresholds", thresholds), ("magnetization_base_vs_adapted", adaptation),
                        ("magnetization_extremes", extremes),
                        ("magnetization_upper_tail_counts", threshold_summary(data, (3, 5, 10)))):
        table.to_csv(output / f"{name}.csv", index=False, lineterminator="\n")
    plot_summary(summary, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=RELEASE)
    parser.add_argument("--output", type=Path, default=RELEASE / "magnetization_supplement")
    args = parser.parse_args()
    run(args.release, args.output)

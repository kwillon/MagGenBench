"""Screen saved complete Mode B predictions and render the agreed quadrants."""

import numpy as np
import pandas as pd

from plot_final_figure5_polish import B_SCREEN, COHORT, ID, PB, POL, figure5, style
from mvpipeline.thermodynamics.stage4_statistics import RELEASE_SCREENS


SCREENING = {"figure5": RELEASE_SCREENS["primary"], "supp_strict_screening": RELEASE_SCREENS["strict"]}
QUADRANTS = ("I", "II", "III", "IV")


def classify(points, hull_threshold, pol_threshold, strict):
    low = points[B_SCREEN].le(hull_threshold)
    high = points[POL].gt(pol_threshold) if strict else points[POL].ge(pol_threshold)
    return pd.Series(np.select([high & low, high, low], QUADRANTS[:3], default="IV"), index=points.index)


def groups(points):
    yield "overall", "all", points
    for level, col in (("generator", "generator"), ("cohort", COHORT)):
        for key, group in points.groupby(col, sort=False):
            yield level, key, group


def build_screening(release, output):
    points = pd.read_csv(release / "source_tables/figure5_plot_points.csv")
    complete = pd.read_csv(release / "physical_properties_release.csv",
                           usecols=[ID, "mode_b_calculation_status", "generator", COHORT, "formula_unit", "cif_path"])
    assert len(complete) == 12280 and len(points) == 11210 and points[ID].is_unique
    ids = complete.loc[complete.mode_b_calculation_status.eq("ok"), ID]
    assert set(points[ID]) == set(ids)
    np.testing.assert_allclose(points[B_SCREEN], points[PB].clip(lower=0), atol=1e-9, rtol=0)
    denominators = {(level, key): len(g) for level, key, g in groups(complete)}
    comparison, sensitivity, assignments = [], [], points.copy()
    before = classify(points, 50, .5, False)
    style()
    for name, (hull, pol, strict) in SCREENING.items():
        assigned = points.assign(quadrant=classify(points, hull, pol, strict))
        assignments[name + "_quadrant"] = assigned.quadrant
        for level, key, group in groups(assigned):
            base = {"screen": name, "level": level, "group": key, "n_complete": len(group),
                    "n_qc": denominators[level, key]}
            for quad in QUADRANTS:
                mask = group.quadrant.eq(quad)
                comparison.append(dict(base, quadrant=quad, n=int(mask.sum()),
                                       fraction_complete=mask.mean(),
                                       n_visible=int(mask.sum() if strict else (mask & group.shown_in_focus).sum())))
            for maximum in (None, 3, 5, 10):
                for exclude_negative in (False, True):
                    eligible = pd.Series(True, index=group.index) if maximum is None else group[POL].le(maximum)
                    if exclude_negative:
                        eligible &= group[PB].ge(0)
                    n_pass = int((eligible & group.quadrant.eq("I")).sum())
                    sensitivity.append(dict(base, maximum_polarization_T=maximum,
                                            exclude_negative_signed_hull=exclude_negative,
                                            n_eligible=int(eligible.sum()), n_qualified=n_pass,
                                            fraction_complete=n_pass / len(group),
                                            confirmed_fraction_qc=n_pass / base["n_qc"]))
        figure5(output, points, quadrants=(hull, pol), release_labels=True,
                full_screening=strict, name=name)
        if strict:
            accepted = assigned.loc[assigned.quadrant.eq("I")]
            accepted = accepted.merge(complete[[ID, "formula_unit", "cif_path"]], on=ID, validate="one_to_one")
            accepted.to_csv(output / "strict_qualified_candidates.csv", index=False, lineterminator="\n")
    assignments["previous_figure5_quadrant_50meV"] = before
    assignments.to_csv(output / "screening_points.csv", index=False, lineterminator="\n")
    pd.DataFrame(comparison).to_csv(output / "quadrant_counts.csv", index=False, lineterminator="\n")
    summary = pd.DataFrame(sensitivity)
    for col in ("n_qualified", "fraction_complete", "confirmed_fraction_qc"):
        summary[col + "_rank"] = summary.groupby(
            ["screen", "level", "maximum_polarization_T", "exclude_negative_signed_hull"], dropna=False
        )[col].rank(method="min", ascending=False).astype(int)
    summary.to_csv(output / "screening_sensitivity.csv", index=False, lineterminator="\n")

"""Derive a Figure 4 diagnostic preview from saved MP-only scores and release QC."""

from __future__ import annotations

import argparse
from pathlib import Path
from runpy import run_path

import numpy as np
import pandas as pd

from build_release_figure3 import CO12, MANIFEST, RELEASE
from plot_figure4_publication import ORDER, combined_figure, read_selected_statistics


ARCHIVE = Path("reproduced/fig04_mp_only_smact402")
DATA = Path("tables/figure_sources/figure4")
COHORT = "crystalformer_finetuned"
CONTRAST = "magnetic_reference_vs_NM_contrast"


def render_unified(output, selected, before, after):
    """Use the same archived statistics for every cohort in panels A–C."""
    output.mkdir(parents=True, exist_ok=True)
    statistics = output / "figure4_unified_statistics.csv"
    after.to_csv(statistics, lineterminator="\n")
    comparison = pd.concat({
        "historical_artwork": selected,
        "archived_before": before,
        "archived_after": after,
        "after_minus_before": after - before,
        "after_minus_artwork": after - selected,
    }, names=["population"])
    comparison.to_csv(output / "figure4_all_cohorts_comparison.csv", lineterminator="\n")
    combined_figure(output, preview_statistics=statistics)


def run(root, *, unified=False):
    manifest = pd.read_csv(root / MANIFEST)
    rejected = manifest.loc[manifest.release_qc_status.eq("rejected")]
    if rejected.structure_id.tolist() != [CO12]:
        raise ValueError("Unexpected changed release identities")
    digest = rejected.cif_sha256.item()
    source = root / ARCHIVE
    identities = pd.read_csv(source / "input_manifest.csv", low_memory=False)
    matched = identities.loc[identities.sha256.eq(digest)]
    if len(matched) != 1 or matched.dataset.item() != COHORT:
        raise ValueError("Missing or ambiguous Figure 4 input identity")
    identity = matched.structure_id.item()
    dft = pd.read_csv(root / "tables/figure_sources/DFT_figure4D_updated.csv")
    if len(dft) != 324 or (dft.cif_sha256.eq(digest) | dft.structure_id.isin([identity, CO12])).any():
        raise ValueError("Figure 4D identity proof failed")

    plot = run_path(str(root / "filter/scripts/plot_mp_only_publication.py"))
    archive = source / "results/mp_only"
    summary, scores, _ = plot["read_data"](archive / "generator_summary.csv",
                                           archive / "generator_scores.csv", False)
    input_counts = identities.groupby("dataset").size().reindex(ORDER)
    assert input_counts.eq(2000).all()
    archived_ids = identities.set_index(["dataset", "structure_id"]).sha256
    scored_ids = scores.set_index(["dataset", "structure_id"]).sha256
    assert archived_ids.index.is_unique and scored_ids.index.is_unique
    pd.testing.assert_series_equal(archived_ids.reindex(scored_ids.index), scored_ids)
    assert scores[CONTRAST].map(np.isfinite).all() and len(scores) == 18485
    row = scores.sha256.eq(digest)
    if row.sum() != 1 or scores.loc[row, "structure_id"].item() != identity:
        raise ValueError("Archived Figure 4 score does not match its input identity")
    def stats(summary, scores):
        return plot["statistics"](summary, scores, list(ORDER), replicates=1000, seed=42).set_index("dataset")

    before = stats(summary, scores)
    frozen = pd.read_csv(root / DATA / "figure_statistics.csv").set_index("dataset").loc[list(ORDER)]
    np.testing.assert_allclose(before[frozen.columns], frozen, atol=1e-10, rtol=0)
    filtered = scores.loc[~row]
    affected = filtered.loc[filtered.dataset.eq(COHORT)]
    positive = affected[CONTRAST].gt(0)
    values = {
        "n_input": len(affected), "n_scored": len(affected), "magnetic_like": int(positive.sum()),
        "NM_like": int((~positive).sum()), "fraction_magnetic_like": float(positive.mean()),
        "median_contrast": affected[CONTRAST].median(),
        "median_distance_to_magnetic_references": affected.nearest_magnetic_reference_distance.median(),
        "n_unique_reduced_formulas": affected.formula_reduced.nunique(),
    }
    corrected = summary.copy().set_index("dataset")
    for key, value in values.items():
        corrected.loc[COHORT, key] = value
    after = stats(corrected.reset_index(), filtered)
    pd.testing.assert_frame_equal(after.drop(COHORT), before.drop(COHORT))
    selected = read_selected_statistics(root / DATA)
    if unified:
        assert len(filtered) == 18484
        render_unified(root / RELEASE / "figure4_unified_archive", selected, before, after)
        return
    preview = selected.copy()
    preview.loc[COHORT] = after.loc[COHORT]

    output = root / RELEASE
    tables = output / "source_tables"
    tables.mkdir(parents=True, exist_ok=True)
    pd.concat({"archived_before": before, "corrected_after": after}, names=["population"]).to_csv(
        tables / "figure4_archive_before_after.csv", lineterminator="\n",
    )
    comparison = pd.DataFrame({
        "selected_artwork": selected.loc[COHORT], "archived_before": before.loc[COHORT],
        "corrected_after": after.loc[COHORT], "single_removal_delta": after.loc[COHORT] - before.loc[COHORT],
    })
    comparison.to_csv(tables / "figure4_crystalformer_ft_release_deltas.csv", index_label="metric", lineterminator="\n")
    scores.loc[row, ["dataset", "structure_id", "sha256", "formula_reduced", CONTRAST,
                     "nearest_magnetic_reference_branch", "nearest_magnetic_reference_distance"]].to_csv(
        tables / "figure4_excluded_score_identity.csv", index=False, lineterminator="\n",
    )
    preview_path = tables / "figure4_release_preview_statistics.csv"
    preview.to_csv(preview_path, lineterminator="\n")
    combined_figure(output / "figure4_archive_score_preview", preview_statistics=preview_path)
    (output / "figure4_release_boundary.md").write_text(
        f"# Figure 4 archive-score diagnostic\n\n"
        f"The historical Figure 4 MP-only generator population starts from 20,000 generated candidates, "
        f"with 2,000 inputs per cohort before that analysis's own parser. The preview excludes the single "
        f"periodic-QC reject `{CO12}` by its original CIF SHA-256 `{digest}`. The Figure 4 scoring alias "
        f"is `{identity}`. This preview keeps the Figure 4 population design and is separate from the "
        f"12,280-member release QC cohort.\n\n"
        f"CrystalFormer FT magnetic-like candidates change from {before.loc[COHORT, 'magnetic_like']:.0f}/2,000 "
        f"to {after.loc[COHORT, 'magnetic_like']:.0f}/1,999. This record was FiM-like. Panels A–C use corrected "
        f"archive-score statistics for this cohort, and other cohorts retain their selected artwork values. "
        f"Panel D retains the four Base cohort summaries, derived from 324 archived DFT candidates. "
        f"Both the rejected CIF hash and its IDs are absent from the DFT file. No score or DFT calculation was rerun.\n\n"
        f"The selected CrystalFormer FT upper contrast quantiles already differ from the restored score table. "
        f"Its original interval endpoints agree with the restored bootstrap within the PDF drawing precision, "
        f"but the original artwork's CI draws and row scores were unavailable. An exact one-row update of its upper "
        f"contrast quantiles remains unverified. "
        f"The diagnostic uses the verified archived score analysis with 1,000 formula-cluster bootstrap "
        f"replicates, base seed 42 plus cohort index, and linear empirical quantiles. The source CSV lists "
        f"the selected artwork values, the archived before/after values and their one-row deltas. "
        f"The preview is for author review.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--unified", action="store_true",
                        help="Preview all ten cohorts from the same saved scoring protocol")
    args = parser.parse_args()
    run(args.repo_root.resolve(), unified=args.unified)

"""Build a corrected Figure 3 preview from archived descriptors and release QC."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from mvpipeline.analysis.manuscript_figure3_v2 import (
    ANALYSIS_V2_MAGNETIC_INPUT,
    QC_INPUTS,
    STANDARDIZED_INPUT,
    build_figure3_audit,
    load_figure3_inputs,
    save_manuscript_figure3,
)


RELEASE = Path("reproduced/physical_evaluation/publication_release")
MANIFEST = RELEASE / "corrected_population_manifest.csv"
CO12 = "crystalformer_ft__cf_repr_ft_v1__s12__000066"


def run(root):
    descriptors = root / "tables/figure_sources"
    cohorts = ("crystalformer_finetuned", "crystallm_finetuned")
    qc_sources = {key: root / path for key, path in QC_INPUTS.items()}
    for cohort in cohorts:
        qc_sources[cohort] = root / f"tables/03_features/phase5b_{cohort}_with_classes.csv"
    historical, before, missing = load_figure3_inputs(
        root / ANALYSIS_V2_MAGNETIC_INPUT,
        qc_inputs=qc_sources,
        descriptor_inputs={cohort: descriptors / f"{cohort}_descriptors.csv" for cohort in cohorts},
        standardized_input=root / STANDARDIZED_INPUT,
    )
    if missing or before.descriptor_missing_records.ne(0).any():
        raise RuntimeError(f"Incomplete historical Figure 3 data: {missing}")
    manifest = pd.read_csv(root / MANIFEST)
    keys = ["analysis_cohort", "sample_uid"]
    if set(manifest.historical_qc_status) != {"validated"}:
        raise ValueError("Manifest is not the historical QC population")
    matched = historical.merge(manifest[[*keys, "release_qc_status"]], on=keys, how="outer",
                               validate="one_to_one", indicator=True)
    if not matched._merge.eq("both").all() or not matched.release_qc_status.isin(["validated", "rejected"]).all():
        raise ValueError("Figure 3 and release manifest identities disagree")
    rejected = matched.loc[matched.release_qc_status.eq("rejected"), "sample_uid"].tolist()
    if rejected != [CO12]:
        raise ValueError(f"Unexpected rejected identities: {rejected}")

    corrected = historical.loc[~historical.sample_uid.isin(rejected)].copy()
    after = build_figure3_audit(corrected, corrected.analysis_cohort.value_counts().to_dict())
    if len(corrected) != 12280 or after.loc["crystalformer_finetuned", "qc_count"] != 1379:
        raise ValueError("Unexpected release Figure 3 population")
    metric_columns = before.select_dtypes(include="number").columns
    for column in ("qc_source", "qc_identity_mapping", "descriptor_source"):
        after[column] = before[column].str.replace(str(root), "", regex=False).str.lstrip("/\\").str.replace("\\", "/", regex=False)
    after["release_qc_manifest"] = MANIFEST.as_posix()
    preview = root / RELEASE
    sources = preview / "source_tables"
    sources.mkdir(parents=True, exist_ok=True)
    corrected["descriptor_source"] = corrected["descriptor_source"].map(lambda path: Path(path).relative_to(root).as_posix())
    corrected.to_csv(sources / "figure3_release_plot_inputs.csv", index=False, lineterminator="\n")
    after.to_csv(sources / "figure3_release_availability.csv", lineterminator="\n")
    pd.concat({"historical": before[metric_columns], "release": after[metric_columns]},
              names=["population"]).to_csv(sources / "figure3_qc_before_after.csv", lineterminator="\n")
    paths = save_manuscript_figure3(corrected, output_dir=preview, audit=after)
    import pymupdf

    with pymupdf.open(paths.pdf) as release_pdf, pymupdf.open(root / "paper/figures/fig03_magnetic_domain.pdf") as selected_pdf:
        page, = release_pdf
        if page.rect != selected_pdf[0].rect or any("Ebrima" not in font[3] for font in page.get_fonts()):
            raise ValueError("Figure 3 release canvas or typography differs from selected artwork")
        text = page.get_text()
        if "n+=1290" not in text or "n=1309" not in text:
            raise ValueError("Figure 3 PDF is missing the corrected CrystalFormer FT counts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    run(parser.parse_args().repo_root.resolve())

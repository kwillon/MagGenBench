import argparse
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from mvpipeline.analysis.typography import apply_ebrima_typography, prepare_figure_typography

from mvpipeline.analysis.projections_v2 import (
    COMPOSITION_SYMMETRY_PCA_FEATURES,
    MAGNETIC_GEOMETRY_PCA_FEATURES,
)

parser = argparse.ArgumentParser(description="Draw the ten-cohort descriptor-space PCA figure")
parser.add_argument("--output-dir", type=Path)
parser.add_argument("--release-qc-manifest", type=Path)
parser.add_argument("--frozen-preview", type=Path, help="Render saved release scores and centroids")
args = parser.parse_args()
ROOT = args.output_dir or (
    args.release_qc_manifest.parent / "supplementary_1_preview" if args.release_qc_manifest
    else Path("reproduced/pca_publication")
)
ROOT.mkdir(parents=True, exist_ok=True)

OLD = Path("tables/10_analysis_v2_magnetic/analysis_v2_magnetic.csv")
FT_ROOT = Path("tables/figure_sources")

ORDER = [
    "mattergen_baseline", "mattergen_finetuned",
    "concdvae_baseline", "concdvae_finetuned",
    "crystalformer_baseline", "crystalformer_finetuned",
    "crystallm_baseline", "crystallm_finetuned",
    "crysjepa_base", "crysjepa_refined",
]
LABELS = [
    "MatterGen Base", "MatterGen FT",
    "Con-CDVAE Base", "Con-CDVAE FT",
    "CrystalFormer Base", "CrystalFormer FT",
    "CrystaLLM Base", "CrystaLLM FT",
    "Crys-JEPA Base", "Crys-JEPA Refined",
]
PAIRS = [
    ("mattergen_baseline", "mattergen_finetuned", "MatterGen"),
    ("concdvae_baseline", "concdvae_finetuned", "Con-CDVAE"),
    ("crystalformer_baseline", "crystalformer_finetuned", "CrystalFormer"),
    ("crystallm_baseline", "crystallm_finetuned", "CrystaLLM"),
    ("crysjepa_base", "crysjepa_refined", "Crys-JEPA"),
]

FEATURES = list(dict.fromkeys(
    COMPOSITION_SYMMETRY_PCA_FEATURES +
    MAGNETIC_GEOMETRY_PCA_FEATURES
))
KEEP = ["analysis_cohort", "sample_uid"] + FEATURES

def render_descriptor_figure(results, centroids, output, metadata, *, publication_layout=False):
    colors = dict(zip(ORDER, plt.get_cmap("tab10").colors))

    fig = plt.figure(figsize=(16, 12.25 if publication_layout else 11), layout="constrained")
    if publication_layout:
        apply_ebrima_typography()
        fig.get_layout_engine().set(w_pad=.13, h_pad=.12, hspace=.045)
        gs = fig.add_gridspec(4, 10, height_ratios=[.16, 1.2, .85, .85])
        legend_ax = fig.add_subplot(gs[0, :])
        legend_ax.axis("off")
    else:
        gs = fig.add_gridspec(3, 10, height_ratios=[1.2, .85, .85])
    first_row = int(publication_layout)

    for position, (name, title) in enumerate((
        ("composition", "Composition and symmetry"),
        ("magnetic_geometry", "Magnetic-sublattice geometry"),
    )):
        ax = fig.add_subplot(gs[first_row, position*5:(position+1)*5])
        scores, ratios = results[name]
        for cohort, label in zip(ORDER, LABELS):
            points = scores[scores.analysis_cohort == cohort]
            ax.scatter(
                points.PC1, points.PC2,
                s=2, alpha=0.24,
                color=colors[cohort], label=label,
                rasterized=True,
            )
        ax.set_title(title)
        ax.set_xlabel(f"PC1 ({ratios[0]*100:.1f}%)")
        ax.set_ylabel(f"PC2 ({ratios[1]*100:.1f}%)")
        if position == 0:
            if publication_layout:
                handles, labels = ax.get_legend_handles_labels()
                fig.axes[0].legend(handles, labels, fontsize=12.8, ncol=5, loc="center",
                                   markerscale=3, frameon=False, handletextpad=.45,
                                   columnspacing=1.35)
            else:
                ax.legend(fontsize=7, ncol=2, loc="best", markerscale=3)

    scores = results["composition"][0]

    for i, (base, adapted, title) in enumerate(PAIRS):
        row = first_row + 1 + (i // 3)
        col = (i % 3) * 3
        if i == 4:
            col = 3
        ax = fig.add_subplot(gs[row, col:col+3])
        ax.scatter(
            scores.PC1, scores.PC2, s=0.6,
            alpha=0.025, color="gray", rasterized=True,
        )
        p = centroids.loc[base]
        q = centroids.loc[adapted]
        ax.scatter([p.PC1, q.PC1], [p.PC2, q.PC2],
                   c=[colors[base], colors[adapted]], s=55, zorder=3)
        ax.annotate(
            "", xy=(q.PC1, q.PC2), xytext=(p.PC1, p.PC2),
            arrowprops=dict(arrowstyle="->", lw=1.7, color="black"),
        )
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("PC1")
        ax.set_ylabel("PC2")
        if publication_layout:
            ax.set_xticks(np.arange(-4, 9, 2))

    if publication_layout:
        for ax in fig.axes[1:]:
            ax.tick_params(labelsize=12, pad=5)
            ax.xaxis.label.set_size(14)
            ax.yaxis.label.set_size(14)
            ax.title.set_size(16.5)
        fig.suptitle("Descriptor space PCA and cohort centroid shifts", fontsize=18)
    else:
        fig.suptitle("Descriptor-space PCA and cohort-centroid shifts", fontsize=15)
        prepare_figure_typography(fig)
    fig.savefig(output, dpi=450 if publication_layout else 180,
                bbox_inches=None if publication_layout else "tight", metadata=metadata)
    if not publication_layout:
        fig.savefig(output.with_suffix(".png"), dpi=180, bbox_inches="tight")
    plt.close(fig)

if args.frozen_preview:
    files = args.frozen_preview
    audit = json.loads((files / "pca_audit.json").read_text(encoding="utf-8"))
    results = {name: (pd.read_csv(files / f"{name}_scores.csv"), value["explained_variance_ratio"])
               for name, value in audit["spaces"].items()}
    centroids = pd.read_csv(files / "composition_centroids.csv", index_col="analysis_cohort")
    render_descriptor_figure(results, centroids, ROOT / "supp01_descriptor_space_ten_sets_preview.pdf",
                             {"CreationDate": None, "ModDate": None}, publication_layout=True)
    raise SystemExit(0)

frames = [pd.read_csv(OLD, usecols=lambda x: x in KEEP)]

for name in ("crystalformer_finetuned", "crystallm_finetuned"):
    path = FT_ROOT / f"{name}_descriptors.csv"
    frames.append(pd.read_csv(path, usecols=lambda x: x in KEEP))

df = pd.concat(frames, ignore_index=True)
assert len(df) == 12281, len(df)
assert set(df.analysis_cohort) == set(ORDER)
assert not df.duplicated(["analysis_cohort", "sample_uid"]).any()
historical = df
rejected = []
if args.release_qc_manifest:
    manifest = pd.read_csv(args.release_qc_manifest)
    keys = ["analysis_cohort", "sample_uid"]
    merged = df[keys].merge(manifest[[*keys, "historical_qc_status", "release_qc_status"]], on=keys,
                           how="outer", validate="one_to_one", indicator=True)
    if (not merged._merge.eq("both").all() or not merged.historical_qc_status.eq("validated").all()
            or not merged.release_qc_status.isin(["validated", "rejected"]).all()):
        raise ValueError("Supplementary 1 inputs differ from the historical release QC identities")
    rejected = merged.loc[merged.release_qc_status.eq("rejected"), "sample_uid"].tolist()
    if rejected != ["crystalformer_ft__cf_repr_ft_v1__s12__000066"]:
        raise ValueError(f"Unexpected release exclusions: {rejected}")
    df = df.loc[~df.sample_uid.isin(rejected)].copy()

counts = df.groupby("analysis_cohort").size()
print("=== INPUT COUNTS ===")
print(counts.reindex(ORDER).to_string())

results = {}
report = {"input_rows": len(df), "spaces": {}}
if args.release_qc_manifest:
    report.update(historical_input_rows=len(historical), excluded_release_ids=rejected,
                  release_qc_manifest=args.release_qc_manifest.as_posix())

for name, feature_names in (
    ("composition", COMPOSITION_SYMMETRY_PCA_FEATURES),
    ("magnetic_geometry", MAGNETIC_GEOMETRY_PCA_FEATURES),
):
    columns = list(feature_names)
    values = df[columns].apply(pd.to_numeric, errors="coerce")
    valid = np.isfinite(values.to_numpy(dtype=float)).all(axis=1)

    included = df.loc[valid, ["analysis_cohort", "sample_uid"]].copy()
    X = values.loc[valid].to_numpy(dtype=float)

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    if not np.isfinite(X_scaled).all():
        raise RuntimeError(f"{name}: invalid scaled values")

    pca = PCA(n_components=2, svd_solver="full")
    xy = pca.fit_transform(X_scaled)

    included["PC1"] = xy[:, 0]
    included["PC2"] = xy[:, 1]

    if set(included.analysis_cohort) != set(ORDER):
        raise RuntimeError(f"{name}: a cohort has no eligible rows")

    loadings = pd.DataFrame(
        pca.components_.T,
        index=columns,
        columns=["PC1", "PC2"],
    )

    included.to_csv(ROOT / f"{name}_scores.csv", index=False)
    loadings.to_csv(ROOT / f"{name}_loadings.csv")

    excluded = int((~valid).sum())
    report["spaces"][name] = {
        "included": int(valid.sum()),
        "excluded": excluded,
        "explained_variance_ratio": [
            float(x) for x in pca.explained_variance_ratio_
        ],
        "cohort_counts": {
            key: int(value)
            for key, value in included.groupby("analysis_cohort").size().items()
        },
    }
    if args.release_qc_manifest:
        old_values = historical[columns].apply(pd.to_numeric, errors="coerce")
        old_valid = np.isfinite(old_values.to_numpy(dtype=float)).all(axis=1)
        old_scaled = StandardScaler().fit_transform(old_values.loc[old_valid].to_numpy(dtype=float))
        old_pca = PCA(n_components=2, svd_solver="full").fit(old_scaled)
        historical_counts = historical.loc[old_valid].groupby("analysis_cohort").size()
        released_counts = included.groupby("analysis_cohort").size()
        if (historical_counts - released_counts).to_dict() != {key: int(key == "crystalformer_finetuned") for key in ORDER}:
            raise ValueError(f"{name}: the archived and release PCA inputs must differ by exactly one finite CrystalFormer FT row")
        report["spaces"][name].update(
            historical_included=int(old_valid.sum()),
            historical_explained_variance_ratio=old_pca.explained_variance_ratio_.tolist(),
            historical_cohort_counts=historical_counts.to_dict(),
        )
    results[name] = (included, loadings, pca)

    print(f"\n{name}: included={valid.sum()}, excluded={excluded}")
    print("Explained variance:", pca.explained_variance_ratio_)

scores = results["composition"][0]
centroids = scores.groupby("analysis_cohort")[["PC1", "PC2"]].mean()
if args.release_qc_manifest:
    centroids.to_csv(ROOT / "composition_centroids.csv", lineterminator="\n")
basename = "supp01_descriptor_space_ten_sets_preview" if args.release_qc_manifest else "supp02_descriptor_space"
pdf_metadata = {"CreationDate": None, "ModDate": None} if args.release_qc_manifest else None
render_descriptor_figure({name: (scores, pca.explained_variance_ratio_)
                          for name, (scores, _, pca) in results.items()},
                         centroids, ROOT / f"{basename}.pdf", pdf_metadata)

fig, axes = plt.subplots(2, 2, figsize=(14, 11), layout="constrained")
for row, (name, title) in enumerate((
    ("composition", "Composition and symmetry"),
    ("magnetic_geometry", "Magnetic-sublattice geometry"),
)):
    _, loadings, _ = results[name]
    for col, pc in enumerate(("PC1", "PC2")):
        ax = axes[row, col]
        series = loadings[pc]
        top = series.reindex(series.abs().nlargest(8).index).sort_values()
        ax.barh(top.index, top.values)
        ax.axvline(0, lw=0.8, color="gray")
        ax.set_title(f"{title}: {pc}")
        ax.set_xlabel("PCA component coefficient")
        ax.tick_params(axis="y", labelsize=8)

prepare_figure_typography(fig)
fig.savefig(ROOT / "supp01_pca_loadings.pdf", bbox_inches="tight", metadata=pdf_metadata)
fig.savefig(ROOT / "supp01_pca_loadings.png", dpi=180, bbox_inches="tight")
plt.close(fig)

if args.release_qc_manifest:
    import pymupdf

    selected_path = Path("paper/supporting_information/supp01_descriptor_space_ten_sets.pdf")
    with pymupdf.open(selected_path) as selected, pymupdf.open(ROOT / f"{basename}.pdf") as preview:
        selected_page, = selected
        preview_page, = preview
        for page, variance in ((selected_page, "historical_explained_variance_ratio"),
                               (preview_page, "explained_variance_ratio")):
            text = page.get_text()
            for space in report["spaces"].values():
                for i, fraction in enumerate(space[variance], start=1):
                    if f"PC{i} ({100 * fraction:.1f}%)" not in text:
                        raise ValueError(f"Supplementary 1 PDF PCA labels disagree with {variance}")
        fonts = sorted({font[3].split("+")[-1] for font in preview_page.get_fonts()})
        if not fonts or any("Ebrima" not in name or "Bold" in name for name in fonts):
            raise ValueError(f"Unexpected embedded fonts in Supplementary 1 preview: {fonts}")
        if not np.allclose(tuple(preview_page.rect), tuple(selected_page.rect), rtol=0, atol=1):
            raise ValueError("Supplementary 1 preview deviates from the selected page size")
        report["pdf_verification"] = {
            "selected_artwork_historical_axis_labels_verified": True,
            "preview_axis_labels_verified": True,
            "embedded_fonts": fonts,
            "preview_page_points": [preview_page.rect.width, preview_page.rect.height],
        }
        proofs = args.release_qc_manifest.parent / "quality_review"
        proofs.mkdir(exist_ok=True)
        preview_page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25), alpha=False).save(
            proofs / f"{basename}_proof.png"
        )

(ROOT / "pca_audit.json").write_text(
    json.dumps(report, indent=2), encoding="utf-8"
)
print("\nPCA OUTPUTS:")
for p in sorted(ROOT.glob("*")):
    print(p)
print("PCA GENERATION: PASSED")

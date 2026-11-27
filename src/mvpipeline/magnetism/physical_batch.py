"""Build a separate physical-magnetization table from the enrichment snapshot."""

from __future__ import annotations

import argparse
import warnings
from collections import Counter
from dataclasses import asdict, fields
from pathlib import Path, PurePosixPath

from mvpipeline.enrichment.standardized import STANDARDIZED_MASTER_PATH, read_csv, sha256_file
from mvpipeline.io.stage_tables import write_stage_csv_atomic
from mvpipeline.magnetism.physical import Magnetization, calculate_magnetization

OUTPUT_DIR = Path("reproduced/physical_evaluation")
OUTPUT_NAME = "predicted_magnetization.csv"
IDENTITY_FIELDS = ("structure_id", "sample_uid", "analysis_cohort", "analysis_family", "analysis_state")
PREDICTION_FIELDS = (
    "magnetism_status",
    "magnetism_model_name",
    "magnetism_predicted_moment_value",
    "magnetism_moment_unit",
    "magnetism_moment_normalization",
)
OUTPUT_FIELDS = (
    *IDENTITY_FIELDS, *PREDICTION_FIELDS, "cif_path", "cif_sha256", "geometry",
    "chemical_system", "cell_composition", "cif_warning_count",
    "calculation_status", "error_message", *(field.name for field in fields(Magnetization)),
)


def retained_rows(path: Path) -> list[dict[str, str]]:
    """Keep QC-validated rows and reject ambiguous join keys before calculation."""
    _, rows = read_csv(path)
    retained = [row for row in rows if row["status"] == "validated"]
    seen = set()
    for row in retained:
        key = row["structure_id"]
        if not key or key != row["sample_uid"] or key in seen:
            raise ValueError(f"{path}: missing, conflicting or duplicate structure ID {key!r}")
        seen.add(key)
    if not retained:
        raise ValueError(f"{path}: no QC-validated rows")
    return retained


def sample_cif_path(stored_path: str) -> Path:
    """Map archived server paths by their exact samples/ suffix."""
    if not stored_path:
        raise ValueError("CIF path is missing")
    path = PurePosixPath(stored_path.replace("\\", "/"))
    if "samples" not in path.parts or ".." in path.parts or path.suffix.lower() != ".cif":
        raise ValueError(f"Invalid sample CIF path {stored_path!r}")
    return Path(*path.parts[path.parts.index("samples"):])


def evaluate_row(row: dict[str, str], root: Path) -> dict:
    from mvpipeline.pipeline.enrichment_annotations import default_structure_loader

    record = {key: row[key] for key in (*IDENTITY_FIELDS, *PREDICTION_FIELDS)}
    record["geometry"] = "as_generated_cif"
    try:
        relative_path = sample_cif_path(row["cif_path"])
        record["cif_path"] = relative_path.as_posix()
        cif = root / relative_path
        if not cif.resolve().is_relative_to((root / "samples").resolve()):
            raise ValueError(f"CIF is outside the local sample tree: {relative_path}")
        record["cif_sha256"] = sha256_file(cif)
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            structure = default_structure_loader(str(cif))
        record["cif_warning_count"] = len(captured)
        composition = structure.composition.element_composition
        record["chemical_system"] = composition.chemical_system
        record["cell_composition"] = composition.formula
    except Exception as exc:
        return dict(record, calculation_status="cif_error", error_message=f"{type(exc).__name__}: {exc}")

    if row["magnetism_status"] != "ok":
        return dict(
            record, calculation_status="prediction_unavailable",
            error_message=row.get("magnetism_error_message") or f"DXMag status {row['magnetism_status']!r}",
        )
    if (row["magnetism_moment_unit"], row["magnetism_moment_normalization"]) != ("muB", "per_formula_unit"):
        return dict(record, calculation_status="unsupported_normalization", error_message="Expected muB per formula unit")
    try:
        metrics = calculate_magnetization(structure, row["magnetism_predicted_moment_value"])
    except ValueError as exc:
        return dict(record, calculation_status="calculation_error", error_message=str(exc))
    return dict(record, calculation_status="ok", **asdict(metrics))


def run_magnetization(root: Path, output: Path) -> Counter[str]:
    # A missing optional dependency is a run-level error, not a bad candidate.
    from pymatgen.core import Structure  # noqa: F401

    records = [evaluate_row(row, root) for row in retained_rows(root / STANDARDIZED_MASTER_PATH)]
    write_stage_csv_atomic(output, records, OUTPUT_FIELDS)
    return Counter(record["calculation_status"] for record in records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    args = parser.parse_args()
    output = args.repo_root / OUTPUT_DIR / OUTPUT_NAME
    counts = run_magnetization(args.repo_root, output)
    print(f"{output}: {sum(counts.values())} QC structures, {dict(sorted(counts.items()))}")


if __name__ == "__main__":
    main()

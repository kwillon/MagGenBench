"""Inspect exact elemental Yb in pinned MP materials and thermo partitions."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import unquote

from mvpipeline.enrichment.standardized import read_csv
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR, OUTPUT_NAME

from .download import write_json
from .full_snapshot import STAGE_DIR, VERSION, delta_active_files

BUCKET = "materialsproject-build"


def fetch_evidence(output):
    import pyarrow.compute as pc
    import pyarrow.fs as fs
    import pyarrow.parquet as pq

    s3 = fs.S3FileSystem(anonymous=True, region=fs.resolve_s3_region(BUCKET), request_timeout=25)
    logs = [path.read_bytes() for path in sorted((output / "thermo_delta_log").glob("*.json"))]
    active = delta_active_files(logs)
    partition = VERSION.replace(".", "-")
    sources = [
        (info.path, "materials") for info in s3.get_file_info(fs.FileSelector(
            f"{BUCKET}/collections/materials/version={partition}"
        )) if info.path.endswith(".parquet")
    ]
    sources.extend((f"{BUCKET}/collections/thermo/{unquote(path)}", info["partitionValues"]["thermo_type"])
                   for path, info in active.items() if info["partitionValues"]["version"] == partition)
    result = {}
    for path, thermo_type in sources:
        pqfile = pq.ParquetFile(path, filesystem=s3)
        columns = [col for col in ("chemsys", "material_id", "deprecated", "deprecation_reasons")
                   if col in pqfile.schema_arrow.names]
        matches = []
        for batch in pqfile.iter_batches(batch_size=4096, columns=columns):
            matches.extend(batch.filter(pc.equal(batch.column("chemsys"), "Yb")).to_pylist(
                maps_as_pydicts="strict"
            ))
        result[path] = {"collection_or_thermo_type": thermo_type, "scanned_rows": pqfile.metadata.num_rows,
                        "exact_yb_matches": matches}
    write_json(output / "yb_bulk_diagnostic_evidence.json", result)
    return result


def report(root, *, offline=False):
    output = root / STAGE_DIR
    evidence_path = output / "yb_bulk_diagnostic_evidence.json"
    evidence = json.loads(evidence_path.read_bytes()) if offline or evidence_path.exists() else fetch_evidence(output)
    inventory = {row["chemical_system"]: row for row in read_csv(output / "full_reference_inventory.csv")[1]}
    yb = inventory["Yb"]
    affected = [row for row in read_csv(root / OUTPUT_DIR / OUTPUT_NAME)[1] if "Yb" in row["chemical_system"].split("-")]
    material_matches = [row for info in evidence.values() if info["collection_or_thermo_type"] == "materials"
                        for row in info["exact_yb_matches"]]
    lines = [
        "# Elemental Yb diagnostic", "",
        f"Pinned Materials Project release {VERSION}. The filter is exact chemsys = Yb. "
        "It excludes Yb-bearing binaries and higher systems.", "",
        "| Official source | Scanned documents | Exact Yb documents |",
        "| --- | ---: | ---: |",
        *(f"| {info['collection_or_thermo_type']} | {info['scanned_rows']:,} | {len(info['exact_yb_matches'])} |"
          for info in evidence.values()),
        "",
        "| MP materials ID | Deprecated | Recorded reasons |",
        "| --- | --- | --- |",
        *(f"| {row['material_id']} | {row['deprecated']} | {row.get('deprecation_reasons') or ''} |"
          for row in material_matches),
        "",
        f"The compatible inventory gives status {yb['reference_status']} and {yb['reference_entries']} "
        "entries. The earlier authenticated exact-Yb REST requests returned HTTP 200 and zero documents "
        "for GGA_GGA+U and R2SCAN. The pinned partition was scanned completely, independent of REST "
        "pagination. Structures in the materials collection establish structural availability only. "
        "The public records do not establish which upstream thermo eligibility rule excluded the active entries.",
        "",
        f"{len(affected):,} QC candidates contain Yb. For an otherwise supported row carrying a candidate "
        "energy, the full evaluator retains missing_elemental_reference when its chosen pool lacks Yb. "
        "The proposal leaves such energies absent pending a separately versioned compatible reference source.",
        "",
    ]
    (output / "elemental_yb_diagnostic.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    report(Path("."), offline=args.offline)

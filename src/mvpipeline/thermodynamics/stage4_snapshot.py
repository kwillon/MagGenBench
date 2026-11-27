"""Verify the frozen reference partition without rewriting Stage 3."""

import hashlib
import json

from mvpipeline.enrichment.standardized import sha256_file

from .download import write_json
from .full_snapshot import (BULK_NAME, DELTA_REVISION, FULL_CACHE, OBJECT_SHA256, PROVENANCE,
                            STAGE_DIR, VERSION, json_entry_rows, verify_delta_logs)
from .references import ReferenceCache, THERMO_TYPE, json_bytes


def verify_snapshot(root, output):
    source = root / STAGE_DIR
    manifest = json.loads((source / PROVENANCE).read_bytes())
    if (manifest["database_version"], manifest["thermo_type"], manifest["delta_revision"]) != (
        VERSION, THERMO_TYPE, DELTA_REVISION
    ):
        raise ValueError("Unexpected MP snapshot protocol")
    logs = sorted((source / "thermo_delta_log").glob("*.json"))
    if {path.name: sha256_file(path) for path in logs} != manifest["delta_log_sha256"]:
        raise ValueError("Delta log digest mismatch")
    verify_delta_logs([path.read_bytes() for path in logs])
    if sha256_file(source / BULK_NAME) != OBJECT_SHA256 or manifest["object_sha256"] != OBJECT_SHA256:
        raise ValueError("Bulk Parquet digest mismatch")
    if sha256_file(source / "full_reference_structure_index.csv") != manifest["reference_structure_index_sha256"]:
        raise ValueError("Geometry index digest mismatch")
    db = ReferenceCache(source / FULL_CACHE, read_only=True)
    digest = hashlib.sha256()
    count = 0
    try:
        completed = len(db.completed(VERSION))
        for _, _, _, entry in json_entry_rows(db.db):
            digest.update(json_bytes(entry))
            count += 1
    finally:
        db.close()
    if (digest.hexdigest(), count, completed) != (
        manifest["snapshot_payload_sha256"], manifest["snapshot_entries"], manifest["completed_systems"],
    ):
        raise ValueError("SQLite reference snapshot differs from the manifest")
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "reference_snapshot_verification.json", {
        "database_version": VERSION, "thermo_type": THERMO_TYPE, "object_sha256": OBJECT_SHA256,
        "snapshot_payload_sha256": digest.hexdigest(), "completed_systems": completed, "snapshot_entries": count,
    })
    return manifest

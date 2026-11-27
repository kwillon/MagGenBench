"""Prepare the pilot manifest and retrieve a cacheable MP reference snapshot."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from mvpipeline.enrichment.standardized import sha256_file
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR

from .pilot_inputs import MANIFEST, build_manifest, inventory
from .references import ENDPOINT, FIELDS, THERMO_TYPE, MPClient, ReferenceCache, json_bytes, populate

CACHE_NAME = "mp_reference_cache.sqlite"
REFERENCE_MANIFEST = "reference_manifest.json"


def snapshot_checksum(metadata, entries):
    digest = hashlib.sha256(json_bytes(metadata))
    for entry in entries:
        digest.update(json_bytes(entry))
    return digest.hexdigest()


def write_json(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(json_bytes(value))
    temp.replace(path)


def download(root, *, offline=False, database_version=None, batch_size=35, inventory_only=False):
    output = root / OUTPUT_DIR
    output.mkdir(parents=True, exist_ok=True)
    candidates = build_manifest(root)
    main, all_systems, required = inventory(candidates)
    print(f"Frozen pilot {len(candidates)} rows, {len(all_systems)} candidate systems, {len(required)} subsystems",
          flush=True)
    if inventory_only:
        return
    manifest_path = output / REFERENCE_MANIFEST
    prior = json.loads(manifest_path.read_bytes()) if manifest_path.exists() else None
    cache = ReferenceCache(output / CACHE_NAME)
    start = time.monotonic()
    requests_made = 0
    try:
        if offline:
            database_version = database_version or (prior or {}).get("database_version")
            if not database_version:
                raise ValueError("Supply a database version for offline mode")
        else:
            import requests

            with requests.Session() as session:
                client = MPClient(session, os.environ.get("MP_API_KEY"))
                online_version = client.database_version()
                expected_version = database_version or (prior or {}).get("database_version")
                if expected_version and expected_version != online_version:
                    raise RuntimeError(f"Live MP is {online_version}, expected {expected_version}")
                database_version = online_version
                added = populate(cache, client, database_version, required, batch_size)
                requests_made = client.requests
                print(f"MP {database_version}: {added} newly checkpointed systems, {requests_made} requests",
                      flush=True)
        metadata, entries = cache.export(database_version, required)
    finally:
        cache.close()
    manifest = {
        "endpoint": ENDPOINT + "/materials/thermo/", "database_version": database_version,
        "thermo_type": THERMO_TYPE, "fields": FIELDS, "cache": CACHE_NAME,
        "pilot_manifest_sha256": sha256_file(output / MANIFEST),
        "snapshot_sha256": snapshot_checksum(metadata, entries),
        "main_candidate_systems": len(main), "all_candidate_systems": len(all_systems),
        "requested_subsystems": len(required), "downloaded_subsystems": len(metadata),
        "nonempty_subsystems": sum(bool(value[2]) for value in metadata.values()),
        "reference_entries": len(entries), "unique_structure_hashes": len({
            entry["structure_sha256"] for entry in entries
        }),
        "mp_selected_entries": sum(entry["mp_selected_energy"] for entry in entries),
        "missing_subsystems": sorted(required - metadata.keys()),
        "batch_size": batch_size, "requests": requests_made, "retrieval_seconds": time.monotonic() - start,
        "system_provenance": metadata,
    }
    if prior:
        for key in ("pilot_manifest_sha256", "snapshot_sha256", "database_version"):
            if prior[key] != manifest[key]:
                raise RuntimeError(f"Frozen reference manifest mismatch for {key}")
    elif not offline or metadata:
        write_json(manifest_path, manifest)
    print(f"Reference snapshot: {len(entries)} entries from {len(metadata)}/{len(required)} systems", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--database-version")
    parser.add_argument("--batch-size", type=int, default=35)
    parser.add_argument("--inventory-only", action="store_true")
    args = parser.parse_args()
    download(args.repo_root, offline=args.offline, database_version=args.database_version,
             batch_size=args.batch_size, inventory_only=args.inventory_only)


if __name__ == "__main__":
    main()

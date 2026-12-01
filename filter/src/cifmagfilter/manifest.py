"""Use prepared structure identities with canonical CIF paths."""

import csv
import hashlib
from pathlib import Path


def manifest_sources(manifest: Path, source_root: Path) -> dict[Path, Path]:
    """Map logical prepared filenames to verified files inside the source root."""
    root = source_root.resolve(strict=True)
    entries = {}
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            name = row["prepared_filename"]
            prepared = Path(name)
            relative = Path(row["original_relative_path"])
            if not name or "/" in name or "\\" in name or prepared.stem != row["structure_id"]:
                raise ValueError(f"{manifest}: invalid prepared structure identity {name!r}")
            if relative.anchor or ".." in relative.parts:
                raise ValueError(f"{manifest}: invalid source path {relative}")
            source = (root / relative).resolve(strict=True)
            if not source.is_relative_to(root) or not source.is_file():
                raise ValueError(f"{manifest}: source outside the cohort or not a file: {source}")
            if source.suffix.lower() not in {".cif", ".mcif"} or prepared in entries:
                raise ValueError(f"{manifest}: invalid or duplicate structure {name}")
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            if digest != row["sha256"]:
                raise ValueError(f"{manifest}: source SHA-256 mismatch: {source}")
            entries[prepared] = source
    if not entries:
        raise ValueError(f"{manifest}: empty source manifest")
    return entries

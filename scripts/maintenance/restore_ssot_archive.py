"""Verify an SSOT ZIP and restore its indexed paths into a separate directory."""

import argparse
import csv
import hashlib
import io
from pathlib import Path
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--sha256", required=True, help="Expected SHA-256 from the release digest file")
    parser.add_argument("--prefix", default="", help="Restore only paths beginning with this prefix")
    args = parser.parse_args()
    root = args.destination.resolve()
    repository = Path(__file__).resolve().parents[2]
    if root == repository or repository.is_relative_to(root):
        parser.error("Choose a separate restoration directory")
    with args.archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != args.sha256:
            parser.error("Archive SHA-256 mismatch")
    with zipfile.ZipFile(args.archive) as archive:
        manifest = archive.read("rollback_manifest.csv").decode("utf-8-sig")
        restored = 0
        for row in csv.DictReader(io.StringIO(manifest)):
            relative = row["duplicate"]
            if not relative.startswith(args.prefix):
                continue
            destination = (root / relative).resolve()
            if not destination.is_relative_to(root) or destination == root:
                raise ValueError(f"Invalid restore destination: {relative}")
            data = archive.read(f"objects/{row['sha256']}")
            if len(data) != int(row["size_bytes"]) or hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise ValueError(f"Restoration checksum mismatch: {relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as stream:
                stream.write(data)
            restored += 1
    print(f"Restored {restored} files to {root}")


if __name__ == "__main__":
    main()

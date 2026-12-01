"""Shared paths for repository-backed test fixtures."""

import csv
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def cubic_structure(symbol="Fe"):
    from pymatgen.core import Lattice, Structure

    return Structure(Lattice.cubic(3.0), [symbol], [[0.0, 0.0, 0.0]])


def write_fixture_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

"""Verify target sign and cell-to-formula conversion in the public DXMag archive."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import Counter
from pathlib import Path

from mvpipeline.magnetism.physical_batch import OUTPUT_DIR

URL = "https://www.nims.go.jp/group/spintheory/database/DXMag_HeuslerDB_2025-06-17.csv"
EXPECTED_SHA256 = "6028a9a196f1d2040d796fe8dec553c5ad641ad48201164e59ad7853126d7334"
CELL = "total magnetization (muB/cell)"
FORMULA_UNIT = "total magnetization (muB/f.u.)"


def audit(raw):
    digest = hashlib.sha256(raw).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError("DXMag archive checksum differs from the audited release")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    fields = [field for field in reader.fieldnames if "magnetization" in field.lower()]
    tallies = {field: Counter() for field in fields}
    stats = Counter()
    factors = Counter()
    maximum_residual = 0
    examples = []
    for row in reader:
        numbers = {}
        for field in fields:
            try:
                value = float(row[field])
            except (TypeError, ValueError):
                continue
            if math.isfinite(value):
                numbers[field] = value
                tallies[field]["negative" if value < 0 else "zero" if value == 0 else "positive"] += 1
        if CELL not in numbers or FORMULA_UNIT not in numbers or numbers[FORMULA_UNIT] == 0:
            continue
        atom_count = int(row["number of atoms in the cell"])
        subscripts = re.findall(r"[A-Z][a-z]?\s*(\d*)", row["composition"])
        formula_atoms = sum(int(amount or 1) for amount in subscripts)
        factor = atom_count / formula_atoms
        moment_cell, moment_formula = numbers[CELL], numbers[FORMULA_UNIT]
        expected = moment_formula * factor
        stats["finite_nonzero_pairs"] += 1
        stats["matching_published_composition_basis"] += math.isclose(
            moment_cell, expected, abs_tol=0.006, rel_tol=1e-4
        )
        factors[factor] += 1
        maximum_residual = max(maximum_residual, abs(moment_cell - expected))
        if len(examples) < 5 and moment_formula < 0:
            examples.append([row["composition"], atom_count, moment_cell, moment_formula])
    return (
        {"url": URL, "sha256": digest, "columns": tallies},
        {"statistics": stats, "formula_units_per_cell_counts": factors,
         "maximum_absolute_cell_moment_residual_muB": maximum_residual,
         "examples_composition_nsites_moment_cell_and_fu": examples, "source": URL},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--source-csv", type=Path)
    args = parser.parse_args()
    if args.source_csv:
        raw = args.source_csv.read_bytes()
    else:
        import requests

        with requests.get(URL, timeout=(20, 80)) as response:
            response.raise_for_status()
            raw = response.content
    output = args.repo_root / OUTPUT_DIR
    output.mkdir(parents=True, exist_ok=True)
    for name, evidence in zip(("dxmag_source_audit.json", "dxmag_formula_unit_audit.json"), audit(raw)):
        (output / name).write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

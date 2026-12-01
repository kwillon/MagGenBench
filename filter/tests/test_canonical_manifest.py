import csv
import hashlib
import importlib.util
from pathlib import Path

import pandas as pd
import pytest

from cifmagfilter import cli
from cifmagfilter.manifest import manifest_sources


def test_figure4_manifest_uses_originals_with_historical_ids(tmp_path, monkeypatch):
    prepare_path = Path(__file__).resolve().parents[1] / "scripts/prepare_benchmark.py"
    spec = importlib.util.spec_from_file_location("prepare_benchmark", prepare_path)
    preparation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(preparation)
    root = tmp_path / "source"
    cif = root / "condition/candidate.cif"
    cif.parent.mkdir(parents=True)
    cif.write_bytes(b"frozen CIF fixture\n")
    destination = tmp_path / "prepared/cifs"
    rows = []
    assert preparation.prepare_dataset(
        root, destination, "mattergen_base", "mattergen", "base", "query", None,
        rows, False, copy_structures=False,
    ) == 1
    manifest = destination.parent / "manifest.csv"
    preparation.write_csv(manifest, rows)
    assert not destination.exists()
    assert rows[0]["prepared_path"] == ""
    logical = Path("condition__candidate.cif")
    assert manifest_sources(manifest, root) == {logical: cif}

    def fake_features(path, name, priors, **kwargs):
        assert path == cif
        assert kwargs["structure_id"] == logical.stem
        return None, None, {"dataset": name, "structure_id": kwargs["structure_id"], "parse_success": 1}

    monkeypatch.setattr(cli, "validate_canonical_extraction_dependencies", lambda: None)
    monkeypatch.setattr(cli, "load_site_priors", lambda _: pd.DataFrame())
    monkeypatch.setattr(cli, "structure_features", fake_features)
    frame = cli.extract({"output_dir": tmp_path, "datasets": [
        {"name": "mattergen_base", "path": root, "manifest": manifest},
    ]})
    assert frame["structure_id"].tolist() == [logical.stem]


@pytest.mark.parametrize(("relative", "expected"), [
    ("../outside.cif", "invalid source path"),
    ("candidate.cif", "SHA-256 mismatch"),
])
def test_manifest_rejects_noncanonical_source(tmp_path, relative, expected):
    (tmp_path / "candidate.cif").write_bytes(b"actual")
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("prepared_filename", "structure_id", "original_relative_path", "sha256"))
        writer.writerow(("candidate.cif", "candidate", relative, hashlib.sha256(b"expected").hexdigest()))
    with pytest.raises(ValueError, match=expected):
        manifest_sources(manifest, tmp_path)

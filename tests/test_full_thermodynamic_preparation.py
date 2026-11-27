import json
import sqlite3

import pytest
from pymatgen.core import Lattice, Structure
from pymatgen.entries.computed_entries import ComputedStructureEntry

from mvpipeline.magnetism.physical_batch import OUTPUT_DIR
from mvpipeline.thermodynamics.chgnet_reference import ENERGY_CACHE
from mvpipeline.thermodynamics.full_run import geometry_energy_index, seeded_cache
from mvpipeline.thermodynamics.full_snapshot import (OBJECT, OBJECT_BYTES, geometry_sha256, normalize_bulk_doc,
                                                     verify_delta_logs)
from mvpipeline.thermodynamics.pool_comparison import clustered_summary


def test_parquet_normalization_matches_corrected_target_and_keeps_task():
    structure = Structure(Lattice.cubic(3), ["Li", "Li"], [[0, 0, 0], [.5, .5, .5]])
    raw = ComputedStructureEntry(structure, -2, correction=-0.5, entry_id="mp-test-GGA").as_dict()
    raw["energy_adjustments"] = json.dumps(raw["energy_adjustments"])
    raw["structure"]["sites"][0]["properties"]["forces"] = None
    raw["data"]["task_id"] = "task-fixture"
    doc = {"entries": {"GGA": raw}, "material_id": "mp-test", "thermo_type": "GGA_GGA+U",
           "chemsys": "Li", "energy_per_atom": -1.25, "is_stable": True, "energy_above_hull": 0,
           "last_updated": "2026-09-28", "deprecated": False}
    entry, = normalize_bulk_doc(doc)
    assert entry["corrected_energy_total_eV"] == -2.5
    assert entry["energy_total_eV"] == -2
    assert entry["source_task_id"] == "task-fixture"
    assert entry["mp_deprecated"] is False
    assert not entry["structure"]["sites"][0]["properties"]


def test_pinned_delta_requires_the_active_compatible_partition():
    action = {"add": {"path": OBJECT, "size": OBJECT_BYTES,
                      "partitionValues": {"version": "2026-09-28", "thermo_type": "GGA_GGA+U"}}}
    verify_delta_logs([json.dumps(action)])
    with pytest.raises(ValueError, match="Pinned Delta partition"):
        verify_delta_logs([json.dumps(action), json.dumps({"remove": {"path": OBJECT}})])


def test_pilot_energy_seed_reuses_cache_without_mutating_original(tmp_path):
    path = tmp_path / OUTPUT_DIR / ENERGY_CACHE
    path.parent.mkdir(parents=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE fixture (n INTEGER)")
    db.execute("INSERT INTO fixture VALUES (1)")
    db.commit()
    db.close()
    signature = path.read_bytes()
    new_path = seeded_cache(tmp_path, "stage.sqlite")
    new = sqlite3.connect(new_path)
    assert new.execute("SELECT n FROM fixture").fetchone() == (1,)
    new.execute("UPDATE fixture SET n = 2")
    new.commit()
    new.close()
    assert seeded_cache(tmp_path, "stage.sqlite") == new_path
    assert path.read_bytes() == signature


def test_bootstrap_preserves_chemical_system_clusters():
    pairs = [("A", 0.0, .02), ("A", .1, .12), ("B", .5, .6), ("B", .15, .25)]
    result = clustered_summary(pairs, resamples=20)
    assert result == clustered_summary(pairs, resamples=20)
    assert result["chemical_systems"] == 2
    assert result["mean_signed"]["estimate"] == pytest.approx(.06)
    assert result["mae"]["cluster_95_ci"] == pytest.approx([.02, .1])


def test_geometry_identity_ignores_ancillary_metadata_and_reuses_predictions():
    first = Structure(Lattice.cubic(3), ["Li", "O"], [[0, 0, 0], [.5, .5, .5]]).as_dict()
    second = json.loads(json.dumps(first))
    second["sites"][0]["properties"]["magmom"] = 2.0
    digest = geometry_sha256(first)
    assert geometry_sha256(second) == digest
    second["sites"][0]["abc"][0] = .1
    assert geometry_sha256(second) != digest
    index = {"bulk": (digest, ["rest"])}
    energy = {"energy_eV_per_atom": -1.2}
    assert geometry_energy_index(index, {"rest": energy}) == {digest: energy}
    with pytest.raises(ValueError, match="Conflicting CHGNet energies"):
        geometry_energy_index(index, {"rest": energy, "bulk": {"energy_eV_per_atom": -1.9}})

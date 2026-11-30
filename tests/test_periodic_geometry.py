import numpy as np
import pytest
from pymatgen.core import Lattice, Structure

from mvpipeline.utils.config import PipelineConfig
from mvpipeline.utils.constants import RejectionReason, ValidationStatus
from mvpipeline.validation.geometry import geometry_validate, minimum_periodic_distance


def test_periodic_self_image_rejects_even_with_separated_sites():
    lattice = Lattice([[4, 0, 0], [8, .451, 0], [.2, .1, 8]])
    structure = Structure(lattice, ["Co", "Co"], [[0, 0, 0], [0, 0, .5]])
    assert structure.distance_matrix[0, 1] > .7
    assert np.linalg.norm([-2, 1, 0] @ lattice.matrix) == pytest.approx(.451)
    outcome = geometry_validate(structure, PipelineConfig())
    assert outcome.status == ValidationStatus.REJECTED
    assert outcome.reason == RejectionReason.PHYS_IMPOSSIBLE_DISTANCE
    assert outcome.details["min_distance"] == pytest.approx(.451)


def test_nearest_distinct_site_crosses_cell_boundary():
    structure = Structure(Lattice.orthorhombic(4, 5, 6), ["Fe", "Fe"], [[.95, 0, 0], [.05, 0, 0]])
    assert minimum_periodic_distance(structure) == pytest.approx(.4)


def test_single_site_counts_nonzero_periodic_image_only():
    lattice = Lattice([[4, 0, 0], [0, .5, 0], [0, 0, 6]], pbc=(True, False, True))
    structure = Structure(lattice, ["Fe"], [[0, 0, 0]])
    assert minimum_periodic_distance(structure) == pytest.approx(4)

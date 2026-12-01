from pathlib import Path

import numpy as np
import pandas as pd


def test_quadrants_use_inclusive_energy_and_screen_specific_polarization(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/analysis"))
    from build_quadrant_screening import B_SCREEN, POL, SCREENING, classify

    for label, (hull, pol, strict) in SCREENING.items():
        points = pd.DataFrame({
            B_SCREEN: [hull, hull, np.nextafter(hull, np.inf), 0, np.nextafter(hull, np.inf)],
            POL: [pol, np.nextafter(pol, np.inf), np.nextafter(pol, np.inf), np.nextafter(pol, 0), 0],
        })
        expected = ["III" if strict else "I", "I", "II", "III", "IV"]
        assert classify(points, *SCREENING[label]).tolist() == expected

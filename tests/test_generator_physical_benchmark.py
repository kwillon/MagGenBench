from pathlib import Path

import pandas as pd


def test_strict_bounds_and_independent_diagnostic_switches(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/analysis"))
    from build_generator_physical_benchmark import ENERGY, POL, SIGNED, screening_masks

    data = pd.DataFrame({
        "complete_mode_b": [True, True, True, True, False, False, False],
        ENERGY: [.025, .025, 0, .025, .026, .024, float("nan")],
        SIGNED: [.025, .025, -.001, .025, .026, .024, float("nan")],
        POL: [1.5, 1.5001, 2, 3.001, 2, 2, 2],
    })
    definite, possible = screening_masks(data, 25, 1.5, True)
    assert definite.tolist() == [False, True, True, True, False, False, False]
    assert possible.tolist() == [False, False, False, False, False, True, True]
    definite, possible = screening_masks(data, 25, 1.5, True, maximum=3, exclude_negative=True)
    assert definite.tolist() == [False, True, False, False, False, False, False]
    assert possible.sum() == 2


def test_tied_qualifying_yields_share_rank_and_rates_use_explicit_denominators(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/analysis"))
    from build_generator_physical_benchmark import rank, rates
    result = {}
    rates(result, "qualified", 40, {"generated": 2000, "qc": 1000, "complete": 800})
    assert result == {"n_qualified": 40, "qualified_per_generated": .02,
                      "qualified_per_qc": .04, "qualified_per_complete": .05}
    assert rank(pd.DataFrame({"n": [6, 9, 6, 0]}), "n").tolist() == [2, 1, 2, 4]

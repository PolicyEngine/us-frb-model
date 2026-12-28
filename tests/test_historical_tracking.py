"""The history test: its set-up is right and its committed results are current."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import historical_tracking as ht  # noqa: E402

from frbus import Frbus, load_data  # noqa: E402


def test_set_up_reproduces_history_when_given_the_actual_residuals():
    """With realised add-factors the same closure must return history."""
    data = load_data(str(ht.LONGBASE)).loc[: ht.LAST_DATA].copy()
    data["dmpintay"], data["dmpex"], data["rfffix"] = 0.0, 1.0, data["rff"]
    model = Frbus(str(ht.MODEL_XML))
    s = pd.Period("1995Q1")
    path = model.solve(s, s + ht.H - 1, model.init_trac(s, s + ht.H - 1, data))
    for h in ht.HORIZONS:
        solved, actual = ht.outcomes(path, s, h), ht.outcomes(data, s, h)
        assert solved == pytest.approx(actual, abs=1e-6)


def test_simple_rules_use_nothing_after_the_start_date():
    data = load_data(str(ht.LONGBASE)).loc[: ht.LAST_DATA].copy()
    s = pd.Period("2000Q1")
    cut = data.copy()
    cut.loc[s:] = np.nan
    assert ht.naive(cut, s) == ht.naive(data, s)
    assert ht.last_value(cut, s) == ht.last_value(data, s)


def test_dm_is_symmetric_and_sees_a_clear_difference():
    rng = np.random.default_rng(0)
    small, large = rng.normal(size=200), 3 * rng.normal(size=200)
    assert ht.dm_hln(small, large, 4) == pytest.approx(ht.dm_hln(large, small, 4))
    assert ht.dm_hln(small, large, 4) < 0.01


@pytest.mark.slow
def test_committed_results_are_current():
    fresh = ht._round(ht.build())
    committed = json.loads(ht.OUT.with_suffix(".json").read_text())
    assert ht.render(committed) == ht.OUT.with_suffix(".md").read_text()
    assert fresh["failed_solves"] == committed["failed_solves"]
    assert len(fresh["cells"]) == len(committed["cells"])
    for a, b in zip(committed["cells"], fresh["cells"], strict=True):
        assert a["rmse"] == pytest.approx(b["rmse"], abs=1e-4)
        assert a["reading_naive"] == b["reading_naive"]
        assert a["reading_regression"] == b["reading_regression"]

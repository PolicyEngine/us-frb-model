"""Why a $10 oil shock moves ``pxb`` so little from 2026Q3.

Recomputes results/oil_shock_start_dates.json (38 pairs of VAR solves, under a
minute) and pins the finding written in VALIDATION.md.
"""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import check_results_current as crc  # noqa: E402
import oil_shock_start_dates as osd  # noqa: E402

pytestmark = pytest.mark.slow

NOW, BEFORE = osd.NOW, osd.BEFORE


@pytest.fixture(scope="module")
def fresh(longbase):
    return osd.compute(longbase)


def test_committed_file_is_current(fresh):
    committed = json.loads((REPO / "results" / "oil_shock_start_dates.json").read_text())
    assert crc.diff_json(committed, json.loads(json.dumps(fresh))) == []
    assert (REPO / "results" / "oil_shock_start_dates.md").read_text() == osd.render(fresh)


def test_baseline_oil_is_dearest_in_the_first_quarter(longbase):
    window = longbase.loc[osd.scenarios.START : osd.scenarios.END, "poil"]
    assert str(window.idxmax()) == NOW


def test_the_counterfactual_data_change_only_what_they_say(longbase):
    q = osd.pd.Period(NOW)
    data = osd.with_oil_price(longbase, slice(q, q), 50.0)
    assert sorted(c for c in data if not data[c].equals(longbase[c])) == [
        "emn", "empn", "pmp", "poil", "poilr",
    ]
    others = longbase.index != q
    assert data[others].equals(longbase[others])
    assert data.loc[q, "poil"] == pytest.approx(50.0)
    # Nominal imports still add up: only the petroleum part moved.
    for d in (data, longbase):
        assert d.loc[q, "emn"] - d.loc[q, "empn"] == pytest.approx(
            longbase.loc[q, "emn"] - longbase.loc[q, "empn"]
        )


def test_the_two_parts_nearly_cancel_only_from_2026q3(fresh):
    for start, x in fresh["by_start"].items():
        left = (x["consumer_prices_pct"] + x["import_bill_pct"]) / x["consumer_prices_pct"]
        assert x["consumer_prices_pct"] > 0 > x["import_bill_pct"]
        assert abs(x["rest_pct"]) < 0.01
        assert (left < 0.1) if start == NOW else (left > 0.25), (start, left)


def test_the_baseline_oil_price_explains_it(fresh):
    """Swapping only the oil price swaps the two results."""
    pxb = {k: v["pxb_pct"] for k, v in {**fresh["by_start"], **fresh["counterfactuals"]}.items()}
    assert pxb[NOW] < 0.005 < 0.03 < pxb[BEFORE]
    assert pxb[f"{NOW}, oil price of {BEFORE}"] > 0.03
    assert pxb[f"{BEFORE}, oil price of {NOW}"] < 0.005


def test_the_other_responses_hardly_depend_on_the_oil_price(fresh):
    """Each moves by less than 0.002 (pp, % or dollars per dollar)."""
    published, low = fresh["other_responses"].values()
    assert published.keys() == low.keys()
    assert len(published) == len(osd.OTHER_SHOCKS) + 12
    for name, values in published.items():
        for k, v in values.items():
            assert low[name][k] == pytest.approx(v, abs=2e-3), (name, k)

"""Why core PCE inflation falls slightly after an oil price rise."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import check_results_current as crc  # noqa: E402
import oil_shock_core_inflation as osci  # noqa: E402


@pytest.fixture(scope="module")
def fresh(longbase):
    return osci.compute(longbase)


def test_committed_file_is_current(fresh):
    committed = json.loads((REPO / "results" / "oil_shock_core_inflation.json").read_text())
    assert crc.diff_json(committed, json.loads(json.dumps(fresh))) == []
    assert (REPO / "results" / "oil_shock_core_inflation.md").read_text() == osci.render(fresh)


def test_the_parts_are_the_whole_response(fresh):
    """If an equation gains a driver this script does not know, this fails."""
    assert fresh["largest_residual_pp"] < 1e-9


def test_the_finding(fresh):
    """Slack and the price gap make the fall; the rest nearly cancels."""
    parts = fresh["parts_at_trough_pp"]
    assert fresh["trough_quarter"] == "2027Q3"
    assert fresh["trough_pp"] == pytest.approx(-0.00177, abs=5e-5)
    assert parts["slack"] == pytest.approx(-0.00099, abs=5e-5)
    assert parts["price_gap"] == pytest.approx(-0.00091, abs=5e-5)
    rest = sum(v for k, v in parts.items() if k not in ("slack", "price_gap"))
    assert abs(rest) < 2e-4
    # Headline inflation does rise, at once.
    assert fresh["picnia_first_quarter_pp"] > 0.3

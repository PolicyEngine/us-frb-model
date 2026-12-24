"""Why the unemployment response depends on the start date.

Recomputes results/unemployment_start_date.json (22 VAR solves, seconds) and
pins the finding written in VALIDATION.md.
"""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import check_results_current as crc  # noqa: E402
import unemployment_start_date as usd  # noqa: E402

pytestmark = pytest.mark.slow

NOW, THEN = usd.scenarios.START, usd.LAFORTE_START


@pytest.fixture(scope="module")
def fresh(longbase):
    return usd.compute(longbase)


def test_committed_file_is_current(fresh):
    committed = json.loads((REPO / "results" / "unemployment_start_date.json").read_text())
    assert crc.diff_json(committed, json.loads(json.dumps(fresh))) == []
    assert (REPO / "results" / "unemployment_start_date.md").read_text() == usd.render(fresh)


def test_the_four_parts_add_up(fresh):
    for run in [*fresh["by_start"].values(), *fresh["counterfactuals"].values()]:
        assert sum(run["parts_pp"].values()) == pytest.approx(run["lur_peak"][0], abs=1e-9)


def test_the_counterfactual_data_change_only_what_they_say(longbase):
    w = usd.window(NOW)
    data = usd.with_leo_share_of(longbase, NOW, THEN)
    moved = [c for c in data if not data[c].equals(longbase[c])]
    assert sorted(moved) == ["leg", "leo"]
    jobs = longbase.loc[w, ["leo", "leg"]].sum(axis=1).to_numpy()
    assert data.loc[w, ["leo", "leg"]].sum(axis=1).to_numpy() == pytest.approx(jobs, abs=1e-9)


def test_the_residual_jobs_share_explains_most_of_the_start_date_effect(fresh):
    """Swapping the share closes 73% of the gap from one side, 67% from the other."""
    then, now = (fresh["by_start"][s]["lur_peak"][0] for s in (THEN, NOW))
    a = fresh["counterfactuals"][f"{NOW}, leo share of {THEN}"]["lur_peak"][0]
    b = fresh["counterfactuals"][f"{THEN}, leo share of {NOW}"]["lur_peak"][0]
    assert 0.55 < (now - a) / (now - then) < 0.85
    assert 0.55 < (b - then) / (now - then) < 0.85


def test_the_starting_unemployment_rate_does_not_matter(fresh):
    base = fresh["by_start"][NOW]["lur_peak"][0]
    higher = fresh["counterfactuals"][f"{NOW}, unemployment 1pp higher"]
    assert higher["baseline_lur_at_start"] == pytest.approx(
        fresh["by_start"][NOW]["baseline_lur_at_start"] + 1, abs=1e-6
    )
    assert higher["lur_peak"][0] == pytest.approx(base, rel=0.01)

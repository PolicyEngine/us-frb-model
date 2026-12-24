"""results/evaluation.json: contract, currentness and the numbers behind it.

No network. The ids and roles are copied from evaluation/registry.json in
PolicyEngine/macro (24 December 2026). They change there first.
"""

import json
import sys
from pathlib import Path

import pytest

from .test_shock import CROSSVAL_ABS_TOL, CROSSVAL_REL_TOL

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import build_evaluation as be  # noqa: E402
import cross_validation as cv  # noqa: E402

REGISTRY = {
    "pyfrbus_shocked_path_max_gap": "internal_check",
    "tightening_100bp_core_pce": "held_out",
    "tightening_100bp_output_gap": "held_out",
    "tightening_100bp_unemployment": "held_out",
    "purchases_multiplier_ramey": "held_out",
    "purchases_multiplier_cbo": "held_out",
    "tracking_invariant": "by_construction",
    "board_baseline_core_pce_miss": "internal_check",
}

# (value, low, high), fixed by the same registry.
BENCHMARKS = {
    "tightening_100bp_core_pce": (-0.0345, None, None),
    "tightening_100bp_output_gap": (-0.4861, None, None),
    "tightening_100bp_unemployment": (0.2189, None, None),
    "purchases_multiplier_ramey": (None, 0.6, 1.0),
    "purchases_multiplier_cbo": (None, 0.5, 2.5),
}


@pytest.fixture(scope="module")
def committed():
    return json.loads((REPO / "results" / "evaluation.json").read_text())


@pytest.fixture(scope="module")
def rows(committed):
    return {c["id"]: c for c in committed["checks"]}


def test_committed_file_is_current(capsys):
    assert be.main(["--check"]) == 0


def test_check_mode_fails_on_a_stale_file(tmp_path, monkeypatch, capsys):
    stale = tmp_path / "evaluation.json"
    stale.write_text((REPO / "results" / "evaluation.json").read_text().replace("0.2758", "0.22"))
    monkeypatch.setattr(be, "OUT", stale)
    assert be.main(["--check"]) == 1


def test_ids_and_roles_are_the_registry_ones(committed, rows):
    assert committed["model_id"] == "frb-us" and committed["schema"] == 1
    assert len(committed["checks"]) == len(REGISTRY)
    assert {i: r["role"] for i, r in rows.items()} == REGISTRY


def test_benchmark_numbers_are_the_registry_ones(rows):
    for i, r in rows.items():
        b = r["benchmark"]
        assert (b["value"], b["low"], b["high"]) == BENCHMARKS.get(i, (None, None, None)), i
        assert (b["kind"] == "none") == (i not in BENCHMARKS), i


def test_every_row_has_evidence_and_no_verdict(rows):
    for r in rows.values():
        assert "verdict" not in r
        path, test = r["evidence"]["path"], r["evidence"]["test"]
        assert (REPO / path).exists(), path
        file, name = test.split("::")
        assert f"def {name}(" in (REPO / file).read_text(), test


def test_an_exact_published_benchmark_was_opened_and_quoted(rows):
    for i, r in rows.items():
        b = r["benchmark"]
        assert b["kind"] in ("point", "range", "nominal", "none")
        if r["role"] != "held_out":
            continue
        assert b["source"] and b["locator"] and b["url"], i
        if b["approx"]:
            assert b["opened"] is None and b["quote"] is None, i
        else:
            assert b["opened"] and 0 < len(b["quote"].split()) <= 15, i


def test_the_unemployment_response_is_outside_ten_percent_of_the_board(rows):
    """Known and reported: 1.26 times the Board's from 2026Q1."""

    def ratio(i):
        return rows[i]["value"] / rows[i]["benchmark"]["value"]

    assert ratio("tightening_100bp_unemployment") > 1.10
    assert ratio("tightening_100bp_core_pce") == pytest.approx(1, abs=0.10)
    assert ratio("tightening_100bp_output_gap") == pytest.approx(1, abs=0.10)


def test_the_vendor_tolerance_is_the_one_the_gate_uses(rows):
    assert be.vendor_tolerance() == CROSSVAL_ABS_TOL == CROSSVAL_REL_TOL == 1e-6
    assert "tolerance is 1e-06" in rows["pyfrbus_shocked_path_max_gap"]["note"]


def test_cross_validation_record_agrees_with_a_fresh_solve(longbase):
    """The gaps are solver noise and vary by machine, so both runs must be
    inside the gate; the comparisons made must be the same ones."""
    saved = json.loads((REPO / "results" / "cross_validation.json").read_text())
    fresh = cv.compute(longbase)
    assert saved["window"] == fresh["window"]
    assert saved["scenarios"].keys() == fresh["scenarios"].keys()
    for run in (saved, fresh):
        assert run["tracking_max_abs"] < 1e-8
        for name, s in run["scenarios"].items():
            assert (s["variables"], s["quarters"]) == (284, 20), name
            assert s["max_abs"] < CROSSVAL_ABS_TOL and s["max_rel"] < CROSSVAL_REL_TOL, name

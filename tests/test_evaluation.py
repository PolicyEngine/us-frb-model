"""results/evaluation.json: contract, currentness and the numbers behind it.

No network. The ids and roles are copied from evaluation/registry.json in
PolicyEngine/macro (24 December 2026). They change there first.
"""

import json
import re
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
    "transfers_multiplier_cbo": "held_out",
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
    "transfers_multiplier_cbo": (None, 0.36, 1.52),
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
    stale.write_text((REPO / "results" / "evaluation.json").read_text().replace("0.2811", "0.22"))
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


def test_published_benchmarks_are_quoted_or_marked_as_not_opened(rows):
    for i, r in rows.items():
        b = r["benchmark"]
        assert b["kind"] in ("point", "range", "nominal", "none")
        if r["role"] != "held_out":
            continue
        assert b["source"] and b["locator"] and b["url"], i
        if i in ("purchases_multiplier_cbo", "transfers_multiplier_cbo"):
            assert b["approx"] and b["opened"] is None and b["quote"] is None
        else:
            assert b["opened"] and 0 < len(b["quote"].split()) <= 15, i


def test_the_board_figures_are_in_the_quoted_table_row():
    cells = [float(x) for x in be.LAFORTE_ROW.split()[1:]]
    gap, core, lur = cells[1], cells[5], cells[9]
    assert (gap, core, lur) == (-0.4861, -0.0345, 0.2189)


# Ratio to the Board's figure: the published window, then the Board's 2020Q1 start.
TIGHTENING_RATIOS = {
    "tightening_100bp_core_pce": (0.99, 0.96),
    "tightening_100bp_output_gap": (1.03, 0.97),
    "tightening_100bp_unemployment": (1.28, 1.04),
}


@pytest.mark.parametrize("id_", TIGHTENING_RATIOS)
def test_tightening_rows_use_the_boards_start_date(rows, id_):
    """The value is the 2020Q1 run, as in the Board's table; the site's start is in the note."""
    window, board_start = TIGHTENING_RATIOS[id_]
    r = rows[id_]
    assert r["benchmark"]["approx"] is False
    assert r["value"] / r["benchmark"]["value"] == pytest.approx(board_start, abs=0.005)
    sweep = json.loads((REPO / "results" / "inflation_transmission.json").read_text())
    own = sweep["ping_sweep_fed_pings_settings"]["2020Q1"]
    assert r["value"] in {round(v[0], 4) for v in own.values() if isinstance(v, list)}
    start = json.loads((REPO / "results" / "cross_validation.json").read_text())["window"][0]
    assert re.search(rf"From {start} this model gives [^,]*, {window:.2f} times", r["note"])
    assert re.search(rf"It gives [^,]*, {board_start:.2f} times", r["note"])
    assert "not the Board's 2018 one" in r["note"]
    assert "made with this result known" in r["note"]


def test_the_unemployment_note_says_how_much_larger_the_later_response_is(rows):
    note = rows["tightening_100bp_unemployment"]["note"]
    ratio = TIGHTENING_RATIOS["tightening_100bp_unemployment"][0]
    assert note.count(f"{ratio:.2f} times the Board's") == 1
    assert "leo" in note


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

"""Build results/evaluation.json, this repository's rows for the Macro evaluation page.

Values are read from committed results; nothing is solved here. The check ids
and roles are fixed by evaluation/registry.json in PolicyEngine/macro, which
also fixes the benchmark numbers and pass rules and works out the verdicts. This
file therefore states values, evidence and conditions, and no verdict.

    uv run python scripts/build_evaluation.py           # write the file
    uv run python scripts/build_evaluation.py --check   # fail if it is stale
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "results"
OUT = RESULTS / "evaluation.json"
APRIL_RECORD = "backtests/longbase_2026-04_vs_outturns.json"
OPENED = "2026-12-24"

LAFORTE = {
    "source": "Laforte, J.-P. (2018), Overview of the Changes to the FRB/US Model (2018), "
    "FEDS Notes, Board of Governors of the Federal Reserve System, 7 December 2018, "
    "doi:10.17016/2380-7172.2306",
    "url": "https://www.federalreserve.gov/econres/notes/feds-notes/"
    "overview-of-the-changes-to-the-frb-us-model-2018-accessible-20181207.htm",
}

# The 2021:Q4 row as printed: previous then new version of the output gap, headline PCE
# inflation, core PCE inflation, funds rate, unemployment rate and 10-year Treasury rate.
LAFORTE_ROW = (
    "2021:Q4 -0.4526 -0.4861 -0.0597 -0.0348 -0.0593 -0.0345 "
    "0.0343 0.0182 0.2107 0.2189 0.0910 0.0946"
)
LAFORTE_LUR = 0.2189


def load(path: str):
    return json.loads((REPO / path).read_text())


def vendor_tolerance() -> float:
    """The gate in tests/test_shock.py, read from its source so it cannot diverge."""
    found = {}
    for node in ast.parse((REPO / "tests" / "test_shock.py").read_text()).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("CROSSVAL_ABS_TOL", "CROSSVAL_REL_TOL"):
                found[name] = ast.literal_eval(node.value)
    if len(found) != 2 or len(set(found.values())) != 1:
        raise ValueError(f"expected one common vendor tolerance, found {found}")
    return found["CROSSVAL_ABS_TOL"]


def benchmark(kind="none", value=None, low=None, high=None, **source) -> dict:
    out = {"kind": kind, "value": value, "low": low, "high": high}
    for k in ("source", "locator", "url", "quote", "opened"):
        out[k] = source.get(k)
    out["approx"] = source.get("approx", False)
    return out


def row(id_, role, value, unit, bench, path, test, note) -> dict:
    return {
        "id": id_,
        "role": role,
        "value": value,
        "unit": unit,
        "interval": None,
        "benchmark": bench,
        "evidence": {"path": path, "test": test},
        "note": note,
    }


def pyfrbus_row() -> dict:
    record = load("results/cross_validation.json")
    runs = record["scenarios"]
    worst = max(max(r["max_abs"], r["max_rel"]) for r in runs.values())
    tol = vendor_tolerance()
    first, last = record["window"]
    return row(
        "pyfrbus_shocked_path_max_gap",
        "internal_check",
        worst,
        "larger of the absolute (model units) and relative gap",
        benchmark(),
        "results/cross_validation.json",
        "tests/test_shock.py::test_cross_validation_vs_pyfrbus",
        f"Largest gap over {len(runs)} shocks ({', '.join(runs)}), 284 variables and 20 quarters, "
        f"{first} to {last}, VAR expectations, against the Board's pyfrbus 1.0.0 "
        f"(vendor/pyfrbus_package). The test tolerance is {tol:.0e}, absolute and relative "
        "(tests/test_shock.py). This model was built to match pyfrbus, so the match is not "
        "independent evidence. The gap is at solver-tolerance scale and varies "
        "between machines. It shows that the Board's equations are solved as the Board solves "
        "them. It does not show that the equations are right.",
    )


def tightening_row(id_, site_key, published, unit, sweep_key, what, extra="") -> dict:
    site = load("results/site_numbers.json")
    sweep = load("results/inflation_transmission.json")["ping_sweep_fed_pings_settings"]
    hosted = site[site_key]
    (start,) = re.findall(r"\((\d{4}Q[1-4])\)", site["source"]["experiment"])
    own, own_quarter = sweep["2020Q1"][sweep_key]
    if round(sweep[start][sweep_key][0], 4) != hosted["value"]:
        raise ValueError(f"{id_}: the policy settings now matter; rewrite the note")
    return row(
        id_,
        "held_out",
        round(own, 4),
        unit,
        benchmark(
            "point",
            value=published,
            locator="Figure 2 accessible data table (VAR-based expectations), New Version, 2021:Q4",
            quote=LAFORTE_ROW,
            opened=OPENED,
            **LAFORTE,
        ),
        "results/inflation_transmission.json",
        "tests/test_evaluation.py::test_tightening_rows_use_the_boards_start_date",
        f"{what} after a 100bp funds-rate shock lasting one quarter, started in 2020Q1 with the "
        f"settings of pings.prg, as in the Board's run. It gives {own:.4f} (in {own_quarter}), "
        f"{own / published:.2f} times the Board's. One difference is left: the baseline is "
        "today's, not the Board's 2018 one. Until 26 December 2026 this row used the start date "
        f"of the site's runs and had no verdict. The change to 2020Q1 was made with this result "
        f"known. From {start} this model gives {hosted['value']:.4f} (in {hosted['quarter']}), "
        f"{hosted['value'] / published:.2f} times the Board's. {extra}"
        "The Board's table states no unit; it is read here in the unit of this row. The quote is "
        "the whole table row. The benchmark is the same model, so this tests the implementation "
        "and the baseline, not the economics.",
    )


def unemployment_note() -> str:
    site = load("results/site_numbers.json")
    (start,) = re.findall(r"\((\d{4}Q[1-4])\)", site["source"]["experiment"])
    ratio = site["lur_peak"]["value"] / LAFORTE_LUR
    r = load("results/unemployment_start_date.json")
    old, new = r["by_start"]["2020Q1"], r["by_start"][start]
    swap = r["counterfactuals"][f"{start}, leo share of 2020Q1"]
    return (
        f"From {start} unemployment responds {ratio:.2f} times as much as in the Board's run. "
        "Most of the difference between the two start dates comes from one residual employment "
        "series, leo, whose rise offsets part of the job losses: it is "
        f"{100 * old['leo_share_of_lf']:.1f}% of the labour force "
        "at the unemployment peak in the 2020Q1 run and "
        f"{100 * new['leo_share_of_lf']:.1f}% in the {start} run. With the 2020Q1 share the "
        f"{start} run gives {swap['ratio_to_laforte']:.2f} times "
        "(results/unemployment_start_date.md). "
    )


def multiplier(monetary: str, fiscal: str, instrument: str = "purchases") -> dict:
    grid = load("results/benchmark_multipliers.json")
    (cell,) = [
        r
        for r in grid
        if (r["instrument"], r["monetary"], r["fiscal"]) == (instrument, monetary, fiscal)
    ]
    return cell["multiplier"]


def small_shock_multiplier() -> float:
    runs = load("results/scenario_sweep.json")
    return runs["runs"]["purchases"]["purchases_+0.1pct_gdp"]["multiplier"]["1"]


def ramey_row() -> dict:
    m = multiplier("taylor", "srp")
    return row(
        "purchases_multiplier_ramey",
        "held_out",
        round(m["1"], 4),
        "dollars of real GDP per dollar of purchases",
        benchmark(
            "range",
            low=0.6,
            high=1.0,
            source="Ramey, V. A. (2019), Ten Years after the Financial Crisis: What Have We "
            "Learned from the Renaissance in Fiscal Research?, Journal of Economic Perspectives "
            "33(2), 89-114, doi:10.1257/jep.33.2.89",
            locator="Abstract",
            url="https://www.aeaweb.org/articles?id=10.1257/jep.33.2.89",
            quote="0.6 to 1 for spending multipliers",
            opened=OPENED,
        ),
        "results/benchmark_multipliers.json",
        "tests/test_benchmarks.py::test_committed_benchmark_grid_is_current",
        "Mean change in real GDP over year 1 divided by the mean change in federal purchases, "
        "for purchases raised by 1% of GDP for 8 quarters, with the inertial Taylor rule and the "
        "surplus-ratio tax rule. The multiplier falls with the size of the rise: "
        f"{small_shock_multiplier():.2f} for 0.1% of GDP. Ramey's abstract gives one "
        "range, with no horizon, financing or monetary regime, so the match on those is loose. "
        "Only the abstract was opened.",
    )


def cbo_row() -> dict:
    exog, srp = multiplier("peg", "exog"), multiplier("peg", "srp")
    taylor = multiplier("taylor", "srp")
    return row(
        "purchases_multiplier_cbo",
        "held_out",
        round(exog["2"], 4),
        "dollars of real GDP per dollar of purchases",
        benchmark(
            "range",
            low=0.5,
            high=2.5,
            source="Congressional Budget Office (2015), Estimated Impact of the American Recovery "
            "and Reinvestment Act on Employment and Economic Output in 2014, February 2015",
            locator="Table 3, pp. 6-7, as transcribed in docs/benchmarks.md on 6 November 2026",
            url="https://www.cbo.gov/publication/49958",
            approx=True,
        ),
        "results/benchmark_multipliers.json",
        "tests/test_benchmarks.py::test_committed_benchmark_grid_is_current",
        "The report could not be opened on 24 December 2026 (cbo.gov returned HTTP 403), so the "
        "range is this repository's earlier transcription and gets no verdict. CBO's range is "
        "for an economy at the zero lower bound, where the Federal Reserve does not tighten, and "
        "is cumulative over several quarters. The matching run holds the funds rate on its "
        "baseline path and adds no offsetting tax rise. Year 2 of an 8-quarter rise is the "
        "closest match, because the response to sustained purchases sums the effects of the "
        "earlier quarters. With the tax rule on, the "
        f"figure is {srp['2']:.2f}. With the Taylor rule and the tax rule it is "
        f"{taylor['2']:.2f}, but that is a different monetary regime.",
    )


def transfers_row() -> dict:
    own = multiplier("taylor", "srp", "transfers")
    peg = multiplier("peg", "exog", "transfers")
    return row(
        "transfers_multiplier_cbo",
        "held_out",
        round(own["1"], 4),
        "dollars of real GDP per dollar of transfers",
        benchmark(
            "range",
            low=0.36,
            high=1.52,
            source="Derived in docs/benchmarks.md from Congressional Budget Office (2015), "
            "Estimated Impact of the American Recovery and Reinvestment Act, and Whalen and "
            "Reichling (2015), CBO Working Paper 2015-02",
            locator="CBO Table 3, pp. 6-7, and Whalen and Reichling Table 2, as transcribed on "
            "6 November 2026",
            url="https://www.cbo.gov/publication/49958",
            approx=True,
        ),
        "results/benchmark_multipliers.json",
        "tests/test_benchmarks.py::test_committed_benchmark_grid_is_current",
        f"The value is below the range, {own['1']:.2f} against a low end of 0.36, but gets no "
        "verdict. The range is this repository's derivation, not a number CBO published, and the "
        "report could not be opened (cbo.gov returned HTTP 403). It is for transfers to "
        "individuals when the Federal Reserve responds as usual, year 1. The run uses the "
        "inertial Taylor rule and the surplus-ratio tax rule. The published range with no "
        "tightening is 0.4 to 2.1; the matching run, with the funds rate held and no offsetting "
        f"tax rise, gives {peg['1']:.2f}, also below. The Board's equations give transfer "
        "recipients the same propensity to spend as earners, which keeps the response small. "
        "Added on 25 December 2026 with its value known.",
    )


def tracking_row() -> dict:
    return row(
        "tracking_invariant",
        "by_construction",
        load("results/cross_validation.json")["tracking_max_abs"],
        "largest absolute gap, model units",
        benchmark(),
        "results/cross_validation.json",
        "tests/test_tracking.py::test_tracking_invariant",
        "Add-factors are set so that the unshocked model returns its input data. The same check "
        "passes on scrambled data, so this is a software check and is not validation.",
    )


def april_row() -> dict:
    core = {r["quarter"]: r for r in load(APRIL_RECORD)["rows"] if r["fred_id"] == "PCEPILFE"}
    q1, q2 = core["2026Q1"], core["2026Q2"]
    return row(
        "board_baseline_core_pce_miss",
        "internal_check",
        q1["error"],
        "pp, annualised quarterly rate, baseline minus outturn",
        benchmark(
            source="FRED PCEPILFE, snapshot of 4 August 2026",
            locator=APRIL_RECORD,
            url="https://fred.stlouisfed.org/series/PCEPILFE",
        ),
        APRIL_RECORD,
        "tests/test_backtest.py::test_frozen_april_record_core_pce_rows",
        f"2026Q1: the Board's April 2026 baseline had {q1['longbase']:.2f}% and the outturn, on "
        f"August 2026 data, was {q1['outturn']:.2f}%. The 2026Q2 gap was {q2['error']:.2f}pp. "
        "The baseline is the Board's published path and no equation of this model was solved, "
        "so this is not a forecast error of the model.",
    )


def build() -> dict:
    checks = [
        pyfrbus_row(),
        tightening_row(
            "tightening_100bp_core_pce",
            "picxfe_trough",
            -0.0345,
            "pp, annualised quarterly rate",
            "picxfe_trough",
            "Lowest core PCE inflation",
            f"On a four-quarter rate the figure is "
            f"{load('results/site_numbers.json')['core_pce_4q_trough']['value']:.4f}. ",
        ),
        tightening_row(
            "tightening_100bp_output_gap",
            "xgap2_trough",
            -0.4861,
            "pp",
            "xgap2_trough",
            "Lowest output gap",
        ),
        tightening_row(
            "tightening_100bp_unemployment",
            "lur_peak",
            LAFORTE_LUR,
            "pp",
            "lur_peak",
            "Highest unemployment rate",
            unemployment_note(),
        ),
        ramey_row(),
        cbo_row(),
        transfers_row(),
        tracking_row(),
        april_row(),
    ]
    return {
        "schema": 1,
        "model_id": "frb-us",
        "generator": "scripts/build_evaluation.py",
        "data_vintage": "LONGBASE October 2026 (Board data package of 13 October 2026)",
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true", help="compare with the committed file")
    args = p.parse_args(argv)
    text = json.dumps(build(), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"STALE {OUT.name}: run scripts/build_evaluation.py")
            return 1
        print(f"current {OUT.name}")
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

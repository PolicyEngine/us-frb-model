"""Fiscal multipliers on the closures the published benchmarks use.

The gated multipliers (tests/test_multipliers.py, scripts/scenario_sweep.py)
run under one closure: the inertial Taylor rule and the demo fiscal rule
``dfpsrp=1``, under which the trend personal tax rate ``trpt`` rises
*during* the stimulus to pull the federal surplus ratio back to target. The
published comparators use different closures (docs/benchmarks.md):

* CBO's ARRA multipliers (Feb 2015, Table 3) assume the Fed did not tighten
  in response to the stimulus.
* CBO's "Fed responds typically" demand path (Whalen & Reichling 2015,
  Table 2) assumes the usual monetary response and no tax offset.
* Coenen et al. (2010/2012) hold taxes unchanged during the stimulus and
  stabilise debt afterwards; monetary policy follows its rule or is held
  fixed for one or two years.

This script reruns the 8-quarter (2026Q3-2028Q2), 1%-of-baseline-GDP
purchases, transfers and personal-tax-rate experiments on a 2 x 2 grid:

    monetary  taylor  inertial Taylor rule (the default, dmpintay=1)
              peg     funds rate held on the baseline path (dmpex=1,
                      rfffix=baseline rff, set BEFORE init_trac)
    fiscal    srp     surplus-ratio rule active (dfpsrp=1, the demo setting)
              exog    trend tax rates exogenous (dfpex=1, dfpsrp=0) through
                      2031Q2, so nothing claws the stimulus back in-window

Units. The purchases shock and its multiplier are in chained federal-purchases
dollars (``egfe``). ``gtr`` and the tax shock are in GDP-deflator dollars. A
real dollar of ``egfe`` costs about 0.96 GDP-deflator dollars, so each purchases
row also records ``multiplier_per_gdp_deflator_dollar``: the same change in real
GDP over the change in nominal purchases (``egfen``) divided by the baseline
GDP deflator. The published multiplier is ``multiplier``.

and reports multipliers by year (mean delta xgdp over year N / mean delta
instrument over year N, year N being the Nth four quarters from the shock)
plus the year-1 mean moves in rff and trp that explain them. Taxes: ``trp`` is
exogenized, so the fiscal rule cannot act through it and the
srp/exog rows should be nearly identical (a check that the closure
switch does what it says).

About 12 init_trac + 12 solves; a few seconds, but take the heavy-job lock.

    uv run python scripts/benchmark_multipliers.py [--out DIR]

writes results/benchmark_multipliers.json and .md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

import scenarios  # noqa: E402

from frbus import Frbus, load_data  # noqa: E402

MODEL_XML = REPO / "vendor" / "pyfrbus_package" / "models" / "model.xml"
LONGBASE = REPO / "vendor" / "data_only_package" / "LONGBASE.TXT"

START = pd.Period(scenarios.START)
END = pd.Period(scenarios.END)
SHOCK_END = pd.Period(scenarios.SHOCK_END)
SIZE = 0.01  # share of baseline real GDP

INSTRUMENTS = ("purchases", "transfers", "taxes")
MONETARY = ("taylor", "peg")
FISCAL = ("srp", "exog")


def year_mean(series: pd.Series, year: int) -> float:
    return float(series.iloc[4 * (year - 1) : 4 * year].mean())


def run(
    longbase: pd.DataFrame, instrument: str, monetary: str, fiscal: str, paths: bool = False
) -> dict:
    model = Frbus(str(MODEL_XML))
    data = longbase.copy()
    w = slice(START, END)
    data.loc[w, "dfpdbt"] = 0
    if fiscal == "srp":
        data.loc[w, "dfpex"] = 0
        data.loc[w, "dfpsrp"] = 1
    else:
        data.loc[w, "dfpex"] = 1
        data.loc[w, "dfpsrp"] = 0
    if monetary == "peg":
        data.loc[w, "dmpintay"] = 0
        data.loc[w, "dmpex"] = 1
        data.loc[w, "rfffix"] = data.loc[w, "rff"]
    exo = {"purchases": ["egfe"], "transfers": [], "taxes": ["trp"]}[instrument]
    if exo:
        model.exogenize(exo)
    base = model.init_trac(START, END, data)
    adds = base.copy()
    s = slice(START, SHOCK_END)
    if instrument == "purchases":
        adds.loc[s, "egfe"] += SIZE * base.loc[s, "xgdp"]
    elif instrument == "transfers":
        adds.loc[s, "gtr_aerr"] += SIZE * base.loc[s, "xgdp"]
    else:
        # cut trp by the rate that is ex ante worth 1% of GDP in real revenue
        taxable = (base.loc[s, "ypn"] - base.loc[s, "gtn"]) / (base.loc[s, "pgdp"] / 100)
        adds.loc[s, "trp"] -= SIZE * base.loc[s, "xgdp"] / taxable
    sim = model.solve(START, END, adds)
    b, x = base.loc[w], sim.loc[w]
    drff = x["rff"] - b["rff"]
    if monetary == "peg":
        assert drff.abs().max() < 1e-10, f"peg moved rff by {drff.abs().max():.3e}"
    dx = x["xgdp"] - b["xgdp"]
    if instrument == "purchases":
        dinst = x["egfe"] - b["egfe"]
    elif instrument == "transfers":
        dinst = x["gtr"] - b["gtr"]
    else:
        dinst = pd.Series(0.0, index=dx.index)
        taxable = (b["ypn"] - b["gtn"]) / (b["pgdp"] / 100)
        dinst.loc[s] = (b.loc[s, "trp"] - x.loc[s, "trp"]) * taxable.loc[s]
    out = {
        "instrument": instrument,
        "monetary": monetary,
        "fiscal": fiscal,
        "multiplier": {n: year_mean(dx, n) / year_mean(dinst, n) for n in (1, 2)},
        "xgdp_pct_year_mean": {n: year_mean(100 * (x["xgdp"] / b["xgdp"] - 1), n) for n in (1, 2)},
        "drff_year1_pp": year_mean(drff, 1),
        "dtrp_year1_pp": 100 * year_mean(x["trp"] - b["trp"], 1),
        "dtrp_year2_pp": 100 * year_mean(x["trp"] - b["trp"], 2),
    }
    if instrument == "purchases":
        outlay = (x["egfen"] - b["egfen"]) / (b["pgdp"] / 100)
        out["multiplier_per_gdp_deflator_dollar"] = {
            n: year_mean(dx, n) / year_mean(outlay, n) for n in (1, 2)
        }
    if paths:  # quarterly deviations from the tracked baseline, for site exports
        out["paths"] = {
            "rff": drff,
            "xgdp_pct": 100 * (x["xgdp"] / b["xgdp"] - 1),
            "xgap2": x["xgap2"] - b["xgap2"],
            "lur": x["lur"] - b["lur"],
            "picxfe": x["picxfe"] - b["picxfe"],
            "pcxfe_level": (x["pcxfe"], b["pcxfe"]),
        }
    return out


def render(rows: list[dict]) -> str:
    out = [
        "# Fiscal multipliers by closure",
        "",
        "Generated by `scripts/benchmark_multipliers.py`; do not edit by hand. "
        f"8-quarter shocks ({START}-{SHOCK_END}) worth 1% of baseline real GDP, VAR "
        "expectations, LONGBASE October 2026. Multiplier = mean delta xgdp over the "
        "year / mean delta instrument over the same year, year 1 being the first four "
        "quarters of the shock. See "
        "docs/benchmarks.md for the published comparators. The October 2026 vintage "
        "has history through 2026Q2, so the shocks start in the first projected "
        "quarter (VALIDATION.md, \"Data vintage and the window\").",
        "",
        "| instrument | monetary | fiscal | year 1 | year 2 | xgdp yr 1 (%) | rff yr 1 (pp) | trp yr 1 (pp) | trp yr 2 (pp) |",  # noqa: E501
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        m = r["multiplier"]
        out.append(
            f"| {r['instrument']} | {r['monetary']} | {r['fiscal']} | {m[1]:.3f} | {m[2]:.3f} "
            f"| {r['xgdp_pct_year_mean'][1]:+.3f} | {r['drff_year1_pp']:+.3f} "
            f"| {r['dtrp_year1_pp']:+.3f} | {r['dtrp_year2_pp']:+.3f} |"
        )
    out += [
        "",
        "## Purchases on the GDP-deflator basis",
        "",
        "The purchases rows above divide by chained federal-purchases dollars; transfers and "
        "taxes are already in GDP-deflator dollars. The last two columns put purchases on that "
        "basis: the change in nominal purchases over the baseline GDP deflator.",
        "",
        "| monetary | fiscal | published, year 1 | published, year 2 "
        "| GDP-deflator dollars, year 1 | GDP-deflator dollars, year 2 |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        if r["instrument"] == "purchases":
            m, d = r["multiplier"], r["multiplier_per_gdp_deflator_dollar"]
            out.append(
                f"| {r['monetary']} | {r['fiscal']} | {m[1]:.3f} | {m[2]:.3f} "
                f"| {d[1]:.3f} | {d[2]:.3f} |"
            )
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=REPO / "results")
    args = p.parse_args(argv)
    longbase = load_data(str(LONGBASE))
    rows = [run(longbase, i, m, f) for i in INSTRUMENTS for m in MONETARY for f in FISCAL]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "benchmark_multipliers.json").write_text(json.dumps(rows, indent=2) + "\n")
    md = render(rows)
    (args.out / "benchmark_multipliers.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Why does a $10 oil shock move the price index ``pxb`` so little from 2026Q3?

In model.xml ``poil = poilr*pxb + poil_aerr`` and ``pxb = upxb*pgdp``, where
``pgdp = 100*xgdpn/xgdp``. Nominal GDP is ``xgdpn = .01*pxp*xp + ein - emn +
egfln + egsln``. A dearer barrel therefore moves ``pxb`` through two large,
opposite parts, each measured here as a percentage of nominal GDP:

* consumer prices: ``.01 * change in pxp * baseline xp``. It grows with the
  PERCENTAGE rise in the oil price;
* the import bill: ``-.01 * change in pmp * baseline emp``. It grows with the
  DOLLAR rise.

The rest is quantities and rounding in the split. This script

1. splits the impact effect of +$10 in one quarter for four start dates;
2. repeats 2026Q3 with the 2026Q1 oil price in the baseline, and 2026Q1 with
   the 2026Q3 price. ``poil``, ``poilr``, ``pmp`` and ``empn`` are scaled
   together and ``emn`` takes the change in ``empn``; nothing else changes;
3. re-solves the other VAR shocks of scripts/scenarios.py and the multiplier
   grid of scripts/benchmark_multipliers.py with the baseline oil price at its
   2026Q1 level in the whole window, to see which responses depend on it.

It changes baseline data only, never a coefficient, and nothing published.

    uv run python scripts/oil_shock_start_dates.py [--out DIR]

writes results/oil_shock_start_dates.{json,md}. 38 pairs of solves, under a
minute.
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

import benchmark_multipliers as bm  # noqa: E402
import scenarios  # noqa: E402

from frbus import Frbus, load_data  # noqa: E402

NOW, BEFORE = scenarios.START, "2026Q1"
STARTS = (BEFORE, NOW, "2028Q1", "2030Q1")
DOLLARS = 10.0
QUARTERS = 20
OTHER_SHOCKS = tuple(s for s in scenarios.SCENARIOS if s != "oil_price")


def with_oil_price(longbase: pd.DataFrame, quarters: slice, price: float) -> pd.DataFrame:
    """``longbase`` with baseline oil at ``price`` dollars in ``quarters``."""
    data = longbase.copy()
    factor = price / longbase.loc[quarters, "poil"]
    for v in ("poil", "poilr", "pmp", "empn"):
        data.loc[quarters, v] *= factor
    data.loc[quarters, "emn"] += data.loc[quarters, "empn"] - longbase.loc[quarters, "empn"]
    return data


def impact(model: Frbus, longbase: pd.DataFrame, start: str) -> dict:
    """First-quarter effect of +$10 on the oil price in ``start`` only."""
    q = pd.Period(start)
    end = q + QUARTERS - 1
    data = longbase.copy()
    scenarios.set_policy("oil_price", data, q, end)
    base = model.init_trac(q, end, data)
    adds = base.copy()
    adds.loc[q, "poil_aerr"] += DOLLARS
    b, x = base.loc[q], model.solve(q, end, adds).loc[q]
    pxb = 100 * (x["pxb"] / b["pxb"] - 1)
    consumer = (x["pxp"] - b["pxp"]) * b["xp"] / b["xgdpn"]
    imports = -(x["pmp"] - b["pmp"]) * b["emp"] / b["xgdpn"]
    return {
        "baseline_poil": float(b["poil"]),
        "poil_rise_pct": float(100 * (x["poil"] / b["poil"] - 1)),
        "pxb_pct": float(pxb),
        "consumer_prices_pct": float(consumer),
        "import_bill_pct": float(imports),
        "rest_pct": float(pxb - consumer - imports),
        "poil_above_shock_usd": float(x["poil"] - b["poil"] - DOLLARS),
        "xgdp_pct": float(100 * (x["xgdp"] / b["xgdp"] - 1)),
    }


def _largest(path: pd.Series) -> float:
    return float(path[path.abs().idxmax()])


def shock_responses(model: Frbus, longbase: pd.DataFrame, name: str) -> dict:
    """Largest move of each headline variable after a shock of scenarios.py."""
    start, end = pd.Period(scenarios.START), pd.Period(scenarios.END)
    data = longbase.copy()
    scenarios.set_policy(name, data, start, end)
    base = model.init_trac(start, end, data)
    adds = base.copy()
    scenarios.apply_shock(name, adds, start, end)
    b, x = base.loc[start:end], model.solve(start, end, adds).loc[start:end]
    return {
        "xgdp_pct": _largest(100 * (x["xgdp"] / b["xgdp"] - 1)),
        "xgap2_pp": _largest(x["xgap2"] - b["xgap2"]),
        "lur_pp": _largest(x["lur"] - b["lur"]),
        "picxfe_pp": _largest(x["picxfe"] - b["picxfe"]),
    }


def other_responses(model: Frbus, longbase: pd.DataFrame) -> dict:
    out = {name: shock_responses(model, longbase, name) for name in OTHER_SHOCKS}
    for i in bm.INSTRUMENTS:
        for m in bm.MONETARY:
            for f in bm.FISCAL:
                r = bm.run(longbase, i, m, f)["multiplier"]
                out[f"{i}, {m}, {f}"] = {f"multiplier_year{n}": r[n] for n in r}
    return out


def compute(longbase: pd.DataFrame) -> dict:
    model = Frbus(str(bm.MODEL_XML))
    price = {s: float(longbase["poil"][pd.Period(s)]) for s in (BEFORE, NOW)}

    def swapped(start: str, other: str) -> dict:
        q = pd.Period(start)
        return impact(model, with_oil_price(longbase, slice(q, q), price[other]), start)

    window = slice(pd.Period(scenarios.START), pd.Period(scenarios.END))
    return {
        "shock_usd": DOLLARS,
        "by_start": {s: impact(model, longbase, s) for s in STARTS},
        "counterfactuals": {
            f"{NOW}, oil price of {BEFORE}": swapped(NOW, BEFORE),
            f"{BEFORE}, oil price of {NOW}": swapped(BEFORE, NOW),
        },
        "other_responses": {
            "published_baseline": other_responses(model, longbase),
            f"oil_price_of_{BEFORE}": other_responses(
                model, with_oil_price(longbase, window, price[BEFORE])
            ),
        },
    }


def render(r: dict) -> str:
    published, low = r["other_responses"].values()
    out = [
        "# Impact of a $10 oil shock, by start date",
        "",
        "Generated by `scripts/oil_shock_start_dates.py`; do not edit by hand. October 2026 "
        "LONGBASE, VAR expectations. +$10 on `poil_aerr` in one quarter, effects in that "
        "quarter. The three parts add up to the change in `pxb`.",
        "",
        "| run | baseline oil ($) | oil price (%) | consumer prices (%) | import bill (%) "
        "| rest (%) | `pxb` (%) | oil price above +$10 ($) | real GDP (%) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, x in {**r["by_start"], **r["counterfactuals"]}.items():
        out.append(
            f"| {name} | {x['baseline_poil']:.2f} | {x['poil_rise_pct']:+.1f} "
            f"| {x['consumer_prices_pct']:+.3f} | {x['import_bill_pct']:+.3f} "
            f"| {x['rest_pct']:+.3f} | {x['pxb_pct']:+.3f} "
            f"| {x['poil_above_shock_usd']:+.4f} | {x['xgdp_pct']:+.4f} |"
        )
    out += [
        "",
        "## Other responses, with the baseline oil price changed",
        "",
        f"Shocks from {NOW}. The last column puts oil at its {BEFORE} price in the whole "
        "window. Shock rows give the largest move over the window; multiplier rows are "
        "instrument, monetary rule, fiscal rule.",
        "",
        "| response | measure | published baseline | lower oil price |",
        "|---|---|---|---|",
    ]
    for name, values in published.items():
        out += [f"| {name} | `{k}` | {v:+.4f} | {low[name][k]:+.4f} |" for k, v in values.items()]
    return "\n".join([*out, ""])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=REPO / "results")
    args = p.parse_args(argv)
    r = compute(load_data(str(bm.LONGBASE)))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "oil_shock_start_dates.json").write_text(json.dumps(r, indent=2) + "\n")
    (args.out / "oil_shock_start_dates.md").write_text(render(r))
    print(render(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())

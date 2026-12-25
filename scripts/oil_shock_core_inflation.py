"""Why does core PCE inflation fall slightly after an oil price rise?

The shock is ``oil_price`` of scripts/scenarios.py: +$10 a barrel for four
quarters from the start of the window, VAR expectations.

``picxfe`` (core PCE inflation) and its expectation ``zpicxfe`` are linear in
their drivers, so the change in ``picxfe`` is an exact sum of one part per
driver. Each part is the recursion solved with that driver's change alone,
which also gives it its share of the inflation it passes on through the lags.
The residual against the model's own solve is reported and tested.

    uv run python scripts/oil_shock_core_inflation.py [--out DIR]

writes results/oil_shock_core_inflation.{json,md}. One pair of solves.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

import benchmark_multipliers as bm  # noqa: E402
import scenarios  # noqa: E402

from frbus import Frbus, load_data  # noqa: E402

#: part -> what it is, in the order of the table
PARTS = {
    "slack": "weaker economy (output gap and unemployment)",
    "price_gap": "actual consumer prices above the level firms aim for",
    "wages": "wage growth",
    "productivity": "trend productivity and hours",
    "interest_rates": "interest rates",
    "long_run_expectations": "long-run inflation expectations",
    "unit_labour_cost_gap": "actual wages against their target",
}


def coefficients() -> dict[str, float]:
    text = Path(bm.MODEL_XML).read_text()
    pairs = re.findall(
        r"<cf_name>(y_z?picxfe\(\d+\))</cf_name>\s*<cf_value>(.*?)</cf_value>", text, re.S
    )
    return {name: float(value) for name, value in pairs}


def compute(longbase: pd.DataFrame) -> dict:
    start, end = pd.Period(scenarios.START), pd.Period(scenarios.END)
    model = Frbus(str(bm.MODEL_XML))
    data = longbase.copy()
    scenarios.set_policy("oil_price", data, start, end)
    base = model.init_trac(start, end, data)
    adds = base.copy()
    scenarios.apply_shock("oil_price", adds, start, end)
    sim = model.solve(start, end, adds)

    c = coefficients()
    own = {i: c[f"y_picxfe({i})"] for i in range(1, 4)}
    z = {i: c[f"y_zpicxfe({i})"] for i in range(1, 24)}
    window = pd.period_range(start, end, freq="Q")
    index = pd.period_range(start - 4, end, freq="Q")

    def change(name: str, log: bool = False) -> pd.Series:
        a, b = sim[name], base[name]
        return (np.log(a) - np.log(b) if log else a - b).reindex(index).fillna(0.0)

    def lags(series: pd.Series, first: int, count: int = 4) -> pd.Series:
        return sum(z[first + k] * series.shift(k + 1).fillna(0.0) for k in range(count))

    def lag(series: pd.Series) -> pd.Series:
        return series.shift(1).fillna(0.0)

    gap = change("qpcnia", log=True) - change("pcnia", log=True)
    wage_gap = change("qpl", log=True) - change("pl", log=True)
    slack = change("lur") - change("lurnat")
    ptr = change("ptr")
    none = pd.Series(0.0, index)
    # part -> (in the picxfe equation itself, in the zpicxfe equation)
    direct = {
        "slack": (none, lags(change("xgap2"), 13) + lags(slack, 22, 2)),
        "price_gap": (own[2] * 400 * lag(gap), z[19] * lag(gap)),
        "wages": (none, lags(change("pieci"), 5)),
        "productivity": (none, z[21] * lag(change("hlprdt") - 400 * change("huqpct"))),
        "interest_rates": (none, lags(change("rff"), 9) + z[17] * lag(change("rtr"))),
        "long_run_expectations": ((1 - own[3]) * (1 - own[1]) * lag(ptr), z[18] * lag(ptr)),
        "unit_labour_cost_gap": (none, z[20] * lag(wage_gap)),
    }

    def recursion(in_equation: pd.Series, in_expectation: pd.Series) -> pd.Series:
        path = none.copy()
        for t in window:
            expected = in_expectation[t] + sum(z[k] * path[t - k] for k in range(1, 5))
            path[t] = (own[1] * path[t - 1] + own[3] * expected + in_equation[t]) / (
                1 + own[1] * own[3]
            )
        return path

    parts = pd.DataFrame({k: recursion(*direct[k]) for k in PARTS}).loc[window]
    actual = change("picxfe").loc[window]
    trough = actual.idxmin()

    def pct(name: str) -> dict:
        path = 100 * change(name, log=True).loc[window]
        return {str(t): float(path[t]) for t in window[:8]}

    return {
        "scenario": "oil_price",
        "window": [str(start), str(end)],
        "picxfe_pp": {str(t): float(actual[t]) for t in window[:8]},
        "trough_quarter": str(trough),
        "trough_pp": float(actual[trough]),
        "parts_at_trough_pp": {k: float(parts.loc[trough, k]) for k in PARTS},
        "parts_pp": {k: {str(t): float(parts.loc[t, k]) for t in window[:8]} for k in PARTS},
        "largest_residual_pp": float((parts.sum(axis=1) - actual).abs().max()),
        "consumer_prices_pct": pct("pcnia"),
        "desired_consumer_prices_pct": pct("qpcnia"),
        "picnia_first_quarter_pp": float(change("picnia")[start]),
        "xgdp_pct": pct("xgdp"),
    }


def render(r: dict) -> str:
    quarters = list(r["picxfe_pp"])[1:6]
    lines = [
        "# Why core PCE inflation falls slightly after an oil price rise",
        "",
        "Generated by `scripts/oil_shock_core_inflation.py`. +$10 a barrel for four quarters "
        f"from {r['window'][0]}, VAR expectations, inertial Taylor rule, surplus-ratio tax rule. "
        "Thousandths of a percentage point, annualised quarterly inflation. The parts sum to "
        "the model's own response.",
        "",
        "| part | " + " | ".join(quarters) + " |",
        "|---|" + "---|" * len(quarters),
    ]
    for k, text in PARTS.items():
        cells = " | ".join(f"{1000 * r['parts_pp'][k][q]:.2f}" for q in quarters)
        lines.append(f"| {text} | {cells} |")
    cells = " | ".join(f"{1000 * r['picxfe_pp'][q]:.2f}" for q in quarters)
    lines += [f"| **core PCE inflation** | {cells} |", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=REPO / "results")
    args = ap.parse_args(argv)
    r = compute(load_data(str(bm.LONGBASE)))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "oil_shock_core_inflation.json").write_text(json.dumps(r, indent=2) + "\n")
    (args.out / "oil_shock_core_inflation.md").write_text(render(r))
    print(render(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

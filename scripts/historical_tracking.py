"""FRB/US against US history: eight-quarter solutions from every quarter.

The rules are in docs/historical-tracking.md and were fixed before the run.

    uv run python scripts/historical_tracking.py

writes results/historical_tracking.{json,md}.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from frbus import Frbus, load_data  # noqa: E402
from frbus.exceptions import FrbusError  # noqa: E402

MODEL_XML = REPO / "vendor" / "pyfrbus_package" / "models" / "model.xml"
LONGBASE = REPO / "vendor" / "data_only_package" / "LONGBASE.TXT"
OUT = REPO / "results" / "historical_tracking"

FIRST = pd.Period("1975Q1")
LAST_DATA = pd.Period("2026Q2")  # last quarter of history in this LONGBASE
H = 8
HORIZONS = (4, 8)
VARIABLES = {
    "gdp_growth": "Real GDP growth",
    "unemployment": "Unemployment rate",
    "core_pce": "Core PCE inflation",
    "treasury_10y": "10-year Treasury yield",
}
RUNS = {"equations": "Main run", "adjusted": "Second run"}


def outcomes(path: pd.DataFrame, s: pd.Period, h: int) -> dict[str, float]:
    """Outcome after h quarters; s is the first solved quarter."""
    end = s + h - 1
    return {
        "gdp_growth": 400 / h * math.log(path.at[end, "xgdp"] / path.at[s - 1, "xgdp"]),
        "unemployment": path.at[end, "lur"],
        "core_pce": 100 * (path.at[end, "pcxfe"] / path.at[end - 4, "pcxfe"] - 1),
        "treasury_10y": path.at[end, "rg10"],
    }


def naive(data: pd.DataFrame, s: pd.Period) -> dict[str, float]:
    last = s - 1
    first = max(last - 40, data.index[0])
    n = (last - first).n
    return {
        "gdp_growth": 400 / n * math.log(data.at[last, "xgdp"] / data.at[first, "xgdp"]),
        "unemployment": data.at[last, "lur"],
        "core_pce": 100 * (data.at[last, "pcxfe"] / data.at[last - 4, "pcxfe"] - 1),
        "treasury_10y": data.at[last, "rg10"],
    }


def last_value(data: pd.DataFrame, s: pd.Period) -> dict[str, float]:
    """Regressor of the second simple rule."""
    out = naive(data, s)
    out["gdp_growth"] = 100 * math.log(data.at[s - 1, "xgdp"] / data.at[s - 5, "xgdp"])
    return out


def dm_hln(e1: np.ndarray, e2: np.ndarray, h: int) -> float:
    d = e1**2 - e2**2
    n = len(d)
    c = d - d.mean()
    gammas = [float(c[k:] @ c[: n - k]) / n for k in range(h)]
    var = (gammas[0] + 2 * sum(gammas[1:])) / n
    if var <= 0:
        return float("nan")
    stat = d.mean() / math.sqrt(var) * math.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    return float(2 * stats.t.sf(abs(stat), n - 1))


def solve_all() -> tuple[pd.DataFrame, list[str]]:
    data = load_data(str(LONGBASE)).loc[:LAST_DATA].copy()
    model = Frbus(str(MODEL_XML))
    data["dmpintay"] = 0.0
    data["dmpex"] = 1.0
    data["rfffix"] = data["rff"]
    tracked = model.init_trac(FIRST - H, LAST_DATA, data)
    trac = [f"{v}_trac" for v in model.endo_names]
    zero = tracked.copy()
    zero[trac] = 0.0
    rows, failed = [], []
    for s in pd.period_range(FIRST, LAST_DATA - H + 1, freq="Q"):
        window = pd.period_range(s, s + H - 1, freq="Q")
        adj = zero.copy()
        adj.loc[window, trac] = tracked.loc[s - H : s - 1, trac].mean().to_numpy()
        paths = {}
        for run, frame in (("equations", zero), ("adjusted", adj)):
            try:
                paths[run] = model.solve(s, s + H - 1, frame)
            except FrbusError as exc:
                failed.append(f"{s} {run}: {type(exc).__name__}")
        nv, lv = naive(data, s), last_value(data, s)
        for h in HORIZONS:
            actual = outcomes(data, s, h)
            solved = {r: outcomes(p, s, h) for r, p in paths.items()}
            for v in VARIABLES:
                rows.append(
                    {"start": s, "h": h, "variable": v, "actual": actual[v],
                     "naive": nv[v], "last": lv[v],
                     **{r: solved[r][v] if r in solved else np.nan for r in RUNS}}
                )
    df = pd.DataFrame(rows)
    df["regression"] = np.nan
    for _, g in df.groupby(["variable", "h"]):
        x = np.column_stack([np.ones(len(g)), g["last"]])
        coef, *_ = np.linalg.lstsq(x, g["actual"], rcond=None)
        df.loc[g.index, "regression"] = x @ coef
    return df, failed


def samples(df: pd.DataFrame) -> dict[str, pd.Series]:
    year = df["start"].map(lambda p: p.year)
    end = pd.Series([s + h - 1 for s, h in zip(df["start"], df["h"], strict=True)], index=df.index)
    covid = (df["start"] <= pd.Period("2021Q4")) & (end >= pd.Period("2020Q1"))
    return {
        "all": pd.Series(True, index=df.index),
        "without_covid": ~covid,
        "1975-1984": year <= 1984,
        "1985-2007": (year >= 1985) & (year <= 2007),
        "2008_on": year >= 2008,
    }


def build() -> dict:
    df, failed = solve_all()
    cells = []
    for name, mask in samples(df).items():
        for (v, h), g in df[mask].dropna().groupby(["variable", "h"], sort=False):
            for run in RUNS:
                e = (g[run] - g["actual"]).to_numpy()
                cell = {"sample": name, "variable": v, "h": int(h), "run": run, "n": len(g),
                        "rmse": float(np.sqrt((e**2).mean())), "mean_error": float(e.mean())}
                for rule in ("naive", "regression"):
                    b = (g[rule] - g["actual"]).to_numpy()
                    ratio = cell["rmse"] / float(np.sqrt((b**2).mean()))
                    p = dm_hln(e, b, int(h))
                    clear = p < 0.05
                    cell[f"ratio_{rule}"] = ratio
                    cell[f"p_{rule}"] = None if math.isnan(p) else p
                    cell[f"reading_{rule}"] = (
                        "no clear difference" if not clear else "better" if ratio < 1 else "worse"
                    )
                cells.append(cell)
    starts = df["start"]
    return {
        "rules": "docs/historical-tracking.md",
        "starts": [str(starts.min()), str(starts.max())],
        "n_starts": int(starts.nunique()),
        "failed_solves": failed,
        "cells": cells,
    }


def render(doc: dict) -> str:
    out = [
        "# FRB/US against US history", "",
        "Generated by `scripts/historical_tracking.py`; do not edit by hand. Rules, and why "
        "this is not a forecast test: `docs/historical-tracking.md`.", "",
        f"{doc['n_starts']} start dates, {doc['starts'][0]} to {doc['starts'][1]}. "
        f"Failed solves: {len(doc['failed_solves'])}. A ratio below 1 means FRB/US has the "
        "smaller error. Mean error is solved minus actual, in percentage points.", "",
    ]
    for sample in dict.fromkeys(c["sample"] for c in doc["cells"]):
        out += [f"## {sample.replace('_', ' ')}", "",
                "| Run | Variable | Quarters | n | RMSE | Mean error | vs naive | vs regression |",
                "|---|---|--:|--:|--:|--:|---|---|"]
        for c in doc["cells"]:
            if c["sample"] != sample:
                continue
            f = lambda r: f"{c['ratio_' + r]:.2f}, {c['reading_' + r]}"  # noqa: E731, B023
            out.append(f"| {RUNS[c['run']]} | {VARIABLES[c['variable']]} | {c['h']} | {c['n']} | "
                       f"{c['rmse']:.2f} | {c['mean_error']:+.2f} | "
                       f"{f('naive')} | {f('regression')} |")
        out.append("")
    return "\n".join(out)


def _round(x):
    if isinstance(x, float):
        return float(f"{x:.6g}")
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    return [_round(v) for v in x] if isinstance(x, list) else x


def main() -> int:
    doc = _round(build())
    files = {OUT.with_suffix(".json"): json.dumps(doc, indent=1) + "\n",
             OUT.with_suffix(".md"): render(doc)}
    for path, text in files.items():
        path.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

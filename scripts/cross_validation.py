"""Record how close the solver is to the Board's pyfrbus, and the tracking residual.

Solves the four scenarios of scripts/scenarios.py and compares all endogenous
variables with the committed pyfrbus references in tests/data (the comparison
tests/test_shock.py gates), then solves the unshocked tracked baseline.

The gaps sit at solver-tolerance scale (about 1e-8) and differ between
machines, so the committed file is a record of one run. The gate is
tests/test_shock.py; tests/test_evaluation.py re-solves and requires both the
committed and the fresh gaps to be inside its unchanged tolerance.

    uv run python scripts/cross_validation.py [--out DIR]

writes results/cross_validation.json. Eight solves, a few seconds.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

import scenarios  # noqa: E402

from frbus import Frbus, load_data  # noqa: E402

MODEL_XML = REPO / "vendor" / "pyfrbus_package" / "models" / "model.xml"
LONGBASE = REPO / "vendor" / "data_only_package" / "LONGBASE.TXT"
DATA = REPO / "tests" / "data"
START, END = pd.Period(scenarios.START), pd.Period(scenarios.END)


def reference(name: str) -> Path:
    window = f"{scenarios.START}_{scenarios.END}".lower()
    middle = "" if name == "monetary" else f"{name}_"
    return DATA / f"vendor_shock_{middle}{window}.csv"


def _sig(x: float) -> float:
    return float(f"{x:.1e}")


def compute(longbase: pd.DataFrame) -> dict:
    model = Frbus(str(MODEL_XML))
    out: dict = {"window": [scenarios.START, scenarios.END], "scenarios": {}}
    for name in scenarios.SCENARIOS:
        data = longbase.copy()
        scenarios.set_policy(name, data, START, END)
        adds = model.init_trac(START, END, data)
        scenarios.apply_shock(name, adds, START, END)
        sim = model.solve(START, END, adds)
        vendor = load_data(str(reference(name)))
        gap = (sim.loc[START:END, vendor.columns] - vendor).abs().to_numpy()
        if gap.shape != vendor.shape or not np.isfinite(gap).all():
            raise ValueError(f"{name}: comparison is not complete")
        rel = gap / np.maximum(np.abs(vendor.to_numpy()), 1e-8)
        out["scenarios"][name] = {
            "reference": str(reference(name).relative_to(REPO)),
            "variables": vendor.shape[1],
            "quarters": vendor.shape[0],
            "max_abs": _sig(gap.max()),
            "max_rel": _sig(rel.max()),
        }
    base = model.init_trac(START, END, longbase)
    sim = model.solve(START, END, base)
    names = model.endo_names
    err = (sim.loc[START:END, names] - base.loc[START:END, names]).abs().to_numpy()
    out["tracking_max_abs"] = _sig(err.max())
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=REPO / "results")
    args = p.parse_args(argv)
    text = json.dumps(compute(load_data(str(LONGBASE))), indent=2) + "\n"
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "cross_validation.json").write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

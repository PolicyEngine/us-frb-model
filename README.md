# frbus — a modern Python implementation of FRB/US

A from-scratch, modern (numpy/scipy/sympy, Python 3.11+) implementation of the
Federal Reserve Board's **FRB/US** macroeconomic model, with VAR
(backward-looking) expectations by default and opt-in model-consistent
expectations (see below).

## Provenance

The model itself — the equation system (`model.xml`), the data vintage
(`LONGBASE.TXT`), the reference implementation (`pyfrbus`), and the model
documentation — is published by the Federal Reserve Board in the **public
domain** (see `vendor/pyfrbus_package/LICENSE`). The raw materials are kept
unmodified under `vendor/` (see `vendor/README.md`). This package is an
independent reimplementation that follows pyfrbus semantics exactly and is
validated against it (see `VALIDATION.md`).

**Data vintage.** The bundled `LONGBASE.TXT` is the Board's October 2026
vintage (data package of 13 October 2026), with history through 2026Q2. The
published experiments shock in 2026Q3, the first projected quarter, and run to
2031Q2. Until 24 December 2026 they shocked in 2026Q1.

## Install

```bash
uv venv && uv pip install -e ".[dev]"
```

## Quickstart

```python
import pandas as pd
from frbus import Frbus, load_data

data = load_data("vendor/data_only_package/LONGBASE.TXT")
model = Frbus("vendor/pyfrbus_package/models/model.xml")

start, end = pd.Period("2026Q3"), pd.Period("2031Q2")

# Fiscal-policy configuration used by the Fed's demos
data.loc[start:end, "dfpdbt"] = 0
data.loc[start:end, "dfpsrp"] = 1

# Add-factor the model so it reproduces the baseline exactly
with_adds = model.init_trac(start, end, data)

# 100bp monetary policy shock
with_adds.loc[start, "rffintay_aerr"] += 1
sim = model.solve(start, end, with_adds)

print((sim.loc[start:end, "xgdp"] / with_adds.loc[start:end, "xgdp"] - 1) * 100)
```

A runnable version is in `examples/monetary_policy_shock.py`. In a wheel
install (no repo checkout), use `frbus.data.default_model_path()` and
`default_data_path()` for the bundled `model.xml` and `LONGBASE.TXT`.

## What is implemented

- Parsing of `model.xml`: variables, equations, per-equation coefficients,
  endogenous/exogenous classification (VAR "standard" equations).
- `LONGBASE.TXT` loading into a pandas DataFrame with a quarterly PeriodIndex.
- Per-period damped Newton solver on the full simultaneous system with an
  analytic sparse Jacobian (sympy differentiation, scipy sparse LU).
- `Frbus(path)`, `.init_trac(start, end, data)`, `.solve(start, end, data)`,
  `.exogenize([...])` — mirroring the essentials of pyfrbus's `Frbus` class.
- Opt-in model-consistent expectations: `Frbus(path, mce="mcap")` (financial
  markets), `"wp"` (wage-price), `"mcap+wp"` or `"all"`, as in pyfrbus. The
  default stays VAR expectations. MCE solves stack the whole window in one
  sparse Newton solve (`src/frbus/mce.py`), with terminal values for leads
  past `end` read from the input data. Newton stops on the step (`xtol`) or,
  for MCE only, on the stacked residual (`ftol`, 1e-8) followed by one more
  Newton step; `ConvergenceError` otherwise. All four modes are gated against
  the Board's pyfrbus on a 100bp shock, all 284 variables x 20 quarters, at
  < 1e-6 (observed 7.1e-10 to 9.7e-9; tests/test_mce.py, VALIDATION.md Test 5).
  Against the Board's published MCE ping (Laforte 2018, Fig. 11) from its own
  2020Q1 start, the output gap and unemployment are 0.92× and 0.95× the
  figure and core PCE 1.15×. The
  results in `results/expectations_comparison.md`,
  `results/expectations_matched_closures.md` and
  `results/episode_2022_tightening_mce_*.md` compare VAR and MCE.
  `mcontrol` is out of scope.
- Stochastic simulation: `Frbus.stochsim()` and `.stochsim_bands()`
  (seeded residual bootstrap, `src/frbus/uncertainty.py`) give percentile
  bands around a deterministic solve.

## Validation

**For the site:** `results/site_responses.{json,md}` (from
`scripts/site_responses.py`) has the quarter-by-quarter funds rate, real GDP,
unemployment, output gap and core PCE responses for the 100bp monetary,
purchases, transfers and tax experiments, plus a scorecard of every headline
against its band, which is published or this repo's own as labelled. `tests/test_site_responses.py` keeps it in step
with the model and the other results files.

See `VALIDATION.md` for full tables. Summary, in order of how much each one
actually tells you:

- **Cross-validation (the real evidence).** Five shock scenarios — monetary,
  fiscal `egfe`, tax `trp`, a non-inertial Taylor variant, and oil held $10
  higher for four quarters — agree with the
  Fed's own pyfrbus across all 284 endogenous variables and 20 quarters to
  3.1e-8 abs / 1.5e-8 rel at worst on the October 2026 data (monetary 1.0e-8
  abs; fiscal 1.3e-8, tax 1.1e-8, Taylor variant 3.1e-8, oil 1.9e-8; `VALIDATION.md`
  Tests 2 and 2a). The exact values vary between machines and dependency
  versions at this scale, all far inside the 1e-6 gate. For scale, the Board's
  own pyfrbus 1.0.0 and 1.1.1 releases differ from *each other* by 1.4e-8 on
  the monetary shock (measured on the 2026Q1 window), so this is the same order as the reference
  implementation's own noise floor.
- **Fiscal multipliers.** Purchases and tax cuts lie inside the gates in
  `VALIDATION.md` Test 4, and purchases lie inside CBO's converted ranges
  (`docs/benchmarks.md`; CBO's figures were transcribed on 6 November 2026 and
  not re-checked on 25 December): purchases 0.74 in year 1 under the
  inertial Taylor rule and 0.93 in year 2 with the funds rate pegged; tax cuts
  0.22 in year 1. The rule × horizon grid is ordered as theory requires.
  **The 0.74 is for a 1%-of-GDP rise and is size-dependent:** the same model
  gives about 0.82 for small shocks and 0.92 for a 1%-of-GDP cut, because GDP
  aggregates component growth in logs (issue #11). It is also per chained dollar
  of federal purchases. Per GDP-deflator dollar, the unit transfers and taxes
  use, purchases give 0.77 in year 1 and 0.68 in year 2 (published: 0.74 and
  0.66), or 0.82 and 0.95 with the funds rate pegged (published: 0.78 and 0.93).
  No reading changes. Transfers give 0.28–0.32 in year
  1: 0.28 under the inertial Taylor rule with the surplus rule on, 0.32 with
  the funds rate pegged and the fiscal rule off. Both are below purchases and
  below every matched published benchmark (`docs/benchmarks.md`; issue #13).
- **Monetary policy, against the Fed's own published runs.** For a 100bp
  funds-rate shock the output-gap trough (−0.50pp) sits between the 2014 FEDS
  Note (−0.4) and the 2013 price–wage note (≈ −0.53). Core inflation falls by
  0.034pp at the trough on both inflation concepts, matching the Board's
  post-2018 model (Laforte 2018, −0.0345pp); the −0.08pp in the 2013–14
  notes is the pre-2018 vintage (issue #14). After a fiscal shock ends, output undershoots by about
  45% of the peak as the funds rate comes back.
- **Tracking invariant.** After `init_trac`, solving the baseline reproduces
  LONGBASE to 7.3e-12 (one ulp on a level of order 1e4). **This is an identity, not a validation result** —
  `init_trac` defines the add-factors as minus the residuals at the input
  data, so it holds for *any* input; the repo gates a scrambled-baseline
  version of the same test to keep that honest. Do not cite it as agreement
  with the Fed's data.

Nothing here is a forecast evaluation. LONGBASE is the Board's illustrative
baseline, not a Fed forecast, and no pseudo-out-of-sample accuracy of any kind
is established for this model. The LONGBASE backtest in `VALIDATION.md`
scores the October 2026 vintage's first projected quarter, 2026Q3: close on
unemployment and the funds rate, GDP growth under-projected by 1.23pp (2.14%
against 3.37%) and core PCE inflation over-projected by 0.80pp (3.27% against
2.47%, annualized q/q). The April 2026 vintage under-projected core PCE by
1.65pp in 2026Q1 and 0.65pp in 2026Q2 (`backtests/longbase_2026-04_vs_outturns.md`).
About 0.5pp of the 2026Q1 gap is later revision of the outturn, and the rest is
a residual of the core PCE price equation in that quarter, not a response to
the equation's inputs (`VALIDATION.md`, "What drives the −1.65pp").
Both are properties of the Fed's baseline data, not of this implementation.

## Results

Every file in `results/` and `backtests/` is generated by a script and none is
edited by hand. Each `results/*.json` has a check, run on every PR, that it
is what the code produces now. The long stacked solves (the MCE and
expectations outputs, `laforte_vintage_check.json`) are
re-run by the `long-solve-currentness` CI job and compared whole: JSON
structure, floats to 1e-6, markdown as text
(`scripts/check_results_current.py`; the job uploads the fresh files). The
others have a test that recomputes them: the sweep, inflation transmission and
the site files in full, the multiplier grid on its multipliers and the VAR
episode on its quarterly paths. Those tests do not compare the rendered
markdown.

| file | script | what it is |
|---|---|---|
| `results/site_numbers.json` | `scripts/site_numbers.py` | 100bp-shock numbers the PolicyEngine Macro site quotes |
| `results/benchmark_multipliers.{json,md}` | `scripts/benchmark_multipliers.py` | purchases, transfers and tax multipliers by monetary rule and fiscal closure |
| `results/scenario_sweep.{json,md}` | `scripts/scenario_sweep.py` | shock sizes and signs: linearity, symmetry, reversion |
| `results/inflation_transmission.{json,md}` | `scripts/inflation_transmission.py` | channel shut-offs, NKPC vintages, the transfers-to-consumption chain |
| `results/episode_2022_tightening*.{json,md}` | `scripts/episode_2022_tightening.py [--mce]` | the 2022–23 tightening counterfactual, VAR and MCE |
| `results/expectations_comparison.{json,md}`, `results/expectations_matched_closures.{json,md}` | `scripts/expectations_comparison.py [--matched]` | VAR against MCE on the headline experiments |
| `results/laforte_vintage_check.json` | `scripts/laforte_vintage_check.py` | the MCE ping against Laforte (2018) Fig. 11 by start date and coefficient vintage |
| `results/unemployment_start_date.{json,md}` | `scripts/unemployment_start_date.py` | why the unemployment response to a 100bp shock depends on the start date |
| `results/oil_shock_core_inflation.{json,md}` | `scripts/oil_shock_core_inflation.py` | why core inflation falls slightly after a $10 oil shock |
| `results/oil_shock_start_dates.{json,md}` | `scripts/oil_shock_start_dates.py` | why the effect of a $10 oil shock depends on the baseline oil price |
| `results/cross_validation.json` | `scripts/cross_validation.py` | largest gaps to pyfrbus on the five VAR shocks |
| `results/evaluation.json` | `scripts/build_evaluation.py` | rows for the PolicyEngine Macro evaluation page, built from the files above |
| `results/site_responses.{json,md}` | `scripts/site_responses.py` | quarterly responses and the benchmark scorecard for the site |
| `backtests/longbase_vs_outturns.{json,md}` | `scripts/backtest_longbase.py [--fetch]` | LONGBASE's first projected quarter against FRED (report, not a gate); the April 2026 record is frozen alongside |
| `backtests/longbase_2026-04_vs_outturns_rev-2026-10.{json,md}` | `scripts/score_april_revised.py` | the April 2026 baseline scored again on revised data |

Run any script with `uv run python scripts/<name>.py`.

## Limits

- **Not a forecast.** LONGBASE is the Board's illustrative baseline, not a Fed
  forecast, and this repo establishes no forecast accuracy.
- **VAR expectations by default.** MCE is opt-in; `mcontrol` (trajectory
  targeting) is not implemented, and there is no bridge from a policy reform
  to model variables.
- **Small inflation response.** A 100bp shock moves core PCE by −0.034pp at
  the trough, as in the Board's own simulation of the current model (Laforte
  2018). Conclusions that depend on inflation should say so.
- **Transfers** carry the same MPC as labour income (hand-to-mouth share
  0.31), so the transfers multiplier (0.28–0.32) is below every matched
  published benchmark (`docs/benchmarks.md`).
- **Unemployment response.** The 100bp unemployment peak is 1.28 times the
  Board's published figure from 2026Q3, and 1.04 times from the Board's own
  2020Q1 start. `VALIDATION.md` explains why it depends on the start date.
- **No floors.** Large counterfactuals can push unemployment out of the
  model's estimation range (the 2022 episode's counterfactual A reaches
  negative unemployment in 2025; only 2022–23 should be read).

## Pins

| artifact | version | sha256 |
|---|---|---|
| `model.xml` | FRB/US January 2021 release (pyfrbus 1.0.0; byte-identical in pyfrbus 1.1.1) | `3227f4d2…` |
| `LONGBASE.TXT` | October 2026 vintage (Board data package of 13 Oct 2026) | `c023c739…` |
| pyfrbus reference | 1.0.0, vendored (`vendor/pyfrbus_package`); 1.1.1 cross-checked | — |

Full hashes are in `vendor/manifest.json`, checked by
`scripts/check_artifact_manifest.py` and `tests/test_artifact_manifest.py`.

## Development

```bash
uv run --extra dev pytest            # fast suite (CI: test job)
uv run --extra dev pytest -m slow    # multiplier gates, MCE vs pyfrbus, results-are-current
uv run python scripts/check_results_current.py   # long-solve results vs a fresh solve (heavy: leave it to CI)
uv run --extra dev ruff check src tests examples scripts
```

Heavy checks (regenerating the pyfrbus references) run on GitHub Actions; see
`VALIDATION.md`, "How this is enforced in CI".

## License

Code in this repository is released under the [MIT License](LICENSE). Original text and figures are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with attribution to PolicyEngine. Third-party data and materials keep their own terms.

# Validation

This implementation is validated against the Federal Reserve's own `pyfrbus`
(vendor/pyfrbus_package) and the October 2026 LONGBASE data vintage (the Board's
data package of 13 October 2026; `vendor/README.md`). Tests 1–4
and the scenario sweep use the VAR (backward-looking expectations) model over
**2026Q3–2031Q2** with the standard demo fiscal configuration
(`dfpdbt = 0`, `dfpsrp = 1` where shocked). Test 5 covers the opt-in
model-consistent expectations solve.

**Data vintage and the window.** The October 2026 vintage's history runs
through 2026Q2 (`HISTDATA.TXT`), so every shock starts in the first projected
quarter, 2026Q3. One pair of constants in `scripts/scenarios.py` sets the
window for the tests, the pyfrbus references and `results/`. Until 24 December
2026 the window was 2026Q1–2030Q4, which started two quarters inside the
history. The move changed no equation, coefficient or tolerance. It moved the
year-1 purchases multiplier from 0.747 to 0.737, the 100bp unemployment peak
from 0.276 to 0.281pp and the real GDP trough from −0.555% to −0.552%.
"Year N" below means the Nth four quarters from the shock, which is no longer
a calendar year. Where a figure is still from the 2026Q1 window or from the
April 2026 vintage, it says so.

Tests 1–3 run as pytest gates (`tests/test_tracking.py`, `tests/test_shock.py`).

`results/evaluation.json` holds this repository's rows for the evaluation page
of PolicyEngine Macro: values, benchmarks and conditions, with no verdict.
`scripts/build_evaluation.py` builds it from committed results, and CI runs it
with `--check`.

## Test 1 — tracking invariant (hard gate, but see the caveat)

After `init_trac`, solving the baseline reproduces LONGBASE for all 284
endogenous variables to **7.3e-12** (1.2e-15 relative).

| metric | value | gate |
|---|---|---|
| max abs error, all endos × 20 quarters | 7.3e-12 | < 1e-8 |
| max relative error | 1.2e-15 | < 1e-10 |

Worst variables (max abs error): wps 7.3e-12 (a level of order 1e4, so this is
one ulp), yhpntn 2.3e-13, yhpgap 1.8e-15. (April 2026 vintage: 5.6e-17, in
frs10 and fpi10.)

### What this number does and does not mean

**It is not evidence that the model agrees with the Fed's data, and it must
not be quoted as if it were.** The agreement is true by construction:

1. `init_trac` sets each equation's add-factor to *minus that equation's
   residual evaluated at the input data*, so after tracking, `solve` is
   algebraically the identity on whatever it was tracked to — for any input.
2. `solve_periods` additionally seeds Newton with the current row of the input
   data, i.e. with the answer. At the tracked baseline 282 of 284 equations
   have a **bit-exactly zero** residual before the solver runs at all, and the
   largest is 8.7e-19. Newton converges without moving.
3. The residual is therefore floating-point non-associativity of
   `A - (A - B) - B` in re-evaluating the equations, not solver accuracy and
   not economics. 5,403 of the 5,680 compared cells are bit-identical; only 277
   differ at all. (The 282-of-284 count in point 2 is from the April 2026
   vintage.)

The decisive demonstration is gated in
`tests/test_tracking.py::test_tracking_invariant_holds_for_arbitrary_data`:
scrambling the baseline by multiplying every endogenous series by an
independent random factor in [0.5, 1.5] — destroying every accounting identity
and every estimated relation in the model — still passes the identical gate:

(The second and third rows are from the 2026Q1 window.)

| baseline handed to `init_trac` | max abs | max rel | passes the gate? |
|---|---|---|---|
| LONGBASE | 7.3e-12 | 1.2e-15 | yes |
| LONGBASE + 5% iid noise on every endogenous cell | 5.8e-11 | 1.8e-13 | yes |
| every endogenous series × U[0.5, 1.5] (identities destroyed) | 9.0e-9 | 6.5e-12 | yes |

So the test is worth keeping — it pins that `init_trac` and `solve` remain
exact inverses, which would catch a real regression in the add-factor
machinery — but it carries **zero economic information**. The substantive
evidence in this document is Test 2 (agreement with the Fed's own pyfrbus on
*shocked* paths, where add-factors are frozen and the solver does real work)
and Test 4 (multipliers held inside this repo's regression bands; the
published comparison is in `docs/benchmarks.md`). Reproduce the table above
with `pytest tests/test_tracking.py`.

## Test 2 — cross-validation against vendor pyfrbus

The identical experiment — `init_trac` then a 100bp shock to `rffintay_aerr`
in 2026Q3 (vendor `demos/example1.py`) — was run in both implementations and
all 284 endogenous variables compared over all 20 quarters. The vendor
reference (`tests/data/vendor_shock_2026q3_2031q2.csv`) was produced by the
Fed's pyfrbus running in a separate Python 3.11 venv with its Newton solver at
`xtol=1e-8`; regenerate it with `scripts/generate_vendor_reference.sh`, which
documents the (out-of-repo) patches needed to run the vendor package on modern
dependencies: drop the `scikit-umfpack` dependency in favor of a
`scipy.sparse.linalg.splu` shim, unpin `sympy==1.3`, convert symengine
expressions via `._sympy_()` in the vendor's Max/Min derivative fallback
(modern symengine otherwise leaves unresolved `Derivative(max(...))` terms),
and pin `pandas<2`.

| metric | value | gate |
|---|---|---|
| max abs difference, all 284 endos × 20 quarters | 1.0e-8 | < 1e-6 |
| max relative difference (denominator clipped at 1e-8) | 2.4e-10 | < 1e-6 |

Key outputs:

| variable | max abs diff | max rel diff |
|---|---|---|
| xgdp | 5.3e-10 | 1.9e-14 |
| pcpi | 8.5e-13 | 2.4e-15 |
| picxfe | 1.4e-13 | 7.4e-14 |
| lur | 1.2e-12 | 2.7e-13 |
| rff | 9.9e-13 | 3.1e-13 |

Worst variables: in absolute terms the wage-level series (wpsn 1.0e-8, wps
7.1e-9, levels of order 1e2–1e4); in relative terms near-zero gap terms (xgap
2.4e-10, xgap2 2.4e-10, zgapc2 9.2e-11). These reflect the two solvers'
respective step tolerances, not a semantic difference. (On the 2026Q1 window
the monetary case gave 1.4e-8 abs / 9.5e-9 rel. On the April 2026 vintage it gave 6.0e-9 abs / 4.9e-8 rel, worst zgap05. With the vendor at its default looser tolerances (`scipy.optimize.root`,
xtol 1e-6), the max abs difference is ~1.7e-5, again concentrated in zgap05.)

### Test 2a — additional like-for-like scenario gates

Beyond the monetary reference, four further scenarios are gated against
committed vendor references generated by the same script (scenario definitions
are shared between the vendor run and the test via `scripts/scenarios.py`, so
the comparison is exactly like-for-like). All 284 endogenous variables over
all 20 quarters, gates < 1e-6 abs and rel (`tests/test_shock.py`):

| scenario | shock | max abs diff | max rel diff |
|---|---|---|---|
| `fiscal_egfe` | +1% `egfe_aerr` (federal purchases) | 1.3e-8 | 1.5e-8 |
| `tax_trp` | +2pp `trp_aerr` (personal tax rate) | 1.1e-8 | 6.9e-11 |
| `taylor_noninertial` | +100bp `rfftay_aerr` under `dmptay=1, dmpintay=0` | 3.1e-8 | 9.9e-10 |
| `oil_price` | +$10 `poil_aerr` held for four quarters | 1.9e-8 | 1.3e-10 |

Regenerate any reference with
`scripts/generate_vendor_reference.sh <out.csv> <scenario>`; the
`vendor-reference` CI job regenerates and re-gates all five scenarios fresh
from `vendor/pyfrbus_package` on every PR.

### Test 2b — the same check against the current (2026) pyfrbus

The vendored reference is pyfrbus 1.0.0 (files dated 2022-04-06). The Board now
ships pyfrbus 1.1.1 (2026-02-05), so the check above was repeated against that
release to confirm the agreement is not an artifact of one old version. The
model definition is unchanged between the two — `models/model.xml` is
byte-identical, and both runs use the same LONGBASE — so this isolates solver
differences. Run on the October 2026 vintage and the 2026Q1 window on 16 November 2026; not
rerun on the 2026Q3 window. The
1.1.1 release needs none of the patches listed above: `scikit-umfpack` is now an
optional import with a `splu` fallback, pandas is pinned `>=2.1,<3`, and the
symengine Max/Min issue no longer bites.

| comparison (284 endos × 20 quarters) | max abs | max rel |
|---|---|---|
| ours vs pyfrbus 1.0.0 | 1.4e-8 | 9.5e-9 |
| ours vs pyfrbus 1.1.1 | 1.8e-8 | 3.6e-8 |
| pyfrbus 1.1.1 vs pyfrbus 1.0.0 | 1.4e-8 | 2.6e-8 |

(April 2026 vintage: 6.0e-9 / 4.9e-8, 1.4e-8 / 1.8e-7 and 1.3e-8 / 1.3e-7.)

The third row is the informative one: **the Fed's own two releases differ from
each other by as much as this implementation differs from either.** All three
residuals sit at the same solver-tolerance scale and are concentrated in the
same series (`wpsn` in absolute terms; `dpadj`, and `zgap05` on the April
vintage, in relative terms). The 1.1.1 solver reuses its LU
factorization across Newton iterations, recomputing only when the residual fails
to halve; that changes the iterate path, not the fixed point, which is why the
differences stay at tolerance scale.

For the tracking invariant (Test 1), pyfrbus 1.1.1 reproduces LONGBASE to
1.9e-8 max abs against this implementation's 7.3e-12 (April 2026 vintage:
1.1e-8 against 5.6e-17). **This is not a quality
ranking and must not be presented as one.** Both are add-factor identities
(see the caveat under Test 1); the gap is that this implementation seeds Newton
with the data row it is about to reproduce and therefore returns it unchanged,
whereas the vendor's block-decomposed solver iterates to its own step
tolerance. A smaller number here means less arithmetic was done, not that the
economics are closer to the Board's.

The committed reference stays on 1.0.0 so the gate has a fixed anchor; this
subsection records the 1.1.1 cross-check. Only the VAR-expectations path was
exercised. The 1.1.1 release also fixes a lead-substitution guard in
`jacobian.py` that affects the MCE path only. The MCE references (Test 5) are
from 1.0.0; the guard changes the vendor's Jacobian, not its equations, and
the 1.0.0 MCE solutions satisfy this implementation's stacked equations to a
residual 2-norm of 2.4e-10 (wp) and 2.6e-10 (mcap+wp) on the April 2026 vintage, so they are roots of
the same system whatever the vendor's Jacobian did on the way.

## Test 3 — sanity: monetary tightening

100bp funds-rate shock, deviations from baseline:

| property | value | sanity band asserted (`tests/test_shock.py::test_monetary_irf_economic_sanity`) |
|---|---|---|
| rff impact response | +1.000 pp | 0.8 to 1.2 pp |
| xgdp trough | −0.55% (2028Q2) | −1.2% to −0.2%, 3 to 15 quarters after the shock |
| lur peak | +0.28 pp (2028Q3) | 0.1 to 0.6 pp |
| picxfe trough | −0.034 pp | −0.15 to −0.005 pp |

The bands are wide sanity ranges chosen by this repo. They are not published
figures: none of the publications cited below states a real GDP trough for
this experiment. That includes the 2014 FEDS Note, which an earlier version of
this table cited for an output range; the note was re-read on 26 Nov 2026 and
has no such range (see Sources). The bands contain the published output-gap, unemployment and
inflation responses listed under "Against the Fed's published FRB/US
simulations" (output gap −0.4 to −0.53pp, unemployment +0.22pp, core
inflation −0.03 to −0.13pp). The comparison with published numbers is that
table and the Laforte gate, not this one.

Two internal-coherence cross-checks on the same run (recomputed 2026-12-24 on
the 2026Q3 window):

* **Okun's law.** The output trough (−0.552%, 2028Q2) and the unemployment peak
  (+0.281pp, 2028Q3) are one quarter apart, and their ratio is 1.96 —
  right on the conventional Okun coefficient of ~2. (April 2026 vintage:
  −0.551% and +0.258pp, both 2027Q4, ratio 2.13.) The two blocks are
  estimated separately, so this is a real consistency check.
* **Inflation vs the price level.** Core inflation `picxfe` is an *annualized
  quarterly* rate (its equation is `400*log(...)`), so a sustained −0.03pp
  should cumulate to roughly −0.03 × 5 years ≈ −0.15% on the price level by
  2031Q2. Observed `pcpi` deviation: −0.137%. Consistent.
* The funds rate crosses **below** baseline from 2028Q3 (−0.26pp trough in
  2030Q1): the rule reverses as the output gap and inflation undershoot. That
  is the expected closed-loop behaviour, not drift.

The inflation response is small in absolute terms (−0.034pp at trough for a
100bp shock). The Board publishes the same response for the current model
(Laforte 2018, −0.0345pp; table below). Under *VAR* expectations nearly all of
it comes through the reduced-form forecasts `zpicxfe`/`zpieci`, which
carry 0.98 of the weight in the NKPCs (`docs/inflation-transmission.md`). It
is not a defect of this implementation; but it does mean the implied sacrifice ratio is high, and
scenarios whose conclusion turns on the inflation response should say so.

### Against the Fed's published FRB/US simulations

The same responses, quarter by quarter and for the fiscal experiments too,
are exported for the site in `results/site_responses.{json,md}`, with a
benchmark scorecard (`scripts/site_responses.py`, pinned by
`tests/test_site_responses.py`).

All of the values in this table come from committed data with no solve
(`scripts/site_numbers.py` → `results/site_numbers.json`, pinned by
`tests/test_site_numbers.py`). Two Board publications report the same
experiment under VAR expectations:

| response, 100bp funds-rate shock | ours | **Laforte 2018 FEDS Note, Fig. 2, new (post-2018) model — like-for-like** | 2014 FEDS Note, Figure 1 notes (pre-2018 model) | 2013 price–wage note, Figure 3 (Bayesian 85-12, read off the chart; pre-2018 model) |
|---|---|---|---|---|
| output gap (`xgap2`), trough | −0.50pp (2028Q1, quarter 7) | −0.486pp (quarter 8) | "maximum decline of 0.4 percentage point" | ≈ −0.53pp, about 6 quarters after the shock |
| inflation, trough | −0.034pp (`picxfe`, 2028Q2); −0.0345pp four-quarter core PCE (2028Q4) | −0.0345pp core PCE (quarter 8); previous model −0.062pp | "below baseline by as much as 0.08 percentage point" | ≈ −0.08pp four-quarter core PCE (ML 85-07: ≈ −0.13pp) |
| funds rate | +1.00pp, then −0.26pp undershoot (2030Q1) | +1.00pp, undershoot −0.27pp | "initially rises 1 percentage point … gradually returns" | +1.0pp, undershoot ≈ −0.3pp |
| output gap duration | below baseline through 2031Q2 | turns positive in quarter 22 (2025Q2) | "below baseline for five or six years" | returns to zero after about 3½ years, then overshoots |

#### Laforte's own design, and the unemployment peak by start date

The table above shocks in 2026Q3 with the demo settings; Laforte shocked in
2020Q1 with the Board's `programs/pings.prg` settings (no ZLB, no thresholds,
`rstar` fixed). The same ping on that design (`results/inflation_transmission.json`,
`ping_sweep_fed_pings_settings`, 40 quarters) is the like-for-like comparison,
and it is the primary published-comparator gate
(`tests/test_inflation_transmission.py::test_like_for_like_run_matches_laforte_2018`,
all three within 10%):

| start (pings settings) | core PCE trough | × Laforte | output gap trough | × Laforte | unemployment peak | × Laforte |
|---|---|---|---|---|---|---|
| **2020Q1 (Laforte's date)** | **−0.0330 (q9)** | **0.96** | **−0.471 (q8)** | **0.97** | **+0.228 (q9)** | **1.04** |
| 2024Q1 | −0.0331 | 0.96 | −0.482 | 0.99 | +0.246 | 1.12 |
| 2026Q1 | −0.0336 | 0.98 | −0.504 | 1.04 | +0.276 | 1.26 |
| 2026Q3 (published window) | −0.0340 | 0.99 | −0.503 | 1.03 | +0.281 | 1.28 |
| 2028Q1 | −0.0344 | 1.00 | −0.495 | 1.02 | +0.291 | 1.33 |
| 2030Q1 | −0.0346 | 1.00 | −0.491 | 1.01 | +0.300 | 1.37 |
| 2035Q1 | −0.0347 | 1.01 | −0.472 | 0.97 | +0.302 | 1.38 |
| 2040Q1 | −0.0342 | 0.99 | −0.453 | 0.93 | +0.261 | 1.19 |
| Laforte (2018) Fig. 2 | −0.0345 (q8) | 1 | −0.486 (q8) | 1 | +0.219 (q8) | 1 |

Core PCE and the output gap are not start-date dependent (within 10% of the
note from every date, gated). The unemployment peak is: the unemployment
response per unit of output-gap trough drifts with the baseline (0.48 in 2020,
0.55 in 2026, 0.64 in 2035, against Laforte's 0.45). So the unemployment peak
is gated against Laforte only on Laforte's design (within 10%). From the
seven later start dates it carries a 1.00–1.45× sanity range, which is
labelled as such and is not a published comparison. Observed, minimum to
maximum over the start dates (`scripts/laforte_start_date_evidence.py`):

| LONGBASE | all eight dates | 2020Q1 | the seven later dates |
|---|---|---|---|
| October 2026 | 1.043–1.379× | 1.043× | 1.123× (2024Q1) to 1.379× (2035Q1) |
| April 2026 | 1.007–1.324× | 1.007× | 1.073× (2024Q1) to 1.324× (2035Q1) |


**Why the unemployment peak depends on the start date.** Most of the difference
between the 2020Q1 and 2026Q3 runs is one residual series. In `model.xml` unemployment is an identity,
`lur = 100·(1 − leh/lf)`, and employment `leh` is business jobs `lep` plus
government jobs `leg` plus `leo`, the gap between the household survey and the
other two. The published equation for `leo` has it rise when the output gap
falls (coefficient −0.0164 on `xgap2(-1)`, own lag 0.757). So after a tightening
`leo` rises by about 2.7% and offsets part of the fall in `lep`. The offset, in
points of unemployment, is that rise times the share of `leo` in the labour
force. The share is baseline data. At the unemployment peak it is 4.3% in the
2020Q1 run, 2.6% in the 2026Q3 run and 0.8% in the 2035Q1 run; at the start
quarters of the first two it is 5.45% and 4.18%. In the October 2026 baseline it
falls to a low of 0.75% in 2038Q4 and then rises.

`scripts/unemployment_start_date.py` (`results/unemployment_start_date.md`)
tests this by changing baseline data only:

| run | `leo` share of labour force | unemployment peak | × Laforte |
|---|---|---|---|
| 2020Q1 | 4.3% | +0.228 | 1.04 |
| 2020Q1 with the 2026Q3 share | 2.5% | +0.263 | 1.20 |
| 2026Q3 | 2.6% | +0.281 | 1.28 |
| 2026Q3 with the 2020Q1 share | 4.3% | +0.242 | 1.11 |
| 2026Q3 with unemployment 1pp higher | 2.6% | +0.281 | 1.28 |

The share accounts for 73% of the difference between the two dates measured
from 2026Q3 and 67% measured from 2020Q1. The larger fall in business jobs
(+0.41pp against +0.38pp), which goes with the larger output gap, works in the
same direction. The starting unemployment rate does not matter. The labour-force
term is not a cause either: it lowers the peak by slightly more in 2026Q3
(−0.064pp against −0.052pp). This explains the gap and does not
remove it: the baseline `leo` path is the Board's, and from 2026Q3 the response
is still 1.28× the published one. It is also not the whole story across all start
dates. The 2028Q1 and 2040Q1 runs both have a share of 2.0% at the unemployment
peak, but they give 1.33× and 1.19×. The counterfactuals cover the 2020Q1 and
2026Q3 runs only.

The committed sweep is
pinned to a fresh solve at 1e-6 (`test_committed_json_is_current`). With the
demo settings from 2020Q1 the ZLB binds from a near-zero funds rate and the
response is weaker (gap −0.38, unemployment +0.19); it is recorded, not gated.

Caveat: the 2020Q1 baseline here is realised history in the October 2026
LONGBASE, not the 2018 LONGBASE projection Laforte shocked, which is archived
only as an EViews database. The 4% agreement is strong, but it is not a pure
replication. It does not hinge on the vintage: on the April 2026 LONGBASE the
same run gives 0.96×, 0.98× and 1.01× (unemployment peak in q10).

History of this gate: #21 widened the unemployment band from 25% to 30% on the
2026Q1 and 2040Q1 runs, on four runs read as "a steady ~20% overshoot". The
sweep showed the ratio moves with the start date (1.04–1.38×), so that band
and its justification are withdrawn and replaced by the like-for-like gate
above (decision logged in the PR). The sweep's lower end was 1.00× for all
eight dates, then 0.90× for all eight because the 2020Q1 run sits at
1.01–1.04×. That reason applies to 2020Q1 only, which the like-for-like gate
already holds to 0.90–1.10×; the later dates never come below 1.07×, so they
take 1.00× back (18 November 2026). On the April data the 2024Q1 run is 7%
above that floor and the ratio at a given date moved by up to 9 points between
the two vintages (2026Q3: 1.284× October, 1.195× April), so a new vintage can
trip it; that is a prompt to look, and
the range is fitted to observations, not derived.

Sources:

* Laforte, "Overview of the changes to the FRB/US model (2018)", FEDS Notes,
  7 Dec 2018, doi:10.17016/2380-7172.2306, Figure 2 (accessible data table,
  checked against the raw HTML on 6 Nov 2026). This is the Board's own ping
  of the current model generation and the like-for-like comparator. The
  note attributes the smaller inflation response to "the re-estimation of
  the wage-price block equations over a longer sample period that now
  extends through 2017". Pinned in
  `tests/test_inflation_transmission.py`; channel decomposition in
  `docs/inflation-transmission.md`.
* Brayton, Laubach and Reifschneider, "The FRB/US Model: A Tool for
  Macroeconomic Policy Analysis", FEDS Notes, 3 April 2014,
  <https://www.federalreserve.gov/econresdata/notes/feds-notes/2014/a-tool-for-macroeconomic-policy-analysis.html>.
  The −0.4 and −0.08 are stated in Figure 1's accessible description (the
  figure's text alternative), not in the body text. They are not read off the
  chart. The note is not vendored here. Re-read on 26 Nov 2026: for the
  funds-rate shock, Figure 1 and its description cover the output gap,
  inflation, the funds rate and the expected real funds rate only. The note
  gives no real GDP or unemployment response to that shock; its only real GDP
  growth and unemployment figures are the baseline and confidence bands of
  Figure 2, which is a stochastic simulation.
* `vendor/frbus_package/documentation/price_wage_sector_083013.pdf`, page 16
  (Figure 3, "FRB/US Ping Simulations: VAR Expectations"). The Bayesian 85-12
  price–wage sector is the specification the model adopted. The values above
  are read off the chart, so they are approximate.

Reading: against the Board's own ping of the current model generation
(Laforte 2018), the core PCE trough agrees to 0.001pp and in the same
quarter (8). The output-gap trough agrees to 0.02pp. Unemployment peaks
0.06pp higher here; the peak depends on the
start date, so the like-for-like comparison is Laforte's own 2020Q1 design. The 2014 and 2013 publications (−0.08pp) describe the
pre-2018 model, whose wage–price block was re-estimated in 2018. The Board's
"previous version" column (−0.062pp) shows the same direction. So −0.034pp is
FRB/US as the Board now publishes it, not an implementation gap. It remains a
small response, and a scenario whose conclusion depends on inflation should
say so. Almost all of it comes through the VAR-expectations equations
(`zpicxfe`, `zpieci`). Swapping the 2013 NKPC slopes in changes nothing
(`docs/inflation-transmission.md`).

### Period stacking — a genuine trap in the add-factor interface

`_aerr` shocks are add-factors on an equation, applied **per quarter**. Adding
the same shock in N consecutive quarters does *not* hold the endogenous
variable N quarters at the impact response: the impulses accumulate on top of
the equation's own persistence. For `rffintay_aerr` (whose rule carries 0.85 of
last quarter's funds rate forward):

| quarters shocked | peak Δrff | when | Δrff q1..q4 | xgdp trough |
|---|---|---|---|---|
| 1 | +1.000 pp | 2026Q3 | 1.000, 0.822, 0.655, 0.490 | −0.55% |
| 2 | +1.822 pp | 2026Q4 | 1.000, 1.822, 1.478, 1.148 | −1.08% |
| 4 | **+2.973 pp** | 2027Q2 | 1.000, 1.822, 2.478, 2.973 | −2.08% |
| 8 | +3.683 pp | 2028Q2 | (as above, then flattening) | −3.80% |

(2026Q3 window, recomputed 24 December 2026.)

A caller who reads "the shock is held for 4 periods" and expects a sustained
+100bp will overstate the tightening roughly **threefold**. The same applies to
fiscal levers, and there it is arguably worse because the units hide it:
`egfe_aerr` is an add-error on an equation written in *log-differences*, so
holding +0.01 for four quarters raises the **level** of federal purchases by
2.90%, not 1.00%:

| quarters shocked | egfe level dev, q1 | q4 | peak |
|---|---|---|---|
| 1 | +1.00% | +0.56% | +1.00% |
| 4 | +1.00% | +2.90% | +2.90% |
| 8 | +1.00% | +2.90% | +4.72% |

Gated by `tests/test_shock.py::test_sustained_add_factor_shocks_compound`. Any
wrapper exposing a `periods` argument must document this on **every** lever it
exposes, not only the monetary ones.

#### Every lever: its unit, and whether it stacks

`<name>_aerr` is added to the right-hand side of the equation for `<name>` as
`model.xml` writes it, so its unit is the unit of that equation's left-hand
side. The table covers the nine levers PolicyEngine Macro exposes
(PolicyEngine/macro#212). Each row is the lever's own variable after the shock
in the second column is applied in 2026Q3 only, and after it is applied in
each of 2026Q3–2027Q2 (October 2026 vintage, demo fiscal settings; pinned by
`tests/test_lever_units.py`, which also asserts the left-hand sides):

| lever | shock per quarter | left-hand side in `model.xml` | one quarter: q1 | one quarter: q4 | four quarters: q4 | q4 ÷ impact | real GDP, q1 |
|---|---|---|---|---|---|---|---|
| `rffintay_aerr` | 1.0 | `rffintay` (level, own lag 0.85 through `rff`) | +1.00pp | +0.49pp | **+2.97pp** | 2.97 | +0.00% |
| `rfftay_aerr` | 1.0 | `rfftay` (level, no own lag) | +1.00pp | −0.16pp | +0.55pp | 0.55 | +0.00% |
| `egfe_aerr` | 0.01 | `d(log(egfe))` (quarterly log growth) | +1.00% | +0.56% | **+2.90%** | 2.89 | +0.04% |
| `egse_aerr` | 0.01 | `d(log(egse))` | +1.01% | +0.75% | **+3.71%** | 3.67 | +0.03% |
| `trp_aerr` | 0.01 | `trp` (rate as a decimal, own lags 0.60 and 0.24) | +0.99pp | +0.34pp | **+2.33pp** | 2.34 | −0.12% |
| `trci_aerr` | 0.01 | `trci` (rate as a decimal, own lag 0.81) | +1.00pp | +0.51pp | **+2.95pp** | 2.95 | 0.00% |
| `ecnia_aerr` | 0.01 | `log(ecnia)` with `log(ecnia(-1))` on the right | +1.06% | +1.00% | **+4.19%** | 3.96 | +0.60% |
| `ebfi_aerr` | 0.01 | `dlog(ebfi)` (own growth lags 0.32 and 0.19) | +1.00% | +1.80% | **+5.95%** | 5.92 | +0.12% |
| `poil_aerr` | 10.0 | `poil` (identity, dollars per barrel) | +$10.00 | −$0.00 | +$10.01 | 1.00 | −0.02% |

Readings:

* **Seven of the nine stack.** Four shocked quarters leave the variable 2.3 to
  5.9 times its impact response. A tax-rate shock of `0.01` held for a year is
  +2.33pp on the personal rate, not +1pp (macro#212 measured 2.37pp on an
  earlier commit).
* **Two do not.** The non-inertial Taylor rule has no lag of the funds rate,
  and the oil price is an identity. Holding `rfftay_aerr` at 1.0 for four
  quarters never takes the funds rate above +1.00pp (it is +0.55pp by q4 as
  the rule responds to the weaker economy); holding `poil_aerr` at 10 holds
  the oil price $10 higher (it drifts up by 0.1% of that, because the
  equation multiplies the real oil price by a price index that rises slightly). A wrapper that carries the inertial rule's "+3pp"
  warning onto `rfftay_aerr` is wrong for that lever.
* **Two do not decay after a single quarter.** `ecnia` is a random walk in
  logs, so one impulse is close to a permanent +1% on consumption and +0.6% on
  real GDP: large for one unit of a lever. `ebfi` growth feeds on its own two
  lags (0.52 and 0.30, each times the 0.62 weight on that term), so one
  impulse of 0.01 is +1.0% on impact and +1.8% a year later.
* `egfe` is 4.5% of real GDP in 2026Q3 (4.3% in nominal terms), so `0.01` on
  `egfe_aerr` is 0.0452% of GDP on impact, with a first-quarter GDP response of
  0.0373%: 0.825 dollars of GDP per dollar
  (`test_purchases_impulse_and_impact_multiplier`).
* `poil_aerr` is in dollars per barrel. +10 is +10% in 2026Q3, when the
  LONGBASE price is $101 (it was +15% in 2026Q1, at $66). The effect of an oil
  shock in dollars therefore depends on the baseline oil price in the quarter
  it starts, so state the start date with any result.

#### Why the oil shock hardly moves `pxb` from 2026Q3

The oil price is `poilr·pxb + poil_aerr`, and `pxb` follows the GDP price
index, which is nominal over real GDP. A dearer barrel moves it through two
large, opposite parts. It raises consumer prices, and that part grows with the
percentage rise in oil. It also raises the petroleum import bill, which is
subtracted from nominal GDP, and that part grows with the dollar rise. Baseline
oil is dearest in 2026Q3 within the published window, at $101.40. There $10 is
the smallest percentage rise, so the two parts almost cancel.

+$10 in one quarter, effect in that quarter (`scripts/oil_shock_start_dates.py`,
`results/oil_shock_start_dates.md`):

| start | baseline oil | rise in oil | consumer prices | import bill | rest | `pxb` | oil price above +$10 |
|---|---|---|---|---|---|---|---|
| 2026Q1 | $65.97 | 15.2% | +0.148% | −0.103% | −0.006% | +0.040% | +$0.026 |
| 2026Q3 | $101.40 | 9.9% | +0.099% | −0.095% | −0.003% | +0.002% | +$0.002 |
| 2028Q1 | $76.73 | 13.1% | +0.129% | −0.092% | −0.004% | +0.032% | +$0.025 |
| 2030Q1 | $78.42 | 12.8% | +0.126% | −0.090% | −0.004% | +0.032% | +$0.025 |
| 2026Q3 with the 2026Q1 oil price | $65.97 | 15.2% | +0.150% | −0.095% | −0.006% | +0.049% | +$0.032 |
| 2026Q1 with the 2026Q3 oil price | $101.40 | 9.9% | +0.099% | −0.103% | −0.002% | −0.006% | −$0.006 |

The last two rows change only the baseline oil price and the import values tied
to it. This is a property of the Board's equations and baseline: pyfrbus gives
the same path (`oil_price` in Test 2a). The effect on real GDP also depends on
the start: −0.016% from 2026Q3 and −0.023% from 2026Q1.

Other responses hardly depend on the oil price. With the whole 2026Q3 window at
the 2026Q1 price ($65.97), every headline response to the monetary, `egfe`,
`trp` and non-inertial Taylor shocks, and every multiplier in the purchases,
transfers and tax grid, moves by less than 0.002 in absolute terms (pp, % or
dollars per dollar, depending on the measure). The largest move is 0.0018, in
the year-2 purchases multiplier with the funds rate held. For example, the GDP
trough after the 100bp shock is −0.553% instead of −0.552%. Not re-solved this way:
the model-consistent-expectations runs, the shock sizes and durations in the
scenario sweep, the inflation-transmission runs, the start-date sweep for
unemployment, the 2022–23 episode, the other levers in the table above, the
2027 wage bill, four-quarter core PCE, the yearly means in
`results/site_responses.json`, the funds-rate path and the timing of peaks.
Gated by `tests/test_oil_shock_start_dates.py`.

#### Why core inflation falls slightly after an oil price rise

After +$10 a barrel for four quarters from 2026Q3, headline PCE inflation rises
by 0.37pp (annualised) in the first quarter, but core PCE inflation falls, by
0.0018pp at its lowest in 2027Q3. The core equation and its expectation are
linear, so the fall splits exactly into parts
(`scripts/oil_shock_core_inflation.py`, `results/oil_shock_core_inflation.md`):

* **−0.0010pp: a weaker economy.** Real GDP is up to 0.04% lower.
* **−0.0009pp: the price gap.** Actual consumer prices rise slightly more than
  the level firms aim for (0.110% against 0.102% in 2027Q2), because the aim for
  firms' own output follows unit labour costs. The equation closes that gap by
  holding core prices back.
* **About 0: everything else.** Wages (−0.0003pp) and trend productivity
  (+0.0003pp) offset each other, and interest rates add 0.0001pp.

Nothing in the core equation adds energy costs to core prices, so there is no
positive second-round effect to outweigh these. This is a property of the
Board's equations, not of this code: pyfrbus gives the same path (`oil_price`
in Test 2a). Gated by `tests/test_oil_shock_core_inflation.py`.

## Test 4 — fiscal multipliers held inside this repo's regression bands (slow gate)

Sources, exact table/figure numbers and like-for-like conversions for every
band below are in [docs/benchmarks.md](docs/benchmarks.md). Two band-source
labels in the table were inaccurate and are corrected there: Whalen &
Reichling give no "central" tax-cut multiplier of 0.3 (0.3 is the low end of
the two-year lower- and middle-income row, in the Fed-not-tightening regime),
and Coenen et al. publish their multipliers as charts, not a table.
`tests/test_benchmarks.py` adds gates on CBO-table-derived bands, the fiscal
closure switch, and the 2022–23 tightening episode (section 4 of that file).

The fiscal-multiplier properties previously quoted for this implementation
were computed once and never re-checked. `tests/test_multipliers.py` now
recomputes them on every scheduled-validation run (marked `slow`; full
nonlinear solves over 2026Q3–2029Q2) and gates them against the bands
below, so a regression in the fiscal block cannot pass CI
silently. Experiments: sustained +1%-of-GDP government purchases (`egfe`
exogenized) and a sustained −2pp personal tax-rate cut (`trp` exogenized,
ex-ante real revenue as denominator), VAR expectations, demo fiscal
configuration; policy switches shared with `scripts/scenarios.py`.

| multiplier (Nth four quarters) | value | gate | band source |
|---|---|---|---|
| purchases, yr 1, inertial Taylor rule | 0.74 | 0.7–1.0 | this repo's band, not a published range; see the note on Coenen et al. below |
| purchases, yr 2, funds rate pegged | 0.93 | 0.8–1.2 | as above |
| tax cut, yr 1 | 0.22 | 0.15–0.45 | regression band: CBO 2015 Table 3 gives no central value (rows 0.3–1.5 and 0.1–0.6, Fed not tightening); see below |
| tax cut, yr 2 | 0.32 | 0.15–0.45 | as above; also gated yr2 > yr1 |

The bands gate on economics, not on reproducing the exact decimals (bit-level
reproduction is Tests 1–2).

**The two purchases bands are not Coenen et al.'s ranges.** Earlier versions of
this table gave that paper as their source. They were set on 4 August 2026 (#7),
when our values were already known, and each band contains its value. That commit
gives 0.72 for year 1. For the pegged year 2 it gives 0.90 in this file and 0.99,
a stale figure, in the test. They are regression bands. In the paper's Fig. 25 the FRB-US line is
about 0.95 in year 1 and 0.8 in year 2 with no accommodation, and about 1.05 and
1.25 with two years of accommodation (chart readings, ±0.1). Our values are
below that line, by about 0.2 in year 1 and 0.3 in the pegged year 2, and 1.25
is above the 0.8–1.2 band. All six US models in that pegged year-2 cell are at
about 1.25 or higher. The settings also differ: the paper stabilises debt by cutting
transfers after the stimulus, while our surplus rule raises taxes during it. Our
peg lasts longer than two years, and the paper used the 2009–10 FRB-US. Passing
these two gates means the result has not moved. It does not show agreement with
the paper. The ranges that come from a published table are CBO's, in
`tests/test_benchmarks.py` (transcribed 6 November 2026; not re-checked on
25 December).

#### What a dollar of purchases means here

The purchases multiplier divides by chained federal-purchases dollars (`egfe`).
Transfers (`gtr`) and the tax cut are in GDP-deflator dollars. The price index
for federal purchases is below the GDP deflator, so a chained dollar of `egfe` costs about
0.96 GDP-deflator dollars, and the "1% of GDP" shock costs about 0.96% of nominal
GDP. On the transfers and tax basis the purchases multipliers are 3–5% higher:

| purchases, surplus rule on | published, yr 1 / yr 2 | per GDP-deflator dollar, yr 1 / yr 2 |
|---|---|---|
| inertial Taylor | 0.737 / 0.659 | 0.770 / 0.683 |
| funds rate pegged | 0.782 / 0.925 | 0.816 / 0.954 |

The second column is the change in real GDP over the change in nominal purchases
(`egfen`) divided by the baseline GDP deflator
(`results/benchmark_multipliers.md`, all four closures). The published definition
is unchanged. No reading changes on the other basis: every value stays inside the
bands above, the CBO bands and Ramey's 0.6 to 1. The gap to Coenen et al. narrows
but stays. Compare purchases with transfers on the GDP-deflator basis: 0.770
against 0.281 in year 1. What each source says about its own basis is in
[docs/benchmarks.md](docs/benchmarks.md), section 2.

### The full purchases grid

Quoting 0.74 (year 1, active rule) next to 0.93 (year 2, pegged) compares two
different experiments. The whole grid on the same sustained +1%-of-GDP `egfe`
experiment is the informative object. The inertial-Taylor and pegged years 1–2
were recomputed on the 2026Q3 window (24 December 2026; April 2026 vintage
from 2026Q1 in brackets); the non-inertial row and year 3 are from the April 2026
vintage (2026-08) and were not rerun:

| monetary rule | year 1 | year 2 | year 3 | rff dev, yr 1 |
|---|---|---|---|---|
| inertial Taylor (`dmpintay=1`) | 0.737 (0.725) | 0.659 (0.643) | (0.458) | +0.24 pp (+0.23) |
| non-inertial Taylor (`dmptay=1`) | (0.596) | (0.417) | (0.306) | (+0.59 pp) |
| funds rate pegged | 0.782 (0.769) | 0.925 (0.905) | (1.010) | 0.000 pp |

Under an active rule the multiplier **decays** as policy leans against the
stimulus, and decays faster under the non-inertial rule because that rule
raises the funds rate 0.59pp in year 1 against 0.24pp for the inertial one
(April 2026 vintage: 0.59pp and 0.23pp).
Under a peg it **builds** towards 1. This ordering is now gated
(`test_purchases_multiplier_grid_is_ordered_as_theory_requires`).

Two independent implementations of the peg — `dmpex=1` with `rfffix` held on
the baseline path, and `exogenize(['rff'])` — give identical multipliers to
four decimals, which cross-checks both closures.

#### Hazard: policy switches must be set *before* `init_trac`

A peg is only a peg if the switches are in the data when the tracking
residuals are computed, and if the deviation is taken against a baseline that
was itself solved under the peg. Flipping `dmpintay`/`dmpex` on the *shocked*
frame after `init_trac`, and then deviating against the Taylor-rule baseline,
silently produces a run that is **not** pegged:

| peg applied (April 2026 vintage) | max &#124;Δrff&#124;, quarters 1-8 | yr-1 mult | yr-2 mult |
|---|---|---|---|
| before `init_trac` (correct) | **0.000e+00** | 0.769 | 0.904 |
| after `init_trac`, shocked frame only | 1.23e-01 | 0.792 | **0.994** |

The mechanism: at the LONGBASE baseline the rule's own value `rffintay`
exceeds the actual funds rate `rff` by 0.07–0.12pp, and with `dmpintay=1` at
tracking time that wedge is absorbed into the `rff` block's add-factor. Flip to
`dmpex=1` afterwards and the wedge is still subtracted, so `rff` settles
0.07–0.12pp *below* its own `rfffix` target — an unintended monetary easing
stacked on top of the fiscal stimulus, which inflates the multiplier by ~0.09.

The tell is cheap and should be asserted in any pegged experiment:
`(sim['rff'] - base['rff']).abs().max()` must be 0, and so must
`(sim['rff'] - data['rfffix']).abs().max()`.

The **0.99** figure previously quoted in `tests/test_multipliers.py` for the
year-2 pegged multiplier was stale; the recomputed value was 0.90 (0.99 is
close to the year-*3* value, 1.01; April 2026 vintage). The gate itself was always 0.8–1.2 and
always passed, so nothing was mis-gated — only mis-documented. This file
already said 0.90.

Reproduce with `pytest -m slow tests/test_multipliers.py`.

## Scenario sweep: sizes, signs, linearity, reversion (slow gate)

`scripts/scenario_sweep.py` runs about 30 solves (~6s) and writes
`results/scenario_sweep.{json,md}`. `tests/test_scenario_sweep.py` gates the
results in `correctness-gates`. The grid:

* **Monetary:** a one-quarter `rffintay_aerr` impulse of −200, −100, −25, 0,
  +25, +100 and +200bp, plus +100bp held for 4 and 8 quarters.
* **Purchases:** `egfe` raised by −1, −0.1, 0, +0.1, +0.5, +1 and +2% of GDP
  for 8 quarters.
* **Transfers:** a `gtr` add-factor of −1, 0, +1 and +2% of GDP for 8
  quarters.
* **Taxes:** `trp` cut by −2, 0, +1, +2 and +4pp for 8 quarters.

**Gate bounds.** Each linearity and symmetry check has its own bound, the
value measured on CI on 2026-11-06 plus about 20% (`MONETARY_BOUNDS` and
`FISCAL_BOUNDS` in the script; the measured value sits next to each bound).
These are regression bounds on this solve, not economic tolerances: before
6 Nov a flat 5% let a check measured at 1% drift fivefold unnoticed. The two
purchases checks are gated on a prediction instead (see below).
`tests/test_scenario_sweep.py::test_committed_sweep_is_current` compares every
committed deviation path quarter by quarter (all six variables, every run),
the multipliers and every check value against a fresh solve to 1e-6.
`tests/test_scenario_sweep_bounds.py` (fast suite, no solve) re-runs the checks
on the committed paths and perturbs single paths by 1-6% to show each kind of
check turns red.

Results (2026-12-24, 2026Q3 window):

* **Zero shock = baseline** in every family, to under 1e-8.
* **Monetary shocks are close to linear and symmetric.** Taking 200bp against
  twice 100bp, and four times 25bp against 100bp, every response stays within
  2% of its peak. The +100bp and −100bp paths mirror each other within 4% of
  the peak. Holding the shock longer deepens the trough: −0.55% for 1
  quarter, −2.08% for 4 and −3.80% for 8. The 1-quarter impulse reverts: in
  2031Q2 the output gap is at 5% of its peak.
* **Purchases are not linear at 1% of GDP.** The year-1 multiplier is 0.919
  for a 1%-of-GDP cut, 0.824 at −0.1%, 0.806 at +0.1%, 0.773 at +0.5%,
  0.737 at +1% (the gated value) and 0.676 at +2% (April 2026 vintage: 0.900,
  0.809, 0.792, 0.760, 0.725 and 0.666). The cause is the model's
  own aggregation. Final sales (`xfs`) and GDP (`xp`) add component growth in
  logs, `y·log(egfe/egfe(-1))`, and 1% of GDP is about 22% of `egfe`, so
  log(1.22) = 0.20 against −log(0.78) = 0.25. The predicted cut/rise ratio is
  1.250 and the observed ratio is 1.247, which is gated. Linearity and
  symmetry are measured on the ±0.1% runs, and the same aggregation predicts
  their gaps: with a = 0.1% of GDP / egfe share (0.0450), the ±0.1% symmetry
  gap is (−log(1−a) − log(1+a)) / log(1+a) = 0.0223 (measured 0.0220) and the
  0.1% → 0.5% linearity gap is 1 − log(1+5a) / (5 log(1+a)) = 0.0409
  (measured 0.0405). Both are gated within 3% of the prediction, so a gap that
  grows or shrinks is caught; a gap near the old flat 5% bound is the
  aggregation, not a near-miss. The small-shock multiplier is about **0.82**
  (0.80 on the April 2026 vintage). The published 0.74 belongs to the
  1%-of-GDP design and should be quoted with it.
* **Transfers** have a year-1 multiplier of 0.28 and a year-2 multiplier of
  0.31, linear and symmetric. This is below purchases in both years, which is
  gated. CBO's 0.4–2.1 for transfers to individuals (Feb 2015, Table 3) is a
  Fed-not-tightening range, so comparing it with this active-rule 0.28 mixes
  regimes. On matched comparisons the model is still below: 0.319 with the
  funds rate pegged and the fiscal rule off, against 0.4–2.1; and 0.28 against
  0.36–1.52 derived from CBO's typical-Fed-response path. See
  [docs/benchmarks.md](docs/benchmarks.md), which sources every benchmark to
  a table and page, converts CBO's quarterly path to this repo's
  sustained-shock definition, and shows the fiscal closure explains only
  ~0.02 of the year-1 gap.
* **Tax cuts** have a year-1 multiplier of 0.22 and a year-2 multiplier of
  0.32 at every size from 1 to 4pp, linear and symmetric. These match Test 4.
* **Fiscal reversion.** After an 8-quarter purchases or transfers shock ends,
  output undershoots in the last four quarters by about 45% of the peak. The funds rate is still
  above baseline, and it is the inertial rule's overshoot that comes back. The
  tax-cut shock leaves 7% of its peak (6.5%). The check only requires the last-year
  deviation to stay under 50% of the peak, so this property is reported more
  than gated.

## LONGBASE vs the 2026 outturns (report, not a gate)

The pinned LONGBASE vintage (October 2026) carries the Fed's near-term
projected path from 2026Q3, and its first quarter is now observable.
`scripts/backtest_longbase.py` compares that path against realized FRED data
(fetched from the public CSV endpoints; a snapshot fetched **2026-11-16** is
committed at `tests/data/fred_outturns_snapshot.csv` so the machinery test in
`tests/test_backtest.py` is hermetic). Error = LONGBASE − outturn:

| quarter | variable | LONGBASE | outturn | error |
|---|---|---|---|---|
| 2026Q3 | real GDP growth, annualized (xgdp / GDPC1) | 2.14 | 3.37 | −1.23 |
| 2026Q3 | unemployment rate (lur / UNRATE) | 4.17 | 4.13 | +0.03 |
| 2026Q3 | core PCE inflation, annualized (pcxfe / PCEPILFE) | 3.27 | 2.47 | +0.80 |
| 2026Q3 | federal funds rate (rff / FEDFUNDS) | 3.84 | 3.67 | +0.17 |

Both sides of every growth row are annualized compounded q/q rates. The core
PCE rows were first published as −1.69/−0.69 by comparing `picxfe` itself,
which model.xml defines as `400·dlog(pcxfe)` (a log rate), against the
compounded FRED rate; the LONGBASE side now compounds the `pcxfe` level, as
the GDP row always did (corrected 2026-11-05).

Reading: unemployment and the funds rate were close, but the baseline
underprojected GDP growth by 1.23pp and overprojected core PCE inflation by
0.80pp in 2026Q3. This is a property of the Fed's baseline data, not of this
implementation, so it is **deliberately not gated**: the scheduled
`longbase-backtest` CI job re-runs the comparison against fresh FRED data with
`continue-on-error`, and only the report machinery itself is gated
(hermetically, on the committed snapshot). The generated report is committed
under `backtests/`.

**The April 2026 vintage's record.** Until 16 November 2026 the repo pinned the
April 2026 vintage, whose 2026Q1–Q2 projections are scored in
`backtests/longbase_2026-04_vs_outturns.md` (frozen; snapshot of 2026-08-04).
That vintage tracked GDP growth within 0.3–0.9pp and unemployment and the funds
rate within 0.2pp, but underprojected core PCE inflation by 1.65pp in 2026Q1
and 0.65pp in 2026Q2. Under the October vintage those two quarters are
history, so they are no longer a projection test.

**What drives the −1.65pp.** Neither side of that row is a solve of this
model: it is the April baseline's `pcxfe` path against FRED, so no equation
of this implementation produces the gap. It splits as follows (issue #29).

| | 2026Q1 | 2026Q2 |
|---|---|---|
| April LONGBASE projection, compounded q/q | 2.77 | 2.76 |
| FRED outturn in the frozen record (snapshot of 4 Aug 2026) | 4.42 | 3.42 |
| published error | −1.65 | −0.65 |
| the same quarter in the October LONGBASE history | 3.94 | 3.31 |
| error against the October history | −1.17 | −0.55 |
| `picxfe` equation residual, April baseline / October history (pp, log rate) | +0.24 / +1.56 | +0.26 / +0.13 |
| `picxfe` less its residual, April baseline / October history | 2.49 / 2.30 | 2.46 / 3.14 |

* **Data revision, about 0.5pp of the 2026Q1 gap.** The frozen record scores
  the August 2026 FRED snapshot (4.42%). The October LONGBASE, in which
  2026Q1 is history, has 3.94% for the same quarter, and its 2026Q1 index
  level equals the quarterly average of the current FRED snapshot (the
  snapshot starts in January 2026, so the 2025Q4 level is not checked). Against
  that data the miss is 1.17pp, not 1.65pp. For 2026Q2 the revision is 0.10pp.
* **2026Q1 is a residual of the price equation.** The residual of the `picxfe`
  equation at the data (`init_trac`) is +1.56pp in 2026Q1 on the October
  history, against +0.06pp in 2025Q4 and a standard deviation of 0.77pp over
  2021–25 (0.45pp over 2015–19). The April baseline carried +0.24pp. The
  part of `picxfe` that the equation accounts for was lower on the realised
  data (2.30) than in the April baseline (2.49). So the realised values of
  the equation's inputs do not explain the 2026Q1 rise: all of it is a
  price-equation shock about twice the 2021–25 standard deviation.
* **2026Q2 is accounted for by the equation at the realised inputs.** The
  2026Q2 residual is +0.13pp on the October history, smaller than the April
  baseline's +0.26pp. The gap is in the part the equation accounts for, 3.14
  against 2.46. Which of the equation's terms carry it was not computed, so
  this does not say how much is carry-over from 2026Q1 and how much is new
  movement in the inputs in 2026Q2.

The published −1.65pp and −0.65pp stand as the record against the data
available in August 2026. That file is frozen. The score on revised data, for all
four series, is a second record beside it:
`backtests/longbase_2026-04_vs_outturns_rev-2026-10.md`
(`scripts/score_april_revised.py`). GDP growth moves most after core PCE: the
errors go from +0.33 and +0.91pp to −0.07 and +0.19pp. The October-history figures above are pinned in
`tests/test_backtest.py::test_core_pce_2026q1_miss_is_a_price_equation_residual`.
The April-vintage figures come from `LONGBASE.TXT` at commit `2b62608^`; that
file is no longer vendored, so they are a recorded run (26 Nov 2026), not a
gate. The residuals are computed under VAR expectations with the expectation
terms at their data values, and no cause is assigned to the 2026Q1 residual
here.

## FRB/US against 50 years of US history (report, not a gate)

Tests 1 and 2 cannot show whether the Board's equations are right.
`scripts/historical_tracking.py` solves the model eight quarters ahead from 199
past quarters and compares it with what happened and with two simple rules. It
beats them clearly on the 10-year yield only. It is ahead on core inflation but
not clearly, and no better on GDP growth or unemployment. It is not a forecast
test: see [docs/historical-tracking.md](docs/historical-tracking.md).

## Test 5 — model-consistent expectations (opt-in) against pyfrbus and Laforte (2018)

`Frbus(path, mce=...)` swaps in the `<mce_equation>` variants of the selected
groups (`mcap`: 12 financial-market expectations; `wp`: `zpicxfe`, `zpieci`;
`all` adds the 11 `mcother` ones) and solves the window as one stacked
system. Leads past `end` read the input data (pyfrbus's terminal condition).
Newton stops on the step 2-norm (`xtol`) or, for MCE only, on the stacked
residual 2-norm (`ftol`, default 1e-8). The second rule is needed because on
80- and 160-quarter windows the residual reaches ~1.2e-9 by the third
iteration while the step norm stalls at a round-off floor above `xtol=1e-8`.
When the residual rule fires, the solver takes one more full Newton step and
keeps it if it evaluates cleanly and still meets `ftol`. Without that step the
residual rule can fire straight after a large step: under `wp` the 20-quarter
gate stopped at residual 3.6e-9 with `wpsn` 1.3e-4 away from pyfrbus (failing
the 1e-6 gate); with it, `wp` matches like the other modes. VAR solves never
use `ftol` (`tests/test_mce.py::test_var_solver_defaults_unchanged`).

**Against the Board's pyfrbus (hard gate).** 100bp shock (`rffintay_aerr` +1
in 2026Q3, demo fiscal configuration), 2026Q3–2031Q2, all 284 endogenous
variables. Committed references come from
`scripts/generate_vendor_mce_reference.sh` (the Board's pyfrbus with
`mce=...`, Newton at `xtol=1e-8`), and the `vendor-mce-reference` CI job
regenerates them fresh on every PR, for all four modes. Under `wp` the
vendor's Newton steps crawl at ~1.3e-8 and it raises at its default 50
iterations, so the `wp` reference is generated with
`maxiter=2000`. Getting under 1e-8 depends on the hardware (about 50 seconds
on one CI runner, over five minutes on another), and on the 2026Q1 window
stopping at `xtol` 3e-8 or 1e-7 moved the solution by < 1e-8. So the committed
`wp` reference and its CI regeneration both stop the vendor at 3e-8. On the
2026Q3 window this implementation is within 9.7e-9 of that reference. The gate on this implementation stays 1e-6.

| mode | max abs diff | max rel diff | worst cell |
|---|---|---|---|
| mcap | 1.4e-9 | 3.8e-10 | wpsn 2031Q2 |
| wp | 9.7e-9 | 9.8e-11 | wpsn 2029Q2 |
| mcap+wp | 7.1e-10 | 1.4e-10 | wpsn 2026Q3 |
| all | 1.5e-9 | 3.3e-11 | wpsn 2031Q2 |

(2026Q3 window. On the 2026Q1 window: 2.3e-9, 9.0e-9, 1.4e-9 and 2.1e-9 abs. On the
April 2026 vintage: 2.3e-9, 1.5e-8, 1.7e-9 and
1.2e-9 abs. Before the extra Newton step, mcap was 9.9e-10 and wp failed at 1.3e-4.)

Gate tolerance 1e-6 abs and rel, the same as Test 2.

**Against the Board's published MCE ping (slow gate).** Laforte (2018), FEDS
Notes, Figure 11, "New Version" (MCE for the financial and wage-price
sectors, footnote 3, so `mcap+wp`); values in
`docs/data/laforte2018_fig11_mce_ping.json`. Laforte shocked in 2020Q1, so
the like-for-like run is the same shock from 2020Q1 with the
`programs/pings.prg` settings over 160 quarters; the 2040Q1 run (the only one
gated until 18 November 2026) is kept as a second start date
(`results/expectations_comparison.md`).

| | 10y impact | output gap trough | unemployment peak | core PCE trough | rff q2 | rff q4 |
|---|---|---|---|---|---|---|
| Laforte 2018 | +0.156 | −0.186 (q6) | +0.098 (q4) | −0.0077 (q6) | 0.837 | 0.561 |
| **ours, mcap+wp, from 2020Q1 (like-for-like)** | **+0.155** | **−0.172 (q6)** | **+0.093 (q6)** | **−0.0088 (q6)** | **0.839** | **0.564** |
| ours, mcap+wp, from 2040Q1 | +0.154 | −0.181 (q6) | +0.117 (q6) | −0.0102 (q6) | 0.837 | 0.560 |
| ours, VAR, from 2040Q1 | +0.332 | −0.453 (q7) | +0.261 (q7) | −0.0342 (q8) | 0.825 | 0.503 |

Ratios to the figure, on both vintages (`scripts/laforte_start_date_evidence.py`,
CI run 44379823376):

| start, LONGBASE | output gap | unemployment | core PCE | 10y impact, ours − published | rff q1–q8, max abs diff |
|---|---|---|---|---|---|
| **2020Q1, October 2026** | **0.922×** | **0.951×** | **1.146×** | −0.0008pp | 0.0070pp |
| 2020Q1, April 2026 | 0.930× | 0.922× | 1.112× | −0.0007pp | 0.0063pp |
| 2030Q1, October 2026 (not gated) | 1.001× | 1.237× | 1.570× | −0.0027pp | 0.0043pp |
| 2030Q1, April 2026 (not gated) | 1.010× | 1.195× | 1.449× | −0.0022pp | 0.0046pp |
| 2040Q1, October 2026 | 0.968× | 1.203× | 1.328× | −0.0010pp | 0.0018pp |
| 2040Q1, April 2026 | 0.965× | 1.201× | 1.454× | −0.0017pp | 0.0018pp |

On Laforte's start date the financial block matches, the output gap and the
unemployment peak are 5–8% below the figure, and core inflation is 11–15%
above it. From later start dates unemployment (1.2×) and core inflation
(1.33–1.57×) are larger than published. The pyfrbus match above is the test of
the implementation; the gap is not tuned away.

Gate bands (`tests/test_mce.py`):

| quantity | 2040Q1 run (the only gate until 18 Nov 2026; unchanged) | 2020Q1 like-for-like run (new, primary) | observed, 2020Q1 (October / April) |
|---|---|---|---|
| rff q1–q8 | within 0.01pp | within 0.01pp | 0.0070 / 0.0063 |
| 10y impact | within 0.01pp | within 0.01pp | −0.0008 / −0.0007 |
| output gap trough | within 10% | within 10% | 0.922× / 0.930× |
| unemployment peak | within 25% | within 15% | 0.951× / 0.922× |
| core PCE trough | 1.0–1.6× | 1.0–1.3× | 1.146× / 1.112× |
| timing | none | gap and core troughs in q6 (as published); unemployment peak in q4–q6 (published q4) | q6, q6, q6 / q6, q6, q4 |

No band is wider than before. The output-gap band has only 2–3 points of
margin on the 2020Q1 run. As for the VAR gate, the 2020Q1 baseline is realised
history in today's LONGBASE, not the 2018 projection Laforte shocked, so the
like-for-like run is close to, not exactly, a replication.

**Is the gap the model vintage? No, not the coefficients.** Laforte ran the
November 2018 model; the vendored model.xml is the January 2021 release
(byte-identical to the frbus_package.zip the Board served in April 2022). The
November 2018 package is not vendored, but the Internet Archive holds the copy
served on 24 Jan 2019
(<https://web.archive.org/web/20190124190801id_/https://www.federalreserve.gov/econres/files/frbus_package.zip>,
zip sha1 e743dbe4382a155ddf02cece05a2134922f02824). Diffing its
`mods/model.xml` against ours, every standard and MCE equation, text and
coefficients:

- The wage-price block is identical: `picxfe`, `pieci`, `ptr`, and the VAR and
  MCE equations for `zpicxfe` and `zpieci`, every coefficient. The only
  wage-price differences are `y_pmo(1)` (0.000267 → 0) and an add-factor on
  the `pgfl`/`pgsl` identities.
- Elsewhere: `rbbbp` and `reqp` re-estimated; the January 2021 fiscal changes
  (`gfdbtn`, `gfdbtnp`, `gfsrpn`, `trpt`); longer trend-growth averages in
  `qecd`/`qeh`; the `rffrule` floor moved into `rff`; seven variables dropped.

`scripts/laforte_vintage_check.py` (`results/laforte_vintage_check.json`)
re-runs the Fig. 11 ping under mcap+wp:

| run | core PCE trough | ratio to published | output gap trough | unemployment peak |
|---|---|---|---|---|
| Laforte 2018 | −0.0077 (q6) | 1.00 | −0.186 (q6) | +0.098 (q4) |
| ours, from 2040Q1 | −0.0102 (q6) | 1.33 | −0.181 (q6) | +0.117 (q6) |
| ours, 2018 coefficients restored (all seven) | −0.0102 (q6) | 1.33 | −0.181 (q6) | +0.118 (q6) |
| ours, from 2030Q1 | −0.0121 (q7) | 1.57 | −0.187 (q5) | +0.121 (q6) |
| ours, from 2020Q1 (Laforte's dates) | −0.0088 (q6) | 1.15 | −0.172 (q6) | +0.093 (q6) |

(October 2026 vintage. On the April 2026 vintage the first three rows all gave
−0.0112 (q7), 1.45×, and the 2020Q1 row −0.0086 (q6), 1.11×, unemployment
peak in q4.)

Restoring every 2018 coefficient leaves the core trough unchanged, so the
coefficient vintage does not explain it. The shock date does matter: from
2020Q1 the trough is −0.0088 (1.15×) and the core and gap troughs fall in q6,
as in the note (the unemployment peak is q6 here against q4 in the note; on the
April 2026 vintage it was q4). That is evidence of
state dependence on the baseline, not a reproduction: our 2020Q1 baseline is
realised COVID-era history in the October 2026 LONGBASE, whereas Laforte shocked
the 2018 LONGBASE projection. That baseline is archived (the
`data_only_package.zip` captured on 21 Dec 2018, files dated 28 Nov 2018, zip
sha1 2283053f53a8b85a4d58ba99919df52dc4c06405) but only as an EViews database
(`longbase.edb`); its `HISTDATA.TXT` stops at 2018Q2, so the projection
cannot be read without EViews. The equation changes that are not coefficient
swaps (fiscal, `qecd`/`qeh`, `rffrule`) were not reversed. Reading: the
remaining gap is most likely the baseline data vintage, which this repo
cannot check.

VAR versus MCE on the headline experiments: `results/expectations_comparison.md`,
`results/expectations_matched_closures.md` (purchases multiplier on the
matched closures) and `results/episode_2022_tightening_mce_*.md` (the 2022–23
tightening); docs/benchmarks.md section 5 summarises them.

## How this is enforced in CI

`.github/workflows/ci.yml` gates every push and pull request on the tests
above. Apart from the backtest report, nothing below is `continue-on-error`, and the tolerances quoted above
are the ones asserted in code -- they are not to be loosened to make a build
pass.

| job | gate |
|---|---|
| `correctness-gates` | Test 1 (< 1e-8 abs, < 1e-10 rel), Test 2 vs the committed reference (< 1e-6 abs and rel), Test 3, the Test 4 fiscal multipliers, the scenario sweep, the benchmark grid and the 2022–23 episode, inflation transmission (including the Laforte VAR gates and the committed-JSON-is-current checks), the start-date findings for unemployment and for the oil shock, and Test 5 (MCE against the committed pyfrbus references and the two Laforte Fig. 11 runs), as separate steps, so a failure names the broken invariant |
| `vendor-reference` | Re-runs the Fed's pyfrbus from `vendor/pyfrbus_package` in a throwaway venv and gates this implementation against that **freshly generated** solution, not just the committed CSV; then `scripts/check_reference_drift.py` checks the committed anchor still matches the vendor package (< 1e-6 abs, < 1e-5 rel, an order of magnitude above the ~1.4e-8 build-to-build noise floor documented in Test 2b) |
| `vendor-mce-reference` | The same for Test 5: the Board's pyfrbus with `mce=...` for each of the four modes, this implementation's stacked solve against that fresh solution (< 1e-6), and the drift check on the committed MCE anchors |
| `long-solve-currentness` | Re-runs each long-solve script (`expectations_comparison.py`, `--matched`, `laforte_vintage_check.py`, `episode_2022_tightening.py --mce mcap` and `mcap+wp`) into a scratch directory and requires the committed `results/` file to equal it: JSON structure exactly, floats to 1e-6, rendered markdown as text (`scripts/check_results_current.py`). Under 3 minutes per file. The fresh files are uploaded as artifacts, so a stale file is refreshed from the run |
| `scheduled-validation` | Weekly (Mondays 05:17 UTC) and on demand: full suite on Python 3.11/3.12, the Test 4 fiscal-multiplier gate (`-m slow`), plus the vendor regeneration gate, so drift in transitive dependencies surfaces without a PR |
| `longbase-backtest` | Weekly, **non-gating** (`continue-on-error`): re-runs `scripts/backtest_longbase.py --fetch` against fresh FRED data and prints the LONGBASE-vs-outturn report |

`scripts/generate_vendor_reference.sh` takes an optional output path; CI passes
a scratch path so the committed anchor is never rewritten by a CI run (the job
additionally fails if `tests/data/` is modified in place).

## Solver equivalence notes

- Our solver is a per-period damped Newton on the full 284-equation
  simultaneous system with an analytic sparse Jacobian (sympy
  differentiation, `scipy.sparse.linalg.splu`), defaults `xtol=1e-8`,
  `rtol=5e-4`. The vendor decomposes each period into recursive/simultaneous
  blocks; both approaches solve the same F(x)=0, so solutions agree up to
  solver tolerance, as the tables show.
- MCE (opt-in, `Frbus(..., mce=...)`) is solved as one stacked-time system
  over the window (`src/frbus/mce.py`); pyfrbus also stacks the window
  (User Guide, "MCE Solver Algorithm") but duplicates the equation text per
  period, while we compile each equation once in period-relative form and
  place its Jacobian blocks for every period. Same equations, same unknowns,
  same terminal condition (input data after `end`), so the same F(x)=0; see
  "Test 5" for the agreement.

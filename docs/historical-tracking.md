# Does FRB/US track US history?

Matching the Board's own solver shows that this package runs FRB/US correctly.
It says nothing about whether the Board's equations describe the US economy.
This test compares them with what happened.

## The rules, written before the full run

Fixed on 28 December 2026. Before that, one trial had printed eight-quarter
solutions from four start dates (1980Q1, 1995Q1, 2007Q1, 2015Q1), with the
funds rate set by the model. Those four were seen; nothing else was.

- **Runs.** Start in every quarter from 1975Q1 to the last one with eight
  quarters of history. Solve eight quarters ahead with VAR expectations.
- **Main run.** All add-factors zero. The funds rate and every exogenous
  variable take their realised values. Fiscal switches as in LONGBASE.
- **Second run.** The same, but each equation keeps the average of its last
  eight residuals before the start date, as forecasters often do.
- **Variables.** Average annualised real GDP growth over the horizon; the
  unemployment rate; core PCE inflation over the last four quarters of the
  horizon; the 10-year Treasury yield. Horizons of four and eight quarters.
- **Simple rules to beat.** (1) Naive: GDP grows at its average of the previous
  40 quarters (or as many as exist, from 1962), and the other three stay where
  they were, with inflation at its last four-quarter rate. (2) A regression of
  the same outcome on its last value and a constant, fitted on all start dates.
- **Measure.** The ratio of root mean squared errors, with a two-sided
  Diebold-Mariano test (Harvey-Leybourne-Newbold correction, horizon minus one
  autocovariances).
- **Reading.** "Better" means a ratio below 1 with p below 0.05; "worse" means
  above 1 with p below 0.05; anything else is "no clear difference". Every
  cell is reported, also for 1975-84, 1985-2007 and 2008 on, and without start
  dates whose horizon touches 2020Q1-2021Q4.
- **No verdict on the evaluation page.** This is a report.

## This is not a forecast test

FRB/US has advantages here that a forecaster would not: its coefficients were
estimated on much of the same history, the data are revised, and it is told
the realised path of the funds rate, oil, foreign demand and tax rules. So a
win is weak evidence for the equations. A loss is stronger evidence against
them. The second simple rule is also fitted on all start dates, to share the
first of these advantages.

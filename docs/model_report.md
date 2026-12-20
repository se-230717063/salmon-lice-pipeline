# Model Report — Salmon lice forecasts

## 1. The problem card

| Row | Decision before fitting |
|---|---|
| Unit | One of the 40 cohort farms and one target ISO week T, identified by locality number and Monday. |
| Target | The average adult female lice per fish for T where M6 `valid_lice = 1`. Retain measured zeros and unusual high/low values. Exclude missing targets. No annual coverage filter. |
| Prediction time and horizon | Wednesday 12:00 UTC in T−1, five calendar days before the target Monday. Predict the next ISO reporting week. |
| Known at that time | Calendar, identity and measurements through T−2 under the Tuesday deadline assumption. Reports can be late or revised. The archive supports a retrospective simulation using latest revisions, with no guarantee of exact historical availability. |
| Decision it serves | A farm planner estimates inspection workload from expected lice intensity. A second decision flags farms for review at fixed analytical thresholds of 0.2 and 0.5 lice/fish. Neither threshold establishes legal compliance. |
| Cost of errors | For workload planning, comparable absolute misses in either direction waste capacity or leave work uncovered. MAE measures that error in lice/fish. A missed alert is more serious than an extra review, so report recall alongside precision, F1 and counts. |
| Baselines to beat | Farm mean from the fit period and persistence from T−2. Use the training-wide mean for unseen farms and the farm baseline if T−2 is missing. Apply the same fixed cutoffs to each forecast for alarms. |

### Evaluation decisions

Use ISO 2022–2025 for development and 2026-W01 through W48 inclusive for one final comparison. Before model fitting we saw aggregate 2026 event counts. Both M6 cutoffs were retained. Freeze the endpoint independently of forecast scores. Count observed positive spells by farm, flag starts after gaps as uncertain and avoid treating every positive week as an independent event.

For each held-out year starting in 2023, train only on earlier labels due by its first forecast. Exclude the immediately preceding week even at a year boundary. Tune Ridge on earlier data inside each split, using the last 12 available calendar weeks as inner validation with the same availability gap. Repeat for the final fit. Use mean absolute error to choose the penalty. Refit all preprocessing and farm means within each fit subset. Predict deviations from those means and add the means back.

Compare predictions on identical rows. Use paired four-week moving blocks of whole calendar weeks across farms, 10,000 draws with seed 42. Four weeks preserve short episodes and shared conditions over the rolling feature window. The test spans only 12 non-overlapping blocks, so interval endpoints may be unstable. Report the model minus baseline MAE and its 95% interval. For alarms, report denominators and undefined rates explicitly.

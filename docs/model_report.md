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

## 2. The training table

[build_training.py](../src/build_training.py) joins [calendar lags](../sql/build_training.sql) to the M6 serving table. The [primary key](../sql/training_schema.sql) is the farm and target Monday. The 20 December archive produces 7,152 labels from 2022-01-03 through 2026-11-23, including 6,004 development and 1,148 test rows. Of these, 359 lack a T−2 lice value and 270 lack all four prior lice reports in the window.

| ISO period | Cutoff | Positive weeks | Starts after a measured negative | Possible starts after a gap or at the boundary |
|---|---:|---:|---:|---:|
| 2022–2025 | 0.2 | 1,540 | 473 | 49 |
| 2022–2025 | 0.5 | 120 | 64 | 5 |
| 2026 W01–W48 | 0.2 | 314 | 87 | 0 |
| 2026 W01–W48 | 0.5 | 13 | 9 | 0 |

The `training_summary` function counts transitions within farm using the preceding calendar week, including across the split. A spell can span multiple rows. Starts provide a proxy for separate occasions. Nearby farms can still share exposure. Development counts describe the full partition before applying the label availability gap at each fit.

The [independent checks](../src/validate_training.py) compare target keys and values, uniqueness, source dates, issue time and feature values against the serving calendar. The [drill](../notebooks/check_m7_training.py) rebuilds twice on a copy, forces an insert failure after the drop and verifies the prior digest. In the clock drill one row claimed T−1 instead of T−2. The intact copy exited 0. The corrupted copy exited 1 with this message.

```text
STOP training_clock wrong prediction or source weeks=1
```

## 3. Leakage audit

All historical measurements use the latest archived revision. “Almost” means the reporting deadline has passed, but the archive cannot establish first publication for every old report. Late reports and revisions can make this backtest optimistic. A prospective evaluation needs timestamped vintages at every issue time.

| Feature or rule | Source | Available by Wednesday in T−1 | Fitted on |
|---|---|---|---|
| lice_lag_2 | serving_farm_week.lice at T−2 | Almost | Calendar lookup |
| lice_lag_3 | Same at T−3 | Almost | Calendar lookup |
| lice_lag_4 | Same at T−4 | Almost | Calendar lookup |
| temperature_lag_2 | serving_farm_week.temperature at T−2 | Almost | Calendar lookup |
| temperature_lag_3 | Same at T−3 | Almost | Calendar lookup |
| temperature_lag_4 | Same at T−4 | Almost | Calendar lookup |
| lice_mean_4w | Observed lice at T−5 through T−2 | Almost | Per-row mean over observed values, NULL if empty |
| week_sin | Target ISO week, 52-week cycle | Yes | Fixed calendar formula |
| week_cos | Target ISO week, 52-week cycle | Yes | Fixed calendar formula |
| Missing indicators | NULL values of the seven measurement features | Almost | Per-row missingness |
| Imputation medians | Measurement features | Yes, subject to archive limits | Fit subset of each fold |
| Scaling means and standard deviations | Imputed inputs | Yes, subject to archive limits | Fit subset of each fold |
| Farm level and fallback | Earlier eligible labels by locality and pooled | Yes, subject to archive limits | Fit subset of each fold |
| Range guard | Observed input bounds | Yes, subject to archive limits | Fit subset of each fold |
| Alarm cutoffs | M6 analytical thresholds | Yes | Fixed before fitting |
| Target | Valid T lice | No | Label only |

Exclude T−1 measurements, target-week reports and hits, annual counts and qualification, year completion, treatments without reliable availability, and retrieval timestamps as predictors. Retrieval time records our download. It cannot date first publication. Retain M6 primary-valid values including unusual and suspect observations. Strict-only filters, spike and run flags could use future neighbours or full-history statistics. Farm IDs index the baseline. The four-week count and date keys support validation.

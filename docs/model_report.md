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

Use ISO 2022–2025 for development and 2026-W01 through W48 inclusive for one final comparison. Before model fitting we saw aggregate 2026 event counts. Both M6 cutoffs were retained. The endpoint was fixed before forecast scoring. Count observed positive spells by farm, flag starts after gaps as uncertain and avoid treating every positive week as an independent event.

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
| Missing indicators | All inputs, with calendar indicators always false | Almost | Per-row missingness |
| Imputation medians | Measurement features | Yes, subject to archive limits | Fit subset of each fold |
| Scaling means and standard deviations | Imputed inputs | Yes, subject to archive limits | Fit subset of each fold |
| Farm level and fallback | Earlier eligible labels by locality and pooled | Yes, subject to archive limits | Fit subset of each fold |
| Range guard | Observed input bounds | Yes, subject to archive limits | Fit subset of each fold |
| Alarm cutoffs | M6 analytical thresholds | Yes | Fixed before fitting |
| Target | Valid T lice | No | Label only |

Exclude T−1 measurements, target-week reports and hits, annual counts and qualification, year completion, treatments without reliable availability, and retrieval timestamps as predictors. Retrieval time records our download. It cannot date first publication. Retain M6 primary-valid values including unusual and suspect observations. Strict-only filters, spike and run flags could use future neighbours or full-history statistics. Farm IDs index the baseline. The four-week count and date keys support validation.

## 4. Baselines and evaluation design

The [baseline code](../src/forecast.py) forecasts known cohort farms into later weeks. Unseen farms use the pooled training mean. Persistence takes the most recent due calendar value or falls back to the farm baseline. Every forecast faces the same observed targets, including those with gaps in history. A persistence alert therefore repeats the last due week's threshold decision when the measurement exists.

The first test target is Monday 2025-12-29 (ISO 2026-W01). Its forecast uses labels through Monday 2025-12-15. The same gap applies before each validation block. The fitted functions stay fixed during each holdout. Features advance as new reports become due. This evaluates successive weekly decisions, not a single forecast made for an entire year. Choose the comparator by pooled development MAE before final scoring.

## 5. Models and tuning

[FarmRidge](../src/forecast.py) is a scikit-learn Pipeline estimator. It subtracts fit-only farm means from labels and learns the residual with a shared pipeline. The nine raw features receive median imputation plus a missingness indicator for each input. StandardScaler precedes Ridge with the SVD solver. The farm mean is added back and forecasts are floored at zero. Any observed input outside its fit range sends the row to the farm baseline, including in tuning and interval estimation.

Each outer fit uses three expanding inner folds with four-week validation windows ending at the last due label. The first outer holdout uses only 2022 for tuning. Choose the lowest mean fold MAE over alpha values 0.01, 0.1, 1, 10, 100 and 1000, breaking ties toward the smaller penalty. Each split learns new means, bounds, medians, scaling and coefficients. Alarm cutoffs remain fixed.

## 6. Diagnosis

| Forecast | Train MAE | Test MAE |
|---|---:|---:|
| farm_mean | 0.124569 | 0.117990 |
| persistence | 0.101777 | 0.085652 |
| ridge | 0.104967 | 0.097118 |

The main limitation appears to be too little additional information beyond persistence. Ridge already trails persistence on the fit rows, and its held-out error is lower than its training error. This pattern gives little support to high variance as the main problem. Ridge improves on the farm mean but smooths abrupt changes. The largest standardized measurement coefficient is on T−2 lice (0.05105). The available inputs do not tell us when husbandry changes occur.

## 7. The ceiling

On 5,664 fit pairs with T−2 lice, the correlation of the current and lagged deviations from the same fit-only farm level is 0.38513. Under the lecture's stationary linear assumptions, the relative RMSE for this single lag is √(1−φ²) = 0.92286 against the farm level. This is a modest linear signal. It does not bound MAE or the contribution of other features. The test results likewise support using recent measurements over a fixed farm mean, but offer no evidence that the Ridge adjustments improve on persistence.

## 8. Results

Errors are in adult female lice per fish. The model scores include all guard fallbacks.

| Holdout | Fit rows | Scored | Alpha | Farm mean | Persistence | Ridge | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2023 | 1473 | 1550 | 1000 | 0.116252 | 0.068374 | 0.106939 | 16 |
| 2024 | 3025 | 1352 | 1000 | 0.145104 | 0.109837 | 0.128509 | 4 |
| 2025 | 4375 | 1599 | 100 | 0.139842 | 0.135779 | 0.128303 | 20 |
| 2026 test | 5977 | 1148 | 1000 | 0.117990 | 0.085652 | 0.097118 | 3 |

Pooled development MAE was 0.104775 for persistence and 0.133299 for the farm mean. Persistence was therefore the reference before final scoring. Ridge led in the 2025 holdout only.

### Review alarms

Each forecast triggers an alert at or above the listed cutoff. Brackets show 95% block intervals conditional on a defined denominator. TP, FP and FN count true alerts, false alerts and missed positives.

| Cutoff | Forecast | TP | FP | FN | Precision | Recall | F1 |
|---|---|---:|---:|---:|---|---|---|
| 0.2 | farm_mean | 84 | 170 | 230 | 0.3307 [0.2077, 0.4286] | 0.2675 [0.2094, 0.3125] | 0.2958 [0.2137, 0.3533] |
| 0.2 | persistence | 183 | 117 | 131 | 0.6100 [0.5667, 0.6618] | 0.5828 [0.5355, 0.6580] | 0.5961 [0.5631, 0.6441] |
| 0.2 | ridge | 178 | 185 | 136 | 0.4904 [0.4178, 0.5612] | 0.5669 [0.4774, 0.6538] | 0.5258 [0.4490, 0.5969] |
| 0.5 | farm_mean | 0 | 0 | 13 | undefined | 0.0000 [0.0000, 0.0000] | 0.0000 [0.0000, 0.0000] |
| 0.5 | persistence | 2 | 12 | 11 | 0.1429 [0.0000, 0.2857] | 0.1538 [0.0000, 0.3333] | 0.1481 [0.0000, 0.2727] |
| 0.5 | ridge | 0 | 6 | 13 | 0.0000 [0.0000, 0.0000] | 0.0000 [0.0000, 0.0000] | 0.0000 [0.0000, 0.0000] |

At 0.2 the base rate was 27.35%. Persistence caught 183 cases with fewer false alerts than Ridge. At 0.5 the base rate was 1.13% and only nine observed starts occurred. Ridge missed all 13 positive weeks. Resampling those same observations cannot generate a true positive for Ridge, so its zero-width recall interval gives no assurance about future performance. Neither rule is reliable enough to replace inspections.

## 9. Uncertainty

Ridge minus persistence MAE was **+0.011466 lice/fish**, with a **95% interval of [+0.003780, +0.021428]**. Both endpoints favour persistence. The [paired calculation](../src/evaluation.py) sums both forecasts' absolute-error differences on the same sampled weeks and divides by the number of sampled reports. Each draw selects four-week blocks with replacement from overlapping starts, keeping all farms together. This preserves common conditions and short serial dependence. The short test period limits inference about other years.

## 10. The model card

The [JSON card](../models/lice_forecast.json) records the rebuild ID, fitted settings, complete fold scores, event denominators and guard counts. The [saved Ridge pipeline](../models/lice_forecast.joblib) uses alpha 1000 and fell back on three test rows. The final fit used 5,977 reports after the availability gap. Use persistence for planning on this evidence. The saved estimator documents the evaluated Ridge alternative.

## 11. What would change the answer

First retain dated releases for each farm-week to reconstruct the exact information available on Wednesday. Then collect intervention decisions with reliable decision times and evaluate on another untouched season. Additional high-lice spells would be especially valuable for estimating missed-alert risk.

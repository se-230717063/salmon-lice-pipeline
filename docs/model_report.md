# Model report | Weekly salmon lice intensity

## 1. The Problem Card

| Row | Answer |
| --- | --- |
| Unit | One farm and target ISO Monday in the original 40-farm cohort. |
| Target | Observed M6 valid_lice adult female lice/fish in target week T, including zeros. Restrict scoring to observed valid targets. |
| Prediction time and horizon | Wednesday 12:00 UTC in T-1 for the next ISO week using T-2 and older |
| Known at that time | Calendar and eligible lagged reports under the reporting assumption below. |
| Decision | Plan next-week inspection workload. Flag projected exceedances for review. |
| Cost of errors | Staffing error grows with absolute intensity error. A missed high week can delay review, while a false alarm consumes inspection time. |
| Baselines to beat | Local historical mean and persistence. The stronger control is selected by pooled development MAE. |

The fixed M6 review cutoffs are not legal determinations. The regression question determines model choice. Alarm metrics describe the same continuous forecasts.

| Period | Limit | Rows | Positive weeks | Confirmed starts | Starts after gap or boundary |
| --- | --- | --- | --- | --- | --- |
| development | 0.200000 | 6004 | 1540 | 473 | 49 |
| test | 0.200000 | 1148 | 314 | 87 | 0 |
| development | 0.500000 | 6004 | 120 | 64 | 5 |
| test | 0.500000 | 1148 | 13 | 9 | 0 |

Adjacent positive weeks at the same farm can describe one continuing event. A missing predecessor leaves the start uncertain. These counts approximate separate occasions and cannot establish independence.

## 2. The Training Table

After the serving step and before validation, [build_training.py](../src/build_training.py) drops, creates and populates training_farm_week in one transaction. The [schema](../sql/training_schema.sql) keys locality and target Monday. Exact dated joins retain missing weeks across ISO years. 7152 rows span 2022-01-03 through 2026-11-23. 359 lack the nearest observation and 270 have no valid lice in the rolling window.

The validator reconstructs each feature and source Monday, target, issue time and unique grain independently. The disposable [failure drill](../notebooks/check_m7_training.py) moved the latest source to T-1. An injected insert failure also preserved the prior table. [Full evidence](evidence/m7_training.txt).

```text
STOP training_clock wrong prediction or source weeks=1 exit_code= 1
PASS restored training table exit_code= 0
```

## 3. Leakage Audit

| Feature | Comes from | Becomes known at | Known by prediction time? | Fitted on | Leakage risk | Mitigation |
| --- | --- | --- | --- | --- | --- | --- |
| lice_lag_2 | serving_farm_week.lice | T-2 after reporting | Almost | Unfitted | Delayed or revised | Recent level and change. Exact valid Monday only |
| lice_lag_3 | serving_farm_week.lice | T-3 after reporting | Almost | Unfitted | Delayed or revised | Recent level and change. Exact valid Monday only |
| lice_lag_4 | serving_farm_week.lice | T-4 after reporting | Almost | Unfitted | Delayed or revised | Recent level and change. Exact valid Monday only |
| temperature_lag_2 | serving_farm_week.temperature | T-2 after reporting | Almost | Unfitted | Delayed or revised | Recent thermal conditions. Exact valid Monday only |
| temperature_lag_3 | serving_farm_week.temperature | T-3 after reporting | Almost | Unfitted | Delayed or revised | Recent thermal conditions. Exact valid Monday only |
| temperature_lag_4 | serving_farm_week.temperature | T-4 after reporting | Almost | Unfitted | Delayed or revised | Recent thermal conditions. Exact valid Monday only |
| lice_mean_4w | serving_farm_week.lice | Latest report through T-2 | Almost | Unfitted | Gaps | Smooth valid T-5 through T-2 slots. Empty windows remain null |
| week_sin | serving_farm_week.iso_week | Calendar | Yes | Fixed | Season wrap | Phase from ISO week minus one over 52 weeks |
| week_cos | serving_farm_week.iso_week | Calendar | Yes | Fixed | Season wrap | Phase from ISO week minus one over 52 weeks |
| Local offset and pooled fallback | training_farm_week.locality_no and target_lice | Before issue | Yes | Each fit | Future farm outcomes | Subtract fitted farm mean. Use global mean for unseen farms |
| Persistence | lice_lag_2 and local level | Before issue | Almost | Each fit | Missing current record | Use local level on missing |
| Missing indicators | All nine input columns | Before issue | Yes | Fixed Ridge flags | Reporting bias | One flag per input, no future filling |
| Median and standardization | Lag, mean and seasonal columns | Before issue | Yes | Each fit | Distribution leakage | Pipeline imputer, flags and scaler |
| Slope and intercept | Residual target and standardized inputs | Before issue | Yes | Each fit | Target leakage | Refit after each embargo |
| Range guard | Observed training minima and maxima | Before issue | Yes | Each fit | Extreme values | Return farm level outside training range |
| Ridge alpha | Earlier validation MAE | Before issue | Yes | Inner windows | Optimism | Select inside each origin |
| Alarm definitions | Existing M6 cutoffs | Before issue | Yes | Fixed | Outcome-driven tuning | No cut optimization |
| Forest inputs and settings | Same archived rows, development only | Before issue | Yes | Inner windows | Search bias | See supplementary audit. No historical forest score |

The availability label "Almost" assumes that a report for T-2 is available after the following Tuesday deadline. Retrieval times cannot prove first availability or exclude later revisions. The selected cohort also reflects historical reporting activity. Results condition on observed target reports. Full-history cleaning flags can change across snapshots. Both ordinary and valid unusual readings contribute identically. Neither flag identity nor annual coverage enters the fitted inputs.

**Removed features and reasons.** We excluded T-1 and target measurements, target-week treatment, annual aggregates, revision times and geographical proxies. They are late, potentially retrospective or outside the feature contract. Only the calendar uses target-week information.

## 4. Baselines and Evaluation Design

We fitted Ridge on eligible labels from 2022-01-03 to 2025-12-15. Each annual development origin excludes the Monday immediately before it. Each forecast uses only lags eligible at issue time. The historical evaluation covers 2025-12-29 through 2026-11-23 (1148 reports). MAE is primary because a single extreme should not dominate staffing costs. RMSE highlights large deviations.

The original project recorded aggregate event counts before fitting. The frozen Ridge comparison is historical. This rebuild replays an already reviewed test and provides no fresh independent evaluation. The [forest comparison](development_analysis.md) is confined to earlier development years.

## 5. Models and Tuning

We fitted farm offsets and a shared Ridge correction using fold medians, missing flags and standardized features. We truncated negative predictions at zero. The range guard fell back on 3 test rows. Minimum mean MAE over three expanding four-week inner validation blocks in the last 12 due weeks of each fit. One label week embargo. Final alpha 1000.0.

| Alpha | Mean inner MAE |
| --- | --- |
| 0.01 | 0.188838 |
| 0.1 | 0.188837 |
| 1.0 | 0.188829 |
| 10.0 | 0.188751 |
| 100.0 | 0.188047 |
| 1000.0 | 0.183704 |

## 6. Diagnosis

| Period | Method | Fit MAE | Evaluation MAE | Fit RMSE | Evaluation RMSE | Relative MAE gain over persistence |
| --- | --- | --- | --- | --- | --- | --- |
| Historical | farm_mean | 0.124569 | 0.117990 | 0.260097 | 0.155784 | -0.377541 |
| Historical | persistence | 0.101777 | 0.085652 | 0.278152 | 0.155571 | 0.000000 |
| Historical | ridge | 0.104967 | 0.097118 | 0.237347 | 0.138168 | -0.133865 |

| Origin | Fit rows | Evaluation rows | Alpha | Guard falls | Fit Ridge MAE | Outer Ridge MAE |
| --- | --- | --- | --- | --- | --- | --- |
| 2023 | 1473 | 1550 | 1000.000000 | 16 | 0.096944 | 0.106939 |
| 2024 | 3025 | 1352 | 1000.000000 | 4 | 0.084078 | 0.128509 |
| 2025 | 4375 | 1599 | 100.000000 | 20 | 0.093200 | 0.128303 |

The historical Ridge test error is below its fit error. A simple fit gap does not explain why persistence wins. Later development folds show larger generalization gaps. Coefficient and upper-tail sensitivity are reported in the supplement. Missing recent measurements and unpredictable jumps limit information.

## 7. The Ceiling

We subtracted training farm means from the target and eligible T-2 reading on 5664 paired training rows. Correlation phi is 0.38513366. For a stable single linear signal, sqrt(1 - phi squared) gives 0.9228608 relative residual RMSE versus the farm level. This leaves little room for that signal alone. It cannot bound MAE or nonlinear forecasts. Persistence can still win under absolute loss.

## 8. Results

| Method | Pooled development MAE | Historical test MAE | Historical test RMSE |
| --- | --- | --- | --- |
| farm_mean | 0.133299 | 0.117990 | 0.155784 |
| persistence | 0.104775 | 0.085652 | 0.155571 |
| ridge | 0.121007 | 0.097118 | 0.138168 |

| Cutoff | Method | Precision | Recall | F1 | F2 | TP | FP | TN | FN | FPR | Alert fraction | AP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.2 | farm_mean | 0.330709 | 0.267516 | 0.295775 | 0.278146 | 84 | 170 | 664 | 230 | 0.203837 | 0.221254 | 0.322217 |
| 0.2 | persistence | 0.610000 | 0.582803 | 0.596091 | 0.588046 | 183 | 117 | 717 | 131 | 0.140288 | 0.261324 | 0.567517 |
| 0.2 | ridge | 0.490358 | 0.566879 | 0.525849 | 0.549722 | 178 | 185 | 649 | 136 | 0.221823 | 0.316202 | 0.501642 |
| 0.5 | farm_mean | undefined | 0.000000 | 0.000000 | 0.000000 | 0 | 0 | 1135 | 13 | 0.000000 | 0.000000 | 0.028909 |
| 0.5 | persistence | 0.142857 | 0.153846 | 0.148148 | 0.151515 | 2 | 12 | 1123 | 11 | 0.010573 | 0.012195 | 0.077971 |
| 0.5 | ridge | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0 | 6 | 1129 | 13 | 0.005286 | 0.005226 | 0.078983 |

Alarm decisions apply the fixed target cutoff to continuous intensity. Average precision (AP) uses the continuous ranking. Undefined precision means no alerts. The guarded Ridge missed every critical positive in this historical comparison. Do not rely on it to trigger critical action.

## 9. Uncertainty

Historical Ridge MAE 0.097118 versus persistence 0.085652 lice/fish. Ridge minus persistence 0.011466, paired 95% interval [0.003780, 0.021428]. Persistence has lower error.

We used 10000 paired moving-block draws, seed 42, over 48 test weeks. Each 4-week block includes all farms to retain common shocks and short dependence over the rolling window. Longer dependence and limited nonoverlapping blocks can make intervals unstable. The same guarded forecasts enter the MAE and interval.

## 10. The Model Card

[Original card](../models/original/lice_forecast.json) and [archived estimator](../models/original/lice_forecast.joblib) correspond to `8f9560c874d740b39c3dbe99df5d2082` at 2026-12-20T11:20:27+00:00. [Replay card](../models/lice_forecast.json) and [estimator](../models/lice_forecast.joblib) use run `327996c205c24eaf9b47069c2bf4c656`. The runner passes the actual build ID. The original protocol and nine inputs are unchanged.

## 11. What Would Change the Answer

Collect publication vintages and a larger set of independent onset episodes. Prioritize a prospective comparison before adopting any challenger. Keep persistence for the current planning decision.

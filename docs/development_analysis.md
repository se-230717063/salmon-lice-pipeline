# Supplementary development comparison

The development comparison uses the same forecast clock and 40 localities. 6004 observed rows in the archive from 2022-01-03 through 2025-12-22 support 4501 outer predictions from 2023-01-02 through 2025-12-22. Supplementary annual development only. No forest test score.

## Selection and leakage controls

The original Ridge design remains fixed. At each annual origin, all methods used the same eligible rows. We first selected an input group with the reference forest and then varied one capacity setting at a time. Selection minimized mean MAE across three equally weighted four-week validation blocks with a one-week label embargo. The first configuration resolved ties. Outer outcomes played no role in selection.

| Feature | Comes from | Becomes known at | Known by prediction time? | Fitted on | Leakage risk | Mitigation |
| --- | --- | --- | --- | --- | --- | --- |
| Base inputs | M6 serving via training_farm_week | Through T-2 | Almost | Fixed | Revisions | See main audit for each source |
| growth | lice_lag_2 minus lice_lag_3 | After T-2 report | Almost | Fixed | Gaps | Missing if either slot absent |
| volatility | Sample SD of available lice T-2 to T-4 | After T-2 report | Almost | Fixed | Thin history | Require two observed values |
| thermal | lice_lag_2 times temperature_lag_2 | After both reports | Almost | Fixed | Misaligned exposure | Same Monday only |
| Historical mean | training_farm_week.target_lice | Before origin | Yes | Each train fold | Future outcome | All eligible training labels only |
| Mean imputation and missing flags | Selected continuous columns | Before origin | Yes | Each train fold | Future distribution | Pipeline mean and training-missing indicators |
| Group and tree choices | Earlier fold errors | Before origin | Yes | Inner validation | Multiple comparisons | Finite design, no test access |
| Leaf values | Training features and labels | Before origin | Yes | Each train fold | Overfit | Depth and leaf constraints |

All candidates use the same M6 validity rules. The original forecast audit covers offsets, scaling, Ridge penalty and fixed cutoffs. Growth captures momentum, variation describes instability and the product allows temperature-dependent history. No claim of causation follows.

| Group | Inputs |
| --- | --- |
| base | lice_lag_2, lice_lag_3, lice_lag_4, temperature_lag_2, temperature_lag_3, temperature_lag_4, lice_mean_4w, week_sin, week_cos |
| no_temp | lice_lag_2, lice_lag_3, lice_lag_4, lice_mean_4w, week_sin, week_cos |
| no_season | lice_lag_2, lice_lag_3, lice_lag_4, temperature_lag_2, temperature_lag_3, temperature_lag_4, lice_mean_4w |
| no_roll | lice_lag_2, lice_lag_3, lice_lag_4, temperature_lag_2, temperature_lag_3, temperature_lag_4, week_sin, week_cos |
| dynamics | lice_lag_2, lice_lag_3, lice_lag_4, temperature_lag_2, temperature_lag_3, temperature_lag_4, lice_mean_4w, week_sin, week_cos, growth, volatility, thermal |

| Configuration | Trees | Depth | Minimum leaf | Feature fraction |
| --- | --- | --- | --- | --- |
| reference | 64 | 7 | 2 | 1.000000 |
| shallow | 64 | 4 | 2 | 1.000000 |
| larger_leaf | 64 | 7 | 8 | 1.000000 |
| subspace | 64 | 7 | 2 | 0.600000 |
| more_trees | 96 | 7 | 2 | 1.000000 |

| Origin | Last training label | Selected inputs | Selected configuration |
| --- | --- | --- | --- |
| 2023 | 2022-12-19 | no_roll | larger_leaf |
| 2024 | 2023-12-18 | no_temp | subspace |
| 2025 | 2024-12-16 | no_temp | reference |
| Refit | 2025-12-22 | no_temp | shallow |

Mean inner MAE by group and then by configuration. Outer results come from the annual choices. The final saved refit uses all eligible development labels and is not scored as a test.

| Origin | base | no_temp | no_season | no_roll | dynamics |
| --- | --- | --- | --- | --- | --- |
| 2023 | 0.126997 | 0.118154 | 0.116335 | 0.116222 | 0.123422 |
| 2024 | 0.087704 | 0.087175 | 0.088215 | 0.090236 | 0.087643 |
| 2025 | 0.165323 | 0.162907 | 0.164847 | 0.169229 | 0.168016 |
| Refit | 0.168921 | 0.165099 | 0.174515 | 0.168151 | 0.173490 |

| Origin | reference | shallow | larger_leaf | subspace | more_trees |
| --- | --- | --- | --- | --- | --- |
| 2023 | 0.116222 | 0.111098 | 0.106880 | 0.115960 | 0.116141 |
| 2024 | 0.087175 | 0.087132 | 0.087784 | 0.086754 | 0.087332 |
| 2025 | 0.162907 | 0.164808 | 0.168954 | 0.165088 | 0.163206 |
| Refit | 0.165099 | 0.162517 | 0.170324 | 0.164640 | 0.165052 |

## Regression

| Period | Method | Fit MAE | Evaluation MAE | Fit RMSE | Evaluation RMSE | Relative MAE gain over persistence |
| --- | --- | --- | --- | --- | --- | --- |
| 2023 | farm_mean | 0.106626 | 0.116252 | 0.194644 | 0.151605 | -0.700226 |
| 2023 | persistence | 0.092779 | 0.068374 | 0.223017 | 0.115563 | 0.000000 |
| 2023 | ridge | 0.096944 | 0.106939 | 0.184526 | 0.141060 | -0.564016 |
| 2023 | historical | 0.136373 | 0.105741 | 0.220657 | 0.128186 | -0.546502 |
| 2023 | forest | 0.074644 | 0.069325 | 0.155679 | 0.107445 | -0.013909 |
| 2024 | farm_mean | 0.101389 | 0.145104 | 0.166196 | 0.383536 | -0.321081 |
| 2024 | persistence | 0.079659 | 0.109837 | 0.175285 | 0.331421 | 0.000000 |
| 2024 | ridge | 0.084078 | 0.128509 | 0.150180 | 0.370347 | -0.169991 |
| 2024 | historical | 0.115847 | 0.147403 | 0.178998 | 0.388581 | -0.342010 |
| 2024 | forest | 0.062948 | 0.106776 | 0.108804 | 0.356652 | 0.027870 |
| 2025 | farm_mean | 0.116863 | 0.139842 | 0.245849 | 0.290919 | -0.029926 |
| 2025 | persistence | 0.088667 | 0.135779 | 0.228787 | 0.372872 | 0.000000 |
| 2025 | ridge | 0.093200 | 0.128303 | 0.210627 | 0.285509 | 0.055061 |
| 2025 | historical | 0.128564 | 0.142878 | 0.255643 | 0.287793 | -0.052284 |
| 2025 | forest | 0.074960 | 0.114231 | 0.165935 | 0.302027 | 0.158700 |

| Method | Pooled MAE | Pooled RMSE | Fractional MAE gain over persistence |
| --- | --- | --- | --- |
| farm_mean | 0.133299 | 0.286648 | -0.272244 |
| persistence | 0.104775 | 0.294932 | 0.000000 |
| ridge | 0.121007 | 0.277507 | -0.154931 |
| historical | 0.131448 | 0.283616 | -0.254582 |
| forest | 0.096528 | 0.273112 | 0.078712 |

The Random Forest Regressor reduced pooled development MAE by 7.87% relative to persistence. This estimate covers 2023–2025 only. Later outer errors exceed apparent training errors, consistent with variance or temporal drift. Removing temperature in later folds is a local selection result. It cannot establish that temperature has no predictive value.

## Diagnosis

| Origin | Alpha | Guard rows | Upper percentile removal coefficient movement | Training phi | Relative RMSE |
| --- | --- | --- | --- | --- | --- |
| 2023 | 1000.000000 | 16 | 0.011221 | 0.308087 | 0.951358 |
| 2024 | 1000.000000 | 4 | 0.012940 | 0.420858 | 0.907127 |
| 2025 | 100.000000 | 20 | 0.072653 | 0.510334 | 0.859976 |

Maximum standardized coefficient span 0.058519. The Euclidean movement after a training-only refit without the upper percentile includes changes in scaling and offsets. Sensitivity is largest in the last fold. Scoring retained extreme observations. The limited T-2 signal and abrupt jumps constrain critical warnings even when average error improves.

| Coefficient | 2023 | 2024 | 2025 |
| --- | --- | --- | --- |
| lice_lag_2 | 0.022707 | 0.030250 | 0.081226 |
| lice_lag_3 | 0.006013 | 0.007756 | -0.013397 |
| lice_lag_4 | -0.005627 | -0.001401 | -0.033728 |
| temperature_lag_2 | 0.004925 | 0.003575 | 0.014943 |
| temperature_lag_3 | 0.005474 | 0.002549 | 0.004783 |
| temperature_lag_4 | 0.004541 | -0.000375 | -0.000051 |
| lice_mean_4w | 0.015305 | 0.023353 | 0.068995 |
| week_sin | -0.008512 | -0.004761 | -0.004595 |
| week_cos | 0.007675 | 0.009555 | 0.013419 |
| missing_lice_lag_2 | 0.000690 | 0.000348 | 0.007995 |
| missing_lice_lag_3 | 0.001132 | 0.000988 | 0.011555 |
| missing_lice_lag_4 | -0.002469 | -0.003206 | -0.002894 |
| missing_temperature_lag_2 | -0.002476 | -0.000492 | -0.001106 |
| missing_temperature_lag_3 | -0.003181 | -0.002760 | -0.008997 |
| missing_temperature_lag_4 | -0.004245 | -0.005555 | -0.004670 |
| missing_lice_mean_4w | -0.003275 | -0.004347 | -0.015876 |
| missing_week_sin | 0.000000 | 0.000000 | 0.000000 |
| missing_week_cos | 0.000000 | 0.000000 | 0.000000 |

## Fixed exceedance analysis

| Cutoff | Method | Precision | Recall | F1 | F2 | TP | FP | TN | FN | FPR | Alert fraction | AP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.2 | farm_mean | 0.276256 | 0.209343 | 0.238189 | 0.220000 | 242 | 634 | 2711 | 914 | 0.189537 | 0.194623 | 0.294577 |
| 0.2 | persistence | 0.590135 | 0.569204 | 0.579480 | 0.573271 | 658 | 457 | 2888 | 498 | 0.136622 | 0.247723 | 0.560212 |
| 0.2 | ridge | 0.448361 | 0.473183 | 0.460438 | 0.468001 | 547 | 673 | 2672 | 609 | 0.201196 | 0.271051 | 0.462007 |
| 0.2 | historical | undefined | 0.000000 | 0.000000 | 0.000000 | 0 | 0 | 3345 | 1156 | 0.000000 | 0.000000 | 0.238862 |
| 0.2 | forest | 0.573123 | 0.627163 | 0.598926 | 0.615554 | 725 | 540 | 2805 | 431 | 0.161435 | 0.281049 | 0.584423 |
| 0.5 | farm_mean | undefined | 0.000000 | 0.000000 | 0.000000 | 0 | 0 | 4424 | 77 | 0.000000 | 0.000000 | 0.029883 |
| 0.5 | persistence | 0.171875 | 0.142857 | 0.156028 | 0.147849 | 11 | 53 | 4371 | 66 | 0.011980 | 0.014219 | 0.105788 |
| 0.5 | ridge | 0.146341 | 0.077922 | 0.101695 | 0.085960 | 6 | 35 | 4389 | 71 | 0.007911 | 0.009109 | 0.077615 |
| 0.5 | historical | undefined | 0.000000 | 0.000000 | 0.000000 | 0 | 0 | 4424 | 77 | 0.000000 | 0.000000 | 0.014914 |
| 0.5 | forest | 0.212121 | 0.181818 | 0.195804 | 0.187166 | 14 | 52 | 4372 | 63 | 0.011754 | 0.014663 | 0.092823 |

| Limit | Positive rows | Fraction | Farms | Runs | Multiweek runs | Confirmed starts | Unknown predecessor | Continuations | Jumps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.2 | 1156 | 0.256832 | 38 | 395 | 232 | 369 | 21 | 766 | 281 |
| 0.5 | 77 | 0.017107 | 21 | 49 | 20 | 45 | 3 | 29 | 62 |

| Limit | Method | Runs hit | Missed starts | Missed jumps | False alarms missing T-2 |
| --- | --- | --- | --- | --- | --- |
| 0.2 | farm_mean | 103 | 276 | 205 | 39 |
| 0.2 | persistence | 220 | 269 | 217 | 39 |
| 0.2 | ridge | 192 | 235 | 180 | 23 |
| 0.2 | historical | 0 | 369 | 281 | 0 |
| 0.2 | forest | 237 | 244 | 189 | 7 |
| 0.5 | farm_mean | 0 | 45 | 62 | 0 |
| 0.5 | persistence | 8 | 44 | 59 | 0 |
| 0.5 | ridge | 5 | 44 | 59 | 0 |
| 0.5 | historical | 0 | 45 | 62 | 0 |
| 0.5 | forest | 12 | 42 | 57 | 0 |

Consecutive positive Mondays at a farm form an observed run. Any alert within a run counts as a detection, including late alerts. A gap breaks the run without implying recovery. Starts require a preceding measured value below the limit. T-1 is used only after scoring for this attribution. A jump rises by at least the early cutoff from T-2. Neither repeated weeks nor runs are demonstrably independent. Sparse starts, the observation gap and absolute-loss tuning limit critical sensitivity. AP ranks continuous predictions. Undefined precision means no alerts.

## Paired uncertainty

We used 10000 shared moving-block draws with seed 42 and blocks of 4 complete weeks, preserving within-week common conditions and short farm dependence. We recomputed each paired difference on the sampled rows and excluded draws without events from F2 intervals. Percentiles condition on these fitted predictions and do not include search uncertainty.

| MAE or F2 cutoff | Difference | Estimate | Low 95% | High 95% | Skipped |
| --- | --- | --- | --- | --- | --- |
| mae | ridge-persistence | 0.016233 | 0.007784 | 0.024837 | 0 |
| mae | forest-persistence | -0.008247 | -0.014436 | -0.001960 | 0 |
| mae | forest-ridge | -0.024480 | -0.030468 | -0.017733 | 0 |
| 0.2 | ridge-persistence | -0.105269 | -0.151757 | -0.058981 | 0 |
| 0.2 | forest-persistence | 0.042284 | 0.018070 | 0.067584 | 0 |
| 0.2 | forest-ridge | 0.147553 | 0.098624 | 0.197050 | 0 |
| 0.5 | ridge-persistence | -0.061890 | -0.137860 | 0.020317 | 0 |
| 0.5 | forest-persistence | 0.039316 | -0.046519 | 0.095417 | 0 |
| 0.5 | forest-ridge | 0.101206 | -0.001167 | 0.150929 | 0 |

The forest improved development MAE and F2 at 0.2 relative to Ridge and persistence. At 0.5, both paired F2 intervals include zero. The evidence does not establish superiority at this cutoff. The forest remains a supplementary comparison.

[Development card](../models/lice_development.json) and [refit](../models/lice_development.joblib) use run `327996c205c24eaf9b47069c2bf4c656`. The saved model accepts the original nine columns and derives its selected inputs internally.

# Serving layer design

## Questions and design

One row of `serving_farm_week` represents one cohort farm in one due ISO reporting week. Its primary key is (locality_no, iso_year, iso_week). The grid starts in ISO year 2022. Each source Monday is a calendar key, independent of the Turkish scheduler clock. We use the existing UTC runner clock and Tuesday reporting deadline for the last due week. A snapshot on Monday or Tuesday still excludes the preceding week. This UTC deadline convention may differ from Norwegian midnight close to the boundary.

| Question and reader | Clean-core query | Serving query | Frequency and denominator |
|---|---|---|---|
| Q1. How often did a farm reach either fixed lice threshold in each year? Analyst reviewing the cohort. | Group the valid rows of [observations](../sql/queries/m4_cagatay_observations.sql) by locality and ISO year and divide the number reaching the threshold by the number of reports. | [Farm-year shares](../sql/queries/m6_thresholds.sql) | Each report refresh. All primary-valid lice observations, including measured zeros. |
| Q2. How many cohort farms had usable lice measurements each week? Monitoring analyst. | Count those same observations by source ISO week against the 40-farm reporting calendar. | [Weekly coverage](../sql/queries/m6_weekly_coverage.sql) | Each weekly review. Expected farms include missing reports. |
| Q3. Within the same farms, how does threshold frequency differ between warm and cold weeks? EDA analyst. | [Paired clean reports](../sql/queries/m4_egemen_pairs.sql), with qualified farm-years from Q1. The [acceptance script](../notebooks/check_m6_handoff.py) implements all three core reductions. | [Matched comparison](../sql/queries/m6_warm_cold.sql) | Each analytical refresh. Use complete ISO years with 75% primary-valid annual coverage and six paired weeks in each regime. Average differences across years within farm, then equally across farms. |

The regression queries use ISO years 2022 through 2025. Each build includes only weeks due after the Tuesday deadline on the UTC rule clock. Primary lice flags are `ok`, `unusual_high` and `unusual_low`. The strict sensitivity check keeps only `ok`.

| Question | Filter and measure | Clock and calendar | Coverage | History |
|---|---|---|---|---|
| Q1 | Primary lice reports at or above 0.2 and 0.5 lice/fish | Group due weeks by ISO year, with fixed thresholds throughout | All valid reports, NULL share for zero reports | Latest archived revision per farm-week, grouped by stable farm ID |
| Q2 | Count primary lice reports and expected rows separately | Group due ISO weeks by their Monday date | Keep all 40 farms each week, including missing reports | Fixed cohort IDs, independent of registry name changes |
| Q3 | Primary lice at or above 0.2. Temperature accepts the same flags plus `suspect_stuck` and `suspect_spike` | Pair by farm and ISO week in completed years. Cold [4,8) and warm [12,16) in degrees Celsius | At least 75% valid lice weeks and six usable pairs per regime per farm-year | Match the same farm ID across regimes and years, without historical geographic grouping |

```mermaid
flowchart LR
    G["40 farms × due ISO weeks"] --> S["serving_farm_week<br/>PK: locality_no, iso_year, iso_week"]
    L["Clean lice observations"] -->|left join| S
    T["Clean temperature and reporting status"] -->|left join| S
    S --> Q["Q1 threshold shares · Q2 coverage · Q3 warm/cold"]
```

### Table or view

We use a physical TABLE so the pipeline builds the weekly grid once and validates the exact rows shared by all three queries. A VIEW would repeat the joins and coverage calculation at query time.

| Measure | Aggregation across farm-weeks |
|---|---|
| Valid-report and threshold-hit indicators | Additive. Sum hits and eligible reports separately. |
| Threshold share or weekly report mean | Non-additive. Recompute from the sums and counts at the requested grain. |
| Valid weeks in a farm-year | Repeated annual count. Read once per farm-year before combining years. |

The materialized grid centralizes flags, expected weeks and coverage before validation. A missing source-status row has NULL status; an explicit nonreport has 0. A missing measure has NULL value. Validity indicators and threshold hits contribute 0 or 1; sum them across disjoint farm-weeks. The primary lice filter accepts ok and unusual high/low, the strict filter only ok. Temperature also accepts suspect stuck/spike in the primary comparison. Warm means 12 ≤ T < 16 °C and cold means 4 ≤ T < 8 °C. The two lice thresholds (≥0.2 and ≥0.5 lice/fish) are analytical. Farm-specific legal spring windows require verified regional attribution.

Weekly averages and resulting rates are non-additive. For an equally weighted average of usable weekly reports sum the valid values and divide by the sum of their validity indicators. Fish-level weights are unavailable. Annual valid-week counts repeat across weeks and can be read once per farm-year (MAX); adding them across weekly rows overcounts. Year eligibility and completion are grouping attributes. Identifiers, week numbers, dates and retrieval timestamps are labels. Annual eligibility is retrospective and could leak future information in forecasting. Retrieval time identifies the archived revision, not when the farm first published a measurement. Missing calendar weeks remain present, allowing a later training step to distinguish the previous calendar week from the previous observation.

A single wide table supports all three questions through grouping. Separate date and locality dimensions would add joins without providing another required grouping attribute. Historical regional questions or a second fact table sharing the calendar would justify revisiting a star. Build and insert run in a single transaction after cleaning.

## Attribute history

| Core attribute | History decision | Evidence or reason |
|---|---|---|
| Farm name | Type 1 | No cohort farm changed name in the archived observations. |
| Municipality code | Type 1 | No change observed for a cohort farm. Historical geography would require dated assignments. |
| Municipality name | Type 1 | No change observed. The three questions use the farm identifier. |
| Registry version | Type 1 | All 40 farms changed version. This field identifies a registry release. |

The stable source locality number identifies a farm. The serving table carries no mutable farm description. In the core, farm name, municipality code and municipality name use the latest registry observation (Type 1). None of these three attributes changed for a cohort identifier in the available snapshots. Registry version also uses Type 1 as retrieval metadata; a release-number update alone gives no evidence of relocation. If a future move, merger or ID reuse breaks comparability, investigate the source and record the identity break before publishing historical geographic comparisons. A change seen between snapshots can only be dated to that observation interval without a source effective date.

The [registry query](../notebooks/m6_registry_history.py) counts distinct observed values per farm and attribute. Across 25 archived registry responses from 10 October through 11 December 2026, all 40 cohort IDs appeared. Changed farms: name 0, municipality code 0, municipality name 0, registry version 40. The archive is observational and cannot exclude changes between downloads.

## Core-to-serving acceptance

The [read-only comparison](../notebooks/check_m6_handoff.py) checks Q1 per farm-year, Q2 per calendar week and Q3 with independent core aggregation. For 2022–2025, both the frozen M4 submission database and the 11 December offline rebuild gave 120/6004 primary and 44/5881 strict reports at ≥0.5. The coverage subset has 3306 reports, 71 farm-years and 37 farms. At ≥0.2 the matched warm-minus-cold contrast is +20.86554 percentage points across 31 farms and 53 farm-years. These historical results are regression targets on the M4 data version. Current revisions are compared against their own clean core.


## Physical design

The 11 December offline rebuild used the available raw archive and a fixed rule clock of 11:38:39 UTC. The clock selects due weeks. Archived revisions may have arrived later. The operating log supplies scheduled load counts through that clock. The largest raw and clean tables tie at 10,440 weekly temperature statuses. Their source key count was flat over the observed interval because annual source responses already include placeholders. At this measured net rate there is no finite 100x date. New years or a larger cohort would change that projection.

The serving calendar grows by 40 rows per newly due week at constant cohort size. Growing from 10,280 to 1,028,000 rows would take another 25,443 weeks (about 488 years) at that rate. Cohort expansion is a more plausible route to that scale. The benchmark below simulates 4,000 farms over the same dates.

SQLite keeps the 4,874,240-byte snapshot portable and fits the single scheduled writer. The covering index saved about 1.3 ms per Q2 query but added 233,472 bytes to the compact database and about 12 ms to the measured build. Weekly use gives little benefit from maintaining it. At 100x, Q2 took about 313 ms without the index. Concurrent writers or sustained dashboard demand would justify testing a database server against the same workload.

Q1 reads rows in the composite primary-key order, which groups farm-years together. Q2 scans the small table and uses a temporary B-tree to group weeks. Q3 streams farm-year groups using the primary key, then groups the resulting differences by farm. Each timing below is the median of five executions after one warm-up. Plans and timings use the same 2022-2025 parameters for every variant.

The candidate covering week index removes the temporary grouping tree at the cost of extra storage and index construction on every rebuild. The paired measurements below use compacted copies with the same data. At the current weekly analytical frequency, the primary key alone supports all three questions. The 100-fold benchmark expands farm IDs while preserving dates and value distributions. For a frequently refreshed dashboard at that scale we would benchmark the covering index before changing the SQLite storage engine.

Reproduce on the course project layout with a fresh offline build and its matching rule clock. The index experiments build and compact two disposable copies. The original database is opened read-only. The model for growth uses net change in stored keys, not the number of HTTP requests.

```sh
python src/run_pipeline.py --skip-ingest --run-time 2026-12-11T11:38:39Z
python src/measure.py --run-time 2026-12-11T11:38:39Z --scale
```

### Measurement output

```text
25 localities_20261010T170451Z localities_20261211T111810Z
aquaCultureRegistryVersion 40 40
municipality 40 0
municipalityNo 40 0
name 40 0
SQLite 3.50.4 file bytes 4874240
{"lice_weekly": 7181, "lice_weekly_clean": 7181, "locality": 2717, "locality_clean": 2717, "locality_identity_mapping": 0, "locality_name_mapping": 3, "municipality": 371, "municipality_clean": 371, "municipality_name_mapping": 0, "quarantine": 0, "sea_temperature_weekly": 10440, "sea_temperature_weekly_clean": 10440, "serving_farm_week": 10280, "treatment_event": 931, "treatment_event_clean": 931, "treatment_value_mapping": 8, "treatment_weekly": 851, "treatment_weekly_clean": 851}
Fixed cohort: 40 rows/due week, weeks to 100x=25443, years=487.6
Largest: ['sea_temperature_weekly', 'sea_temperature_weekly_clean'] growth: (datetime.date(2026, 11, 23), 10440) to (datetime.date(2026, 12, 11), 10440), net rows/day=0.000, days to 100x=no finite date at this rate
m6_thresholds (1.264, ['SCAN serving_farm_week USING INDEX sqlite_autoindex_serving_farm_week_1'])
m6_weekly_coverage (1.984, ['SCAN serving_farm_week', 'USE TEMP B-TREE FOR GROUP BY'])
m6_warm_cold (1.141, ['CO-ROUTINE farms', 'CO-ROUTINE rates', 'SCAN serving_farm_week USING INDEX sqlite_autoindex_serving_farm_week_1', 'SCAN rates', 'USE TEMP B-TREE FOR GROUP BY', 'SCAN farms'])
M4 comparison (farms, farm-years, difference pp): (31, 53, 20.865540283494227)
At 0.5 (primary n/hits, strict n/hits): (6004, 120, 5881, 44)
Qualified (reports, farm-years, farms): (3306, 71, 37)
Q2 index False build ms 61.52 compact bytes 4706304 query ms and plan (1.917, ['SCAN serving_farm_week', 'USE TEMP B-TREE FOR GROUP BY'])
100x farm-weeks 1028000 Q2 ms and plan (312.759, ['SCAN serving_farm_week', 'USE TEMP B-TREE FOR GROUP BY'])
Q2 index True build ms 73.38 compact bytes 4939776 query ms and plan (0.633, ['SCAN serving_farm_week USING COVERING INDEX by_serving_week'])
```

## Validation

### Repeatability and rollback

On a disposable copy of the packaged database, the [build test](../notebooks/check_m6_build.py) hashed all columns in primary-key order after two builds at the same clock. It then forced the insert to fail after the table was recreated. The digest matched across both builds and after rollback. The test also accepted complete M5 and M6 online runs and the M6 offline run, and rejected each truncated case.

```sh
python notebooks/check_m6_build.py tmp/m6/review1212/rollback.db --run-time 2026-12-11T11:38:39Z
```

```text
PASS identical builds, transactional rollback, complete and incomplete run contracts 274de0b418e115afa7493aeeb6f7be94b1cb18ecc25052982249cf7f51bee861
```

### Coverage and validation

A fresh offline runner completed load, clean, serving build and validation. All five serving STOP checks passed. The coverage WARN counted 89 completed farm-years below the 75% comparison threshold. Of 160 completed farm-years, 71 qualified and 89 fell below the threshold. The WARN repeats while these historical gaps persist. It limits Q3 eligibility only. Q1 retains valid reports and Q2 retains every expected week for auditing. The M4 notebook executed against the rebuilt database with identical before and after hashes for all 18 tables.

The drill script copies the project code and mappings to a temporary directory and runs a separate offline pipeline for each corruption. For the duplicate drill it also removes the primary key only in the temporary schema. Each failed run returned exit code 1 at validation. Some corruptions trigger a second check, as deleting or repeating a real observation can change its annual mean.

| Deliberate error | Validator output from the injected fault | Runner exit |
|---|---|---:|
| Delete one due farm-week | STOP serving_grid missing=1, extra=0, wrong week start=0 | 1 |
| Insert one duplicate farm-week | STOP serving_unique duplicate farm-weeks=1 | 1 |
| Clear one source timestamp | STOP serving_core clean value/status/version mismatches=1 | 1 |
| Flip one threshold contribution | STOP serving_parts contribution or eligibility mismatches=1 | 1 |
| Increase one valid lice observation | STOP serving_means farm-year means disagree=1 | 1 |

The clean comparison checks both feeds and their flags separately, including NULL values. The contribution check verifies both numerator and denominator, temperature regime and annual eligibility. The final numerical check recomputes the mean from the clean observations for each farm-year. The grain is a wide table with a natural composite key. Grid reconciliation checks membership against both the cohort and the due ISO calendar. No versioned dimension is joined.

Reproduce the experiments with `python notebooks/check_m6_drills.py --raw-dir data/raw --run-time 2026-12-11T11:38:39Z`. The recorded drills used the frozen M4 raw archive and its October 10 rule clock. The production runner has no fault-injection switch for this layer.

## Limits

The weekly source cannot establish a fish-weighted mean or a farm-specific legal threshold. Neither source revision timestamps nor annual coverage establish what was known at prediction time. A regional history query would require dated geography, and comparison with unreported farms requires information on stock status. For a future forecast, first reconstruct which revisions were available at each prediction cutoff.

## Operational build evidence

On 11 December the registered Windows task was started on demand at 14:18 local time. Its five logged steps completed with exit code 0 (run `6dfbabc21804436684e3f17b014ac93a`). An offline rebuild from the resulting archive completed under run `231d9fbddd564af8b6f1ca4a090101c1`. The packaged run log records both invocations. The 15:15 and 20:15 daily triggers continue to use the same runner.

The submission manifest separates the data build from the log cutoff. The database and raw archive correspond to the offline build at 11:38:39 UTC on 11 December 2026 (`data_build_run_id`). The log also includes two subsequent scheduled runs at 14:56:21 and 20:55:21 UTC. The last step finished at 21:10:31 UTC (`log_through_utc`). Use the data build clock to reproduce the 10,280 rows.

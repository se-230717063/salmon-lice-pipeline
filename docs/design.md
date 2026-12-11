# Serving layer design

## Questions and design

One row of `serving_farm_week` represents one cohort farm in one due ISO reporting week. Its primary key is (locality_no, iso_year, iso_week). The grid starts in ISO year 2022. Each source Monday is a calendar key, independent of the Turkish scheduler clock. We use the existing UTC runner clock and Tuesday reporting deadline for the last due week. A snapshot on Monday or Tuesday still excludes the preceding week. This UTC deadline convention may differ from Norwegian midnight close to the boundary.

| Question and reader | Clean-core query | Serving query | Frequency and denominator |
|---|---|---|---|
| Q1. How often did a farm reach either fixed lice threshold in each year? Analyst reviewing the cohort. | Group the valid rows of [observations](../sql/queries/m4_cagatay_observations.sql) by locality and ISO year and divide the number reaching the threshold by the number of reports. | [Farm-year shares](../sql/queries/m6_thresholds.sql) | Each report refresh. All primary-valid lice observations, including measured zeros. |
| Q2. How many cohort farms had usable lice measurements each week? Monitoring analyst. | Count those same observations by source ISO week against the 40-farm reporting calendar. | [Weekly coverage](../sql/queries/m6_weekly_coverage.sql) | Each weekly review. Expected farms include missing reports. |
| Q3. Within the same farms, how does threshold frequency differ between warm and cold weeks? EDA analyst. | [Paired clean reports](../sql/queries/m4_egemen_pairs.sql), with qualified farm-years from Q1. The [acceptance script](../notebooks/check_m6_handoff.py) implements all three core reductions. | [Matched comparison](../sql/queries/m6_warm_cold.sql) | Each analytical refresh. Use complete ISO years with 75% primary-valid annual coverage and six paired weeks in each regime. Average differences across years within farm, then equally across farms. |

`cohort × due ISO weeks → left join clean lice and clean temperature on farm/year/week → serving_farm_week → Q1, Q2, Q3`

The materialized grid centralizes flags, expected weeks and coverage before validation. A missing source-status row has NULL status; an explicit nonreport has 0. A missing measure has NULL value. Validity indicators and threshold hits contribute 0 or 1; sum them across disjoint farm-weeks. The primary lice filter accepts ok and unusual high/low, the strict filter only ok. Temperature also accepts suspect stuck/spike in the primary comparison. Warm means 12 ≤ T < 16 °C and cold means 4 ≤ T < 8 °C. The two lice thresholds (≥0.2 and ≥0.5 lice/fish) are analytical. Farm-specific legal spring windows require verified regional attribution.

Weekly averages and resulting rates are non-additive. For an equally weighted average of usable weekly reports sum the valid values and divide by the sum of their validity indicators. Fish-level weights are unavailable. Annual valid-week counts repeat across weeks and can be read once per farm-year (MAX); adding them across weekly rows overcounts. Year eligibility and completion are grouping attributes. Identifiers, week numbers, dates and retrieval timestamps are labels. Annual eligibility is retrospective and could leak future information in forecasting. Retrieval time identifies the archived revision, not when the farm first published a measurement. Missing calendar weeks remain present, allowing a later training step to distinguish the previous calendar week from the previous observation.

A single wide table supports all three questions through grouping. Separate date and locality dimensions would add joins without providing another required grouping attribute. Historical regional questions or a second fact table sharing the calendar would justify revisiting a star. Build and insert run in a single transaction after cleaning.

## Attribute history

The stable source locality number identifies a farm. The serving table carries no mutable farm description. In the core, farm name, municipality code and municipality name use the latest registry observation (Type 1). None of these three attributes changed for a cohort identifier in the available snapshots. Registry version also uses Type 1 as retrieval metadata; a release-number update alone gives no evidence of relocation. If a future move, merger or ID reuse breaks comparability, investigate the source and record the identity break before publishing historical geographic comparisons. A change seen between snapshots can only be dated to that observation interval without a source effective date.

The [registry query](../notebooks/m6_registry_history.py) counts distinct observed values per farm and attribute. Across 24 archived registry responses from 10 October through 11 December 2026, all 40 cohort IDs appeared. Changed farms: name 0, municipality code 0, municipality name 0, registry version 40. The archive is observational and cannot exclude changes between downloads.

## Core-to-serving acceptance

The [read-only comparison](../notebooks/check_m6_handoff.py) checks Q1 per farm-year, Q2 per calendar week and Q3 with independent core aggregation. For 2022–2025, both the frozen M4 submission database and the 11 December offline rebuild gave 120/6004 primary and 44/5881 strict reports at ≥0.5. The coverage subset has 3306 reports, 71 farm-years and 37 farms. At ≥0.2 the matched warm-minus-cold contrast is +20.86554 percentage points across 31 farms and 53 farm-years. These historical results are regression targets on the M4 data version. Current revisions are compared against their own clean core.

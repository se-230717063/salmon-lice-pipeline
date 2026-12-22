# Weekly salmon lice forecasts for Norwegian fish farms

## The question

How accurately can we forecast next week's mean adult female lice count per fish at 40 Norwegian farms? We compare Ridge regression with persistence and a farm-specific historical mean. A supplementary Random Forest Regressor comparison uses development years only. Mean absolute error (MAE) measures typical workload error. Root mean squared error (RMSE) gives greater weight to large misses.

The original proposal considered one- and two-week horizons and treatment history. The implemented forecast covers one target ISO week. It uses lagged lice counts, sea temperature and calendar features. Treatment records support the data model and exploratory work. Neither fitted model uses treatment history. Fixed cutoffs of 0.2 and 0.5 lice per fish describe secondary alerts. A threshold crossing alone cannot establish regulatory noncompliance.

## Data sources

[BarentsWatch Fish Health API and provenance](docs/sources.md) (Data levert av BarentsWatch og Mattilsynet)

## Status

M7 — model trained by the pipeline since 2026-12-20. The [model report](docs/model_report.md) documents the historical Ridge evaluation. The [development comparison](docs/development_analysis.md) covers 2023–2025.

## Installation and reproduction

Use a fresh working directory and Python 3.14, the version used for the archived evaluation. Run the following commands from the repository root in Git Bash on Windows.

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m pip check
```

On Linux or macOS activate the environment with `source .venv/bin/activate`. On Windows PowerShell use `.\.venv\Scripts\Activate.ps1`. The [requirements](requirements.txt) include HTTP and environment configuration, NumPy, pandas, SciPy, scikit-learn, joblib, threadpoolctl, Matplotlib and Jupyter. The pipeline uses Python's SQLite interface.

For offline reproduction, place the supplied frozen `raw_data.zip` in the parent directory of the fresh checkout. The archive contains the `raw/` directory. Extract it into an empty raw data location to avoid mixing retrieval histories. This path requires no API credentials.

```bash
python -m zipfile -e ../raw_data.zip data
python src/run_pipeline.py --skip-ingest
python notebooks/check_m7_model.py
python notebooks/m7_tables.py
```

Both model cards record the ID of their offline build. The verification script checks that ID against the log produced in the same checkout. An operational log from another checkout does not establish the provenance of a frozen build.

For online acquisition, copy `.env.example` to `.env` and set `BW_CLIENT_ID` and `BW_CLIENT_SECRET` locally. Run `python src/run_pipeline.py` in the operational checkout. New snapshots can contain revisions. Online training writes to `output/live_models/` and leaves the archived evaluation files unchanged.

## Repository structure

| Path | Purpose |
| --- | --- |
| `config/cohort.txt` | Fixed cohort of 40 reporting localities |
| `data/mappings/` | Reviewed cleaning decisions |
| `data/raw/`, `data/*.db` | Local snapshots, analysis database and independent run log |
| `sql/` | Core, cleaning, serving and training schemas and analytical queries |
| `src/` | Acquisition, loading, cleaning, serving, validation, training, orchestration and monitoring |
| `notebooks/`, `figures/` | Exploration, verification scripts, report generation and figures |
| `docs/`, `docs/evidence/` | Methods, reports and historical evidence |
| `ops/` | Windows task exports and registration scripts |
| `models/`, `models/original/` | Rebuilt estimators and cards, plus immutable Ridge provenance |

## Milestone evidence

Earlier counts and operating observations refer to the archives and dates recorded at each milestone. The M2 checks run with `python src/checks.py` after loading the supplied raw data.

## Data Model (M2)

### 6.1 Entity-Relationship (ER) Diagram
```mermaid
erDiagram
    MUNICIPALITY ||--o{ LOCALITY : contains
    LOCALITY ||--o{ LICE_WEEKLY : reports
    LOCALITY ||--o{ SEA_TEMPERATURE_WEEKLY : records
    LOCALITY ||--o{ TREATMENT_WEEKLY : applies
    TREATMENT_WEEKLY ||--o{ TREATMENT_EVENT : details

    MUNICIPALITY {
        INTEGER municipality_key PK
        TEXT municipality_no UK
        TEXT name
        TEXT retrieved_at
    }
    LOCALITY {
        INTEGER locality_key PK
        INTEGER locality_no UK
        TEXT name
        INTEGER municipality_key FK
        TEXT registry_version
        TEXT retrieved_at
    }
    LICE_WEEKLY {
        INTEGER locality_key PK, FK
        INTEGER year PK
        INTEGER week PK
        REAL avg_adult_female_lice
        TEXT retrieved_at
    }
    SEA_TEMPERATURE_WEEKLY {
        INTEGER locality_key PK, FK
        INTEGER year PK
        INTEGER week PK
        REAL sea_temperature
        INTEGER has_reported
        TEXT retrieved_at
    }
    TREATMENT_WEEKLY {
        INTEGER locality_key PK, FK
        INTEGER year PK
        INTEGER week PK
        INTEGER mechanical_removal
        INTEGER mechanical_removal_entire_locality
        INTEGER record_version
        TEXT retrieved_at
    }
    TREATMENT_EVENT {
        INTEGER locality_key PK, FK
        INTEGER year PK, FK
        INTEGER week PK, FK
        TEXT category PK
        INTEGER event_seq PK
        INTEGER source_event_id
        TEXT treatment_type
        TEXT substance_name
        TEXT substance_id
        INTEGER number_of_cages
        INTEGER entire_locality
        INTEGER done_before_lice_count
        TEXT lice_report_id
        TEXT details_json
        TEXT retrieved_at
    }
    QUARANTINE {
        INTEGER quarantine_id PK
        TEXT source_kind
        TEXT source_file UK
        TEXT reason UK
        TEXT raw_payload UK
        TEXT retrieved_at
    }
```

### 6.2 The Grain of Every Table
- **`municipality`**: One row means one Norwegian administrative municipality.
- **`locality`**: One row means one fish farm production site registered with Mattilsynet / BarentsWatch.
- **`lice_weekly`**: One row means one locality's reported average adult female lice count for a specific year and calendar week.
- **`sea_temperature_weekly`**: One row means one locality's sea temperature observation status and measurement for a specific year and calendar week.
- **`treatment_weekly`**: One row means one locality's delousing treatment flags and submission version for a specific year and calendar week.
- **`treatment_event`**: One row means one individual treatment intervention within a locality's weekly report, identified by category and item sequence.
- **`quarantine`**: One row means one malformed, unparseable, or orphaned record that could not be loaded into the core relational schema.

### 6.3 Decisions and Findings
- **Re-fetched copies**: M1 was run twice, so all 200 (locality, year) pairs exist as two files per folder with different `retrieved_at` values. The loader keeps the latest retrieval per key; 26,337 duplicate rows were collapsed.
- **Keys**: Verified empirically via `src/explore_raw.py` across 1,204 landed raw files. The natural key `locality_no` is unique across all files with zero naming drift (`src/explore_raw.py`). `municipality_no` was checked separately over every landed `data/raw/localities` file: it identifies one municipality (371 numbers, matching the `municipality` table), but one number, 5054, appears with two spellings that differ only in letter case ("INDRE FOSEN" and "Indre Fosen"). In the time-series files, `(locality_key, year, week)` exhibited zero duplicate weeks per file, confirming it as the natural composite event key. For nested treatment items, medicinal treatments lack an external identifier in the API payload, so items are uniquely identified by composite key `(locality_key, year, week, category, event_seq)`, with the full payload preserved in `details_json`.
- **Missing values**: In `sea_temperature_weekly`, 3,234 records have `hasReported == false` and `seaTemperature == None`. These are loaded as `has_reported = 0` and `sea_temperature = NULL` rather than `0.0`, ensuring temperature aggregations are not corrupted. In `lice_weekly`, the API returns only weeks for which a lice count was reported; a week that is absent means "not reported", and no placeholder rows are created. 0 nulls or non-numeric values were present in the landed data. The loader converts any non-numeric value in a numeric column to NULL and counts it (`values cleaned` in the run summary); the M2 snapshot recorded zero conversions. The most recent weeks are placeholders: the data was retrieved on 2026-10-10 (week 41), the latest lice week in the database is 2026 week 41, and `sea_temperature_weekly` holds `has_reported = 0` rows for all 40 cohort localities in 2026 weeks 42-53 (480 rows), i.e. weeks that had not happened yet.
- **Unknown references**: Any record referencing a `locality_no` absent from `locality` is automatically quarantined into `quarantine` rather than crashing or being silently dropped (0 orphans were found in the cohort).
- **Change over time**: Entity attributes (locality names, registry versions, municipalities) follow a Type 1 policy: the record from the most recent `retrieved_at` timestamp wins (`ON CONFLICT ... DO UPDATE WHERE excluded.retrieved_at > ...`). Newly added entities are highlighted in the loader summary.
- **Known issues**:
  - Outliers in temperature: The raw dataset contains extreme sensor / manual entry artifacts (e.g., 35.0 °C and 197.0 °C). In strict accordance with M2 scope, raw values are loaded as recorded; outlier treatment is deferred to M3 cleaning.
  - Week 53: only 2026 reaches week 53 in the landed data (2022-2025 end at week 52). 2026 has 53 ISO weeks, and its week 53 rows are future placeholders (`has_reported = 0`). Handled by `CHECK (week BETWEEN 1 AND 53)`.
  - Empty categories: `cleanerFishTreatments` contained no items in the M2 snapshot.
  - Municipality spelling: number 5054 appears as "INDRE FOSEN" and "Indre Fosen" within the same retrieval. The Type 1 rule keeps the spelling of the most recently retrieved locality row; on a tie, the first one in `locality_no` order. Not normalised in M2; deferred to M3.
  - Quarantine is append-only: a record quarantined in one run stays there even if a later run loads it successfully. No clean-up in M2.
- **Load safety**: The whole load runs in one transaction (`with con:`), and all validation happens before the first write. `src/checks.py` proves the two behaviours on a temporary copy. Idempotence: load again and compare the row count and a SHA-256 hash of every row of every table before and after. Atomicity: load into an empty database, raise a failure after 1,000 rows, and compare row counts before and after (unchanged). Two kinds of bad input behave differently. A failure while writing rolls back the whole run. A corrupted raw file or record is not fatal: it is written to `quarantine`, counted in the run summary, and the rest loads. We checked this by truncating one raw file in a copy: the summary showed "files skipped (unreadable): 1" and `quarantine` +1, all other tables unchanged.

### 6.4 Analytical Query
**File**: [`sql/queries/lice_by_temperature_band.sql`](sql/queries/lice_by_temperature_band.sql)

```sql
-- Question: How does the proportion of reporting weeks with average adult female lice exceeding a 
--           fixed analytical threshold of 0.2 (not the legal limit, which is 0.5 outside the spring windows)
--           vary across 2 °C sea temperature bands?
-- Result grain: One row per 2 °C sea temperature band.
-- Why aggregation is correct at this grain:
--   Readings from lice_weekly and sea_temperature_weekly are joined 1-to-1 on (locality_key, year, week),
--   so no join fan-out or Cartesian multiplication occurs. Rows are aggregated into discrete 2 °C bands.
--   Unreported weeks (has_reported = 0) and missing values (NULL) are excluded so AVG and SUM reflect true measurements.

SELECT
    CAST(FLOOR(t.sea_temperature / 2.0) * 2 AS INTEGER) || ' to ' ||
    CAST(FLOOR(t.sea_temperature / 2.0) * 2 + 2 AS INTEGER) || ' °C' AS temperature_band,
    COUNT(*) AS total_reporting_weeks,
    SUM(CASE WHEN l.avg_adult_female_lice >= 0.2 THEN 1 ELSE 0 END) AS exceedance_weeks,
    ROUND(100.0 * SUM(CASE WHEN l.avg_adult_female_lice >= 0.2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS exceedance_rate_pct,
    ROUND(AVG(l.avg_adult_female_lice), 3) AS mean_avg_female_lice
FROM lice_weekly l
JOIN sea_temperature_weekly t
    ON l.locality_key = t.locality_key
    AND l.year = t.year
    AND l.week = t.week
WHERE t.has_reported = 1
  AND t.sea_temperature IS NOT NULL
  AND l.avg_adult_female_lice IS NOT NULL
GROUP BY FLOOR(t.sea_temperature / 2.0)
ORDER BY FLOOR(t.sea_temperature / 2.0);
```

#### Query Output
| Temperature Band | Total Weeks | Exceedance Weeks (≥0.2) | Exceedance Rate (%) | Mean Avg Female Lice |
|:---|:---|:---|:---|:---|
| 0 to 2 °C | 1 | 0 | 0.00% | 0.000 |
| 2 to 4 °C | 209 | 54 | 25.84% | 0.125 |
| 4 to 6 °C | 1,201 | 360 | 29.98% | 0.155 |
| 6 to 8 °C | 1,527 | 302 | 19.78% | 0.120 |
| 8 to 10 °C | 1,099 | 233 | 21.20% | 0.116 |
| 10 to 12 °C | 1,027 | 262 | 25.51% | 0.143 |
| 12 to 14 °C | 1,025 | 325 | 31.71% | 0.184 |
| 14 to 16 °C | 653 | 201 | 30.78% | 0.185 |
| 16 to 18 °C | 188 | 47 | 25.00% | 0.163 |
| 18 to 20 °C | 16 | 1 | 6.25% | 0.079 |
| 20 to 22 °C | 2 | 1 | 50.00% | 0.225 |
| 22 to 24 °C | 1 | 0 | 0.00% | 0.160 |
| 34 to 36 °C | 1 | 0 | 0.00% | 0.070 |
| 196 to 198 °C | 1 | 0 | 0.00% | 0.080 |

---

## Data Quality (M3)

The cleaned layer preserves every M2 row, key and raw measurement while flagging data-quality issues.
It distinguishes 2,754 historical temperature non-reports from 480 future placeholders and rejects one
196.18 °C measurement without imputing it. Unusual lice counts, repeated temperatures and spikes are
flagged and retained; CSV-backed mappings standardise three locality names and treatment-type case.
The [cleaning report](docs/cleaning_report.md) documents evidence, rules, five remaining WARNs and limitations.

To reproduce the M3 checks, use the M3 snapshot and its raw archive in a separate checkout.

```bash
python src/load.py
python src/clean.py
python src/validate.py
```

`validate.py` reports PASS/WARN/STOP and exits non-zero on STOP. The M3 snapshot had six PASS,
five WARN and no STOP; WARNs concern coverage, suspicious sequences and incomplete treatment metadata.
Reproduce the profile in [notebooks/m3_profile.ipynb](notebooks/m3_profile.ipynb), committed with outputs;
the code cells use the standard library and run from the repository root or notebooks directory.
An existing Jupyter environment with a Python kernel can open it; Jupyter is not a pipeline dependency.

```bash
python notebooks/check_m3_safety.py
python notebooks/check_m3_validation.py
```

These scripts use disposable databases to prove idempotence, full-layer rollback, unchanged M2 hashes,
and deliberately failing STOP checks. Final run outputs are under [docs/evidence](docs/evidence).
M3 adds `sql/clean_schema.sql`, `src/clean*.py`, `src/validate.py`, reviewed CSVs in `data/mappings/`,
the profile notebook and the cleaning report. Neither the database nor the submission raw ZIP belongs in Git.
`python notebooks/package_m3.py` prepares the ignored local `output/m3_submission/` folder with the
database, raw ZIP, final outputs, repository URL and checksum manifest.

## Team
- Çağatay Oruk (GitHub: se-230717041)
- Mehmet Egemen Karagöz (GitHub: se-230717063)

## Exploration (M4)

![Exploratory warm/cold comparison with farm-cluster intervals](figures/m4_egemen_comparison.png)

In the complete years 2022-2025, 1,540/6,004 reported cohort weeks reach the fixed analytical
0.2 lice/fish threshold; the rate depends on flags and coverage. The prespecified warm/cold
comparison averages +20.87 percentage points across 31 matched farms, with a nominal farm-cluster
95% interval of +12.85 to +28.70. This is exploratory: same-period overlap is sparse and pooled
temperature/lice correlations are weak, so neither causation, legal compliance nor forecasting
ability is established. The [EDA report](docs/eda_report.md) documents all findings and limitations.

To reproduce the original exploration, activate the virtual environment in a separate M4 checkout with the M4 archive.

```bash
python -m pip install -r requirements.txt
python src/load.py
python src/clean.py
python src/validate.py
python notebooks/build_m4.py
jupyter nbconvert --to notebook --execute --inplace notebooks/m4_eda.ipynb
python notebooks/check_m4_reproducibility.py
```

Edit `notebooks/m4_cagatay.py` / `notebooks/m4_egemen.py` source cells, then rebuild the notebook.
The executed notebook uses a read-only connection and hashes all 17 M2/M3 tables. Fresh-build verification
also checks identical results and PNGs. Parameters, flag filters and a cumulative look log are recorded
in its outputs and `docs/evidence/m4_*.json`. Six figures cover shape, coverage, time, relationships
and the clustered comparison. The [look log](docs/evidence/m4_look_log.json) records 121 configuration
looks, not 121 independent tests. Authoritative full outputs are [m4_results.json](docs/evidence/m4_results.json)
and [m4_verification.json](docs/evidence/m4_verification.json); older Cagatay-named paths remain compatible.

`python notebooks/package_m4.py` prepares the ignored local `output/m4_submission/` folder with the
built database, raw ZIP, repository URL and verification manifest.

## Pipeline (M5 through M7)

```bash
python src/run_pipeline.py                # ingest through model training
python src/run_pipeline.py --skip-ingest  # rebuild from landed raw, no network
python src/monitor.py                     # independent PASS/ALARM checks
```

M7 runs seven steps online and six with `--skip-ingest`. Both paths build the serving
and training tables before validation and model fitting. The monitor checks each
run against its own `expected_steps` so earlier M5 and M6 evidence stays valid.

Windows schedules the pipeline at **15:15 and 20:15 Europe/Istanbul**, and the independent
monitor at **15:50 and 20:50**. Actual task exports are in `ops/task_scheduler.xml` and
`ops/monitor_scheduler.xml`. Missed-start recovery and wake timers are enabled; the computer
still needs power and internet. `--run-time` fixes the pipeline's UTC decision clock.

The runner stops on the first nonzero step, records the failure in `data/pipeline_log.db`,
and never runs later steps on a failed predecessor. Timeouts exit 124; overlapping runs exit 75.
The separate monitor detects missed slots and stale data even when the runner did not run.
Source-confirmed nonreports are INFO in validation; the monitor still raises a freshness
ALARM for old measured values. See [pipeline design, operations and evidence](docs/pipeline.md).

**M5 operating evidence through November 29 at 20:50.**
Real scheduled runs since the first one on Nov 23 15:15: 12 (10 complete, 2 failed on genuine network
errors on Nov 26 20:15 and Nov 27 15:15); every date from Nov 23 to Nov 29 has at least one successful
scheduled run. One manual run on Nov 23 is not counted. Full table in [docs/pipeline.md](docs/pipeline.md).

**Controlled missed-run experiment.** The Nov 24 20:15 and Nov 25 15:15 pipeline slots were
deliberately missed with the monitor active. The monitor flagged exactly those two slots, the Nov 25
20:15 recovery run completed (601 requests, four steps exit 0), and 7,126 lice plus 10,440 temperature
raw keys matched the database with 0 mismatches. Evidence: `docs/evidence/m5_missed_run_before.json`
and `m5_missed_run_recovery.json`. The six failure drills are described in the pipeline document.

**Monitor alarms on November 29.** `gaps`: the two deliberate misses. `completeness`: farm 45017
has a W47 temperature report but the source has no W47 lice count. `freshness`: 15 farms have no
measurement newer than 21 days; the cause is source state and was not checked farm by farm.
The Nov 29 20:50 monitor result and remaining limitations are in the pipeline document.
Its one-off task definitions and recovery safeguards are under `ops/`.

```bash
python notebooks/check_m5_runner.py
python notebooks/check_m5_monitor.py
python notebooks/check_m5_drills.py
python notebooks/check_m5_clone.py
python notebooks/package_m5.py --final  # historical M5 checkout and evidence only
```

The M5 report contains the run-log summary and November 29 monitor result. The package includes
the separate run-log DB, built DB, raw ZIP and repository URL. The schedule is configured to continue after submission.

## Serving layer

M6 — serving layer built and validated by the pipeline since 11 December 2026.
One row in `serving_farm_week` represents one cohort farm in one due ISO reporting week.
See the [design, diagram, query plans and validation evidence](docs/design.md).

```sh
python src/run_pipeline.py --skip-ingest --run-time 2026-12-11T11:38:39Z  # at the m6 tag
python src/measure.py --run-time 2026-12-11T11:38:39Z --scale
```

Use the M6 archive and run log in a separate checkout of the M6 tag to reproduce the serving report. The fixed clock gives 10,280 farm-weeks. Running with the current clock adds 40 rows for each additional due week.

## Model

We predict mean adult female lice per fish for each cohort farm in target week T at noon UTC on the preceding Wednesday, using observations through T-2.

Historical Ridge MAE 0.097118 versus persistence 0.085652 lice/fish. Ridge minus persistence 0.011466, paired 95% interval [0.003780, 0.021428]. Persistence has lower error.

The supplementary Random Forest Regressor reduced pooled MAE by 7.87% relative to persistence in 2023–2025 development folds. It has no 2026 test result. At 0.5 lice per fish, the paired F2 intervals include zero.

After [installation and archive extraction](#installation-and-reproduction), run these commands from the repository root. The offline training step regenerates both reports and this section from the same pair of model cards.

```bash
python src/run_pipeline.py --skip-ingest
cat models/lice_forecast.json
cat models/lice_development.json
python notebooks/check_m7_model.py
python notebooks/m7_tables.py
```

[Historical Ridge evaluation](docs/model_report.md) | [Ridge card](models/lice_forecast.json) | [Supplementary forest comparison](docs/development_analysis.md) | [Forest card](models/lice_development.json)

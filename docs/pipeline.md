# Pipeline - Salmon Lice Exceedance Prediction

## 1. The graph

```mermaid
flowchart LR
    API[BarentsWatch: locality, lice, temperature, treatments] --> I[ingest.py]
    I --> RAW[Immutable raw JSON]
    RAW --> L[load.py]
    L --> M2[SQLite source tables]
    M2 --> C[clean.py]
    C --> M3[Clean tables and mappings]
    M3 --> B[build_serving.py]
    B --> S[serving_farm_week]
    S --> T[build_training.py]
    T --> F[training_farm_week]
    F --> V[validate.py]
    V -->|PASS or WARN| P[train_model.py]
    P --> A[Model and JSON card]
    S --> V
    M3 --> V
    M2 --> V
    R[run_pipeline.py] -. processes, clock, lock, timeouts .-> I
    R -. durable step results .-> LOG[pipeline_log.db]
    LOG --> MON[monitor.py: independent Windows task]
    M2 --> MON
    M3 --> MON
```

| Step | Input | Output | Rebuild from |
|---|---|---|---|
| ingest | Registered API client, fixed 40-farm cohort, UTC run clock | Original response bytes; success checkpoint | Source annual endpoints while history remains available |
| load | All landed JSON | Seven M2 STRICT tables | Local raw archive, no network |
| clean | M2 and reviewed mapping CSVs | Six clean tables and four mapping tables | M2 and committed rules/mappings |
| build_serving | Clean tables, cohort and due weeks at the run clock | One serving row per farm and due ISO week | Clean tables and the same rule clock |
| build_training | Serving calendar and report deadline | One label per observed farm-week in the evaluation window | Serving table and the same rule clock |
| validate | Source, clean, serving and training tables, run clock, load metrics | PASS/INFO/WARN/STOP output, exit 1 on STOP | Current database |
| train_model | Validated training table and runner ID | Ridge replay and development comparison, two model and card pairs | Frozen raw archive and recorded protocol |
| runner | Step scripts and configuration | One row per attempted step in a separate STRICT log DB | Operational history cannot be rebuilt from measurement data |
| monitor | Read-only main DB and run log; independent clock | Four PASS/ALARM lines; exit 1 on any alarm | Current DB plus preserved operational log |

The main DB is `data/salmon_lice.db`. The independent `data/pipeline_log.db` must
not be deleted during backfills. Neither DB, credentials nor raw archives are in
Git. Per-step stdout/stderr is kept under `logs/<run_id>/`.

### M7 reproducibility

The Windows task runs at 15:15 and 20:15 Europe/Istanbul. Each successful serving build feeds build_training.py, which atomically replaces the single forecast table. Validation checks the grid, dates and values before train_model.py starts. The runner stops at the first failed step and logs its actual exit code. A partial sequence cannot qualify as a successful run.

Every successful validation triggers fitting because source revisions can affect past reports. The historical Ridge replay retains the original cutoff at ISO 2026 W48. For the separate comparison, a parameterized query stops before ISO 2026 W01. Annual development predictions and the final development refit serve different purposes. Each refit uses the eligible archive available to that invocation. This pipeline reproduces evaluations and does not issue operational alerts.

The runner passes PIPELINE_RUN_ID, PIPELINE_LOG_DB and PIPELINE_MODEL_DIR to both outputs in a single train_model step. Check built_from_run_id against both build_training and train_model in pipeline_run. The original card, estimator and shipment manifest remain under models/original/. Never reuse the old run identifier for another run.

Online outputs go to output/live_models/. A normal offline rebuild writes lice_forecast and lice_development JSON and joblib pairs under models/. Disposable test databases below tmp/ use a separate fixture_models directory. For the offline models directory, the trainer renders both reports and the README Model section from the staged cards before replacing any outputs. It restores prior files on a replacement error. A process crash can still interrupt the sequence of individual replacements. Verify hashes, the shared run ID and the generated text before using a rebuild. Scheduled and fixture runs leave the reports unchanged.

For exact replay install requirements.txt in a fresh Python 3.14 environment. Extract the original raw_data.zip into data/ and run the [README commands](../README.md#model). Use an empty database for the first build. Preserve the live logs separately. Run `python notebooks/check_m7_model.py` and `python notebooks/m7_tables.py` to verify the estimators, log and reports. Changes in a newer archive must not be labeled as historical replication.

The [contract tests](../notebooks/check_m7_runner.py) use private logs. With `--raw-dir` they also run the actual offline steps through validation and inject a model failure to check that a partial run never qualifies. These fixtures supply no delivery evidence.

Token retrieval retries connection errors, timeouts, HTTP 429 and server errors up to five attempts, waiting 5, 10, 20 and 40 seconds or longer for Retry-After within the runner timeout. Credential rejection fails immediately. A delayed task can begin before the network is ready. The observed connection errors alone cannot establish the cause.

## 2. Design decisions

| Decision | Choice | Reason |
|---|---|---|
| Ingestion start/overlap | Every annual slice from 2022 to the run-clock year; record last complete retrieval | Annual endpoints do not provide a verified modification cursor. Full project-history overlap captures missed runs and old revisions without guessing a delay bound |
| Request bounds | One thread, 0.1 s pacing, bounded retries, Retry-After, 721-request ceiling | Provider requests single-thread batch downloads; oversized catch-up fails before partial execution |
| Loading | Replay all raw files with guarded upserts | Small local archive; simpler recovery than a processed-file manifest |
| Versions | Strictly newer `retrieved_at` wins, including treatment parent/list replacement | Re-reading old files cannot undo a newer record |
| Cleaning | Whole-history transactional rebuild | IQR, adjacent weeks and stuck sequences must not depend on batch boundaries |
| Clock | One UTC `--run-time` propagated to every subprocess | Same data/clock yields identical tables; wall time only supplies the default clock and log timestamps |
| Backfill | `run_pipeline.py --skip-ingest` with an explicit clock when reproducing an earlier decision date | Replays landed data and replaces clean rows without network or duplicate keys |
| Lock | Exclusive `os.open(O_CREAT | O_EXCL)`; removed in `finally` | Manual and scheduled invocations cannot overlap |
| Step isolation | `subprocess.run` using `sys.executable`; 30-minute timeout per step | First nonzero code stops subsequent steps; timeout is 124 |

### How late our data arrives

Run `python notebooks/profile_m5_delays.py`; the original baseline is preserved in
`docs/evidence/m5_delay_profile.json`. It compares each source week's Monday to
the raw filename's retrieval time and compares repeated observations of each key.

| Source | Original re-observed keys | Observed revisions | Maximum archive age |
|---|---:|---:|---:|
| Lice | 6,951 | 0 | 1,741 days |
| Temperature | 10,440 | 0 | 1,741 days |
| Treatments | 816 | 0 | 1,741 days |

These October 10 acquisitions cover only a short retrieval window. **Archive age
is not publication delay.** Zero observed revisions does not prove revisions
never occur. We therefore do not claim a safe narrow overlap. See
[the acquisition contract](m5_ingest_design.md) for the query/profile method and
source references. The original archive contains six valid empty annual lice
arrays and 76 empty annual treatment arrays; an individual empty array is not
automatically a broken response. Empty required locality/temperature feeds,
unexpected JSON and a wholly empty lice feed fail ingestion.

### Source memory and scaling

The archive establishes project coverage from 2022, not guaranteed perpetual API
retention. A historical endpoint error fails the run and leaves the checkpoint
unchanged. Full replay cannot restore a revision the provider no longer exposes.
There is no verified numeric retention promise in the consulted documentation.
The request ceiling currently permits 2027 at this cohort size and fails loudly
before an oversized later plan. Missing historical responses must be investigated,
not quietly replaced with a partial recent fetch.

The first complete manual live test took 633 seconds: ingestion 627, load 5,
clean 1. The source network dominates; this is a measurement, not a future runtime
guarantee. Local full reload was about 5 seconds. A linear 100-fold archive growth
could put it near eight minutes; benchmark again well before the 30-minute budget.
Full cleaning may change old statistical flags as history grows. Raw values and
the earlier `m3`/`m4` snapshots remain available for interpretation.

### Validation classifications and the 15 nonreporting farms

Historical missingness, reviewed suspect sequences, ambiguous substance code 0 and
unknown cage counts are INFO because they are documented M3 limitations rather
than new operational incidents. Values and quality flags are preserved.

The refreshed source explicitly says `has_reported=0` for the latest due week for
exactly the 15 farms with old lice/temperature observations. This does **not** prove
inactivity or legal compliance. Validation distinguishes a recently confirmed
nonreport from unexplained missingness: only a matching latest-due-week status
retrieved within 48 hours allows an INFO classification. Missing/old statuses and
unexplained stale values still WARN; either whole measured feed becoming older
than 21 days still WARNs regardless of those statuses. The monitor deliberately
continues to ALARM on old measured values for these farms. Thus INFO is not a claim
that the measurements became fresh. Tests cover a whole-feed stop and stale status.

Volume counts net new M2 keys against typical positive scheduled loads, excluding
the current run and initial bootstrap. Ten times typical WARNs. Zero keys normally
WARNs when the feed is unexpectedly stale; it is deliberately INFO between weekly
releases while the feed remains fresh or the source has explicitly confirmed
nonreporting. Revisions at existing keys are not labelled new rows.

## 3. Operations

From the activated project venv and repository root:

```bash
python src/run_pipeline.py
python src/run_pipeline.py --skip-ingest
python src/monitor.py
```

For a reproducible decision clock, add `--run-time 2026-11-23T12:00:00Z`; monitor
uses `--now` instead. An earlier clock reclassifies future observations in cleaning;
it does not retrieve a historical as-of source snapshot. Use the appropriate saved
raw archive if as-of revisions matter.

| Exit | Meaning |
|---:|---|
| 0 | All attempted pipeline steps succeeded; WARN/INFO can remain |
| Nonzero step code | First failed step's actual code; subsequent steps did not run |
| 1 | Typical validation STOP, monitor ALARM or infrastructure/source failure |
| 75 | Existing lock; no step ran |
| 124 | Timed-out step was terminated and logged |

Every attempted step has `run_id`, `run_time`, `step`, `started_at`, `finished_at`,
`exit_code`, `run_kind`, and JSON `detail`. `manual`, `scheduled` and `rebuild` are
distinct. Only successful scheduled runs count toward scheduled days. The
[contract check](../src/run_contract.py) requires all steps to agree on a supported
`detail.expected_steps` list, each expected step to appear exactly once and all
exit codes to be zero. Older logs without a declaration use the M5 contract.

| Version | Online steps | Offline steps with `--skip-ingest` |
|---|---|---|
| M5 (November evidence) | ingest, load, clean, validate | load, clean, validate |
| M6 | ingest, load, clean, build_serving, validate | load, clean, build_serving, validate |
| M7 | ingest, load, clean, build_serving, build_training, validate, train_model | load, clean, build_serving, build_training, validate, train_model |

An offline rebuild cannot count as a successful scheduled ingestion.

On failure inspect the step output path in `detail`, correct the cause, then rerun.
Load, clean, serving and training builds commit separately. Each table rebuild rolls back its own changes on failure. If the serving insert fails,
SQLite restores the previous serving table. A failed clean does not undo an earlier successfully committed
load. Its own clean writes roll back. Revised treatment source lists remove dependent
derived events within the load transaction so obsolete keys do not violate FKs;
the next clean step rebuilds that derived layer. Never analyse a run whose clean or
validation step failed. After power loss, inspect a leftover lock and PID before
removing the lock; do not delete a possibly active writer's lock blindly.

### Schedule on Cagatay's Windows computer

- Pipeline: **15:15 and 20:15 Europe/Istanbul**, `ops/task_scheduler.xml`.
- Independent monitor: **15:50 and 20:50**, `ops/monitor_scheduler.xml`.
- Full venv Python path and repository working directory are explicit.
- S4U runs without an interactive login. Wake and missed-start recovery are enabled;
  battery restrictions are disabled. Wake depends on the laptop's power support.
- Computer power and internet are necessary; physical attendance is not.
- Pipeline `.env` is resolved from the repository path. It is not committed.

The interval is operational polling of weekly reports, not new hourly measurements.
The [provider](https://developer.barentswatch.no/docs/fishhealth/) encourages
registered batch use with one download thread; no numeric quota was established.
Back off on throttling. Logs record UTC; Windows triggers use local UTC+3. Unequal
5-hour/19-hour planned gaps are accounted for by expected slots, not a 12-hour rule.

To reinstall tasks, run the corresponding `ops/register_*.ps1` with appropriate
Windows administrator permission. Do not re-register or update tasks while a run
is in progress. The exported XML files are actual registered definitions.

## 4. Evidence

### Run log summary - November 23-29 (status after the 20:15 run on November 29)

The query is committed as `sql/queries/m5_run_summary.sql`. Bind `:since` and
`:until` to the desired UTC window and `:local_offset` to `+3 hours`.
Output for 2026-11-23 to 2026-11-29, read after the November 29 20:15 run:

| run_kind | first_run UTC | last_run UTC | runs | local_days | failed_runs |
|---|---|---|---:|---:|---:|
| manual | 2026-11-23T11:47:23Z | 2026-11-23T11:47:23Z | 1 | 1 | 0 |
| scheduled | 2026-11-23T12:15:01Z | 2026-11-29T17:15:02Z | 12 | 7 | 2 |

Every run below is an actual log row; none is backdated or relabelled (local time, UTC+3):

| Date | 15:15 | 20:15 |
|---|---|---|
| Nov 23 | success | success |
| Nov 24 | success | **deliberately missed** (experiment) |
| Nov 25 | **deliberately missed** (experiment) | success (recovery run) |
| Nov 26 | success | **failed**: ingest, connection error after 36 of 40 farms; exit 1 |
| Nov 27 | **failed**: ingest, no API token (connection error); exit 1 | success |
| Nov 28 | success | success |
| Nov 29 | success | success, all four steps finished at 20:26:41 local |

The two failures are genuine network failures, not drills. The runner stopped after
the failed ingest and ran no later step; the monitor ALARMed `last_success` after
each (Nov 26 20:50 and Nov 27 15:50) and returned to PASS after the next
successful run. The unrelated first manual run on Nov 23 (14:47) is not counted as day
evidence. Every date from Nov 23 to Nov 29 has at least one successful scheduled
run. The observation period spans seven calendar dates and less than 168 hours. `docs/evidence/m5_operational_status.json` is
an older export from November 23 and is not the final summary.

### Six drills

| Drill | Completed evidence / current state |
|---|---|
| Wrong API credentials | Real token endpoint rejection with intentionally invalid environment credentials; runner exit 1; only ingest logged |
| Step failure | Load failure and a clean failure after 22,000 writes; exit 1; no later steps; all affected tables unchanged on disposable copies |
| Hang | Disposable load sleeps; short runner timeout produces 124 and a failed log row |
| Concurrent runs | First holds the lock; second exits 75 and adds no step |
| Real missed runs | The monitor detected both missed starts and the Nov 25 20:15 run recovered the gap. See [the recovery evidence](evidence/m5_missed_run_recovery.json). |
| Old file after newer data | Replaying fixed older raw cannot overwrite a newer corrected value |

`notebooks/check_m5_drills.py` writes `docs/evidence/m5_failure_drills.json`.
Hooks are off by default, require explicit `--drill-*`, and refuse production DBs.
`notebooks/check_m5_monitor.py` proves all four monitor checks can ALARM; its data
and scheduled rows are fixtures, explicitly labelled and separate from live logs.

### Controlled missed runs - performed November 24-25, recovery verified

The registered one-off XML definitions are `ops/drill_begin.xml`,
`ops/drill_resume.xml`, and `ops/drill_finish.xml`. Planned schedule (Windows task
history shows all three ran with result 0: begin Nov 24 19:55:00, resume Nov 25 20:08:35
- later than planned but before the 20:15 recovery run - and finish Nov 25 20:50:00):

| Local time | Action |
|---|---|
| Nov 24, 19:55 | Capture before state, turn off missed-start catch-up, disable only the pipeline task |
| Nov 24, 20:15 | First deliberately missed pipeline slot; monitor remains enabled |
| Nov 25, 15:15 | Second deliberately missed slot |
| Nov 25, 19:55 | Re-enable pipeline without an immediate catch-up start |
| Nov 25, 20:15 | Scheduled full-history replay and normal load/clean/validate |
| Nov 25, 20:50 | Capture after state and restore normal missed-start catch-up |

Nov 24's afternoon and Nov 25's evening can still provide each day's evidence.
The laptop must execute the one-off controller tasks; a missed/late begin task
refuses to disable the pipeline outside its safe window. Resume always re-enables
the pipeline. Finish restores normal catch-up even if verification fails. If the
machine misses these controls, inspect results rather than claiming success.

Before/after captures use the **same 2026-W47 target period** and include weekly
status counts, measured lice rows and monitor output. Recovery additionally checks
every latest landed lice/temperature key, raw value and version against M2 and
requires a complete scheduled recovery run plus both actual missing slots in the
monitor's gap result. Zero new rows is reported honestly if the weekly source did
not change during the outage. Raw replay/checkpoint behaviour also has fixture
tests, which are not substituted for this real experiment.

**Actual results** (`docs/evidence/m5_missed_run_before.json` and
`docs/evidence/m5_missed_run_recovery.json`, same 2026-W47 target period):

| Question | Result |
|---|---|
| Two consecutive runs really missed? | Yes. The run log has no row for Nov 24 20:15 (`2026-11-24T17:15Z`) or Nov 25 15:15 (`2026-11-25T12:15Z`); the Nov 24 15:15 run and Nov 25 20:15 run surround them |
| Monitor caught the gaps? | Yes. `gaps` ALARM lists exactly both slots in every monitor run since, and still does within the seven-day lookback |
| Recovery run successful? | Yes. Scheduled run `53a923f6...` at Nov 25 20:15: full annual replay, 601 requests, all four steps exit 0 |
| Before / after completeness | Before (Nov 24 19:55): completeness PASS, W47 had 18 reported temperature rows and 17 lice rows. After (Nov 25 20:50): 22 temperature rows and 21 lice rows (+4 lice) |
| Raw vs database | After recovery, 7,126 latest lice keys and 10,440 latest temperature keys from raw were compared with the DB: 0 mismatches |

The after-state completeness ALARM for farm 45017 is a source gap, discussed under
the monitor section below. The before file was written to ignored
`output/m5_experiment/` and is copied unchanged to `docs/evidence/`.

Results go to ignored `output/m5_experiment/`; only a verified actual recovery
creates `docs/evidence/m5_missed_run_recovery.json`. After a failed capture rerun:

```bash
python notebooks/m5_missed_run_capture.py after
```

### Independent monitor results and remaining risk

The real monitor is scheduled at 15:50 and 20:50 (`logs/monitor.jsonl`, ignored by Git).
Final submission-day result (Nov 29 20:50 local):
`last_success` PASS; `gaps`, `completeness` and `freshness` ALARM. The gap alarm
reflects the experiment. All three remain visible:

| Alarm | Cause | Classification |
|---|---|---|
| gaps | Nov 24 20:15 and Nov 25 15:15 were deliberately missed | Genuine and intended; ages out of the seven-day lookback on its own, never erased |
| completeness | Farm 45017 reported sea temperature for 2026-W47 (7.2) but the source has no W47 lice count; raw lice for 45017 ends at W46 in the Nov 28 15:15 snapshot (checked directly). The loaded DB matches raw | Source data gap. Check rule is correct (a reported week needs both measurements); no code fault found. Later publication was unknown at the time of the M5 review |
| freshness | 15 cohort farms have no measurement newer than 21 days (latest values range from Aug 2025 to Oct 2026) | Source state, not verified farm by farm: the weekly feed has no newer measurements for them, and the project data holds explicit nonreports. We cannot tell a fallow farm from a silent sensor, because the cohort lacks stock status. Individual farms were not investigated one by one |

The four-week calendar has all 160 expected source-status cells, including
explicit nonreports, rather than treating absent measurements as zeros. Source status
completeness does not prove that every farm supplied all legally required measurements.

The Nov 29 20:50 scheduled monitor recorded last_success PASS for the 20:15 run,
gaps ALARM for the two experiment slots, completeness ALARM for one missing
measurement at farm 45017 in 2026-W47, and freshness ALARM for 15 farms. The
four-week check covers 160 farm-week statuses, including 61 explicit nonreports.
The complete monitor details are included in the submission package.

### M5 archive and fresh-clone verification

```bash
python notebooks/check_m5_clone.py
python src/monitor.py
python notebooks/package_m5.py --final
```

The clone check uses committed code, a frozen copy of landed raw and the installed
project Python environment. It runs `--skip-ingest`, rebuilds and executes M4,
and proves all 17 DB tables unchanged by that notebook. It does not claim a second
machine or independent dependency installation. Source fingerprints normalize Git
line endings; raw byte fingerprints do not. See `docs/evidence/m5_fresh_clone.json`.

`package_m5.py --final` refuses fewer than seven actual
consecutive local scheduled dates, absent verified real recovery, or stale clone
proof for the current source/raw. Without this flag the script omits the release checks. Both SQLite files are backed up while the runner lock excludes
writers. The archive records ZIP CRCs and checksums.

The M5 submission contains the repository URL, `pipeline_log.db`, `salmon_lice.db` and
`raw_data.zip`. Monitor, validation and proof files accompany the local ZIP. The
notebook, report and code are maintained in Git. The pipeline also runs after the M5 observation period.

## 5. What can still go wrong

Power-off cannot be fixed by a wake timer. No local monitor can run while the whole
computer is off; it detects the historical gap when the machine returns. S4U,
network changes, revoked API clients, disk exhaustion and stale locks need operator
attention. Source snapshots may omit deleted keys without tombstones; loading keeps
previous observations and cannot infer deletion. Full replay cannot recover data
the API permanently removed. Successful HTTP responses cannot guarantee scientific
correctness or reporting compliance.

The fixed cohort is not representative of Norway and lacks current production/
stock status. Explicit nonreporting and a silent farm sensor cannot always be
distinguished. The stricter freshness ALARM keeps this uncertainty visible. The
21-day threshold may detect a whole stopped weekly feed only after that tolerance.
Latest retrieved revisions are not a true historical as-of record. Full-history
cleaning flags can change and must not leak future information into later models.

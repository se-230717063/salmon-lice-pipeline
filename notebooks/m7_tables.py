"""Render and check the two separate comparisons from their logged cards."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT/'docs'


def fmt(x):
    return 'undefined' if x is None else f'{x:.6f}' if isinstance(x,float) else str(x)


def table(header,rows):
    def line(row):
        return '| ' + ' | '.join(map(fmt,row)) + ' |'
    return '\n'.join([line(header.split('|')),line(['---']*(header.count('|')+1)),
                      *(line(r) for r in rows)])


def alert_table(metrics):
    keys='precision recall f1 f2 tp fp tn fn fpr alert_rate ap'.split()
    return table('Cutoff|Method|Precision|Recall|F1|F2|TP|FP|TN|FN|FPR|Alert fraction|AP',
                 ([l,k,*[m['alarms'][l][x] for x in keys]] for l in ('0.2','0.5') for k,m in metrics.items()))


def error_table(pairs):
    return table('Period|Method|Fit MAE|Evaluation MAE|Fit RMSE|Evaluation RMSE|Relative MAE gain over persistence',
        ([year,k,train[k]['mae'],v['mae'],train[k]['rmse'],v['rmse'],v['relative_gain']]
         for year,train,test in pairs for k,v in test.items()))


def audit(c):
    rows=[]
    for name in c['features']:
        if 'lag_' in name:
            var,lag=name.split('_lag_')
            use='Recent level and change' if var=='lice' else 'Recent thermal conditions'
            rows.append([name,'serving_farm_week.'+var,'T-'+lag+' after reporting','Almost','Unfitted','Delayed or revised',use+'. Exact valid Monday only'])
        elif 'mean' in name:
            rows.append([name,'serving_farm_week.lice','Latest report through T-2','Almost','Unfitted','Gaps','Smooth valid T-5 through T-2 slots. Empty windows remain null'])
        else:
            rows.append([name,'serving_farm_week.iso_week','Calendar','Yes','Fixed','Season wrap','Phase from ISO week minus one over '+str(c['calendar']['season_period'])+' weeks'])
    for key,source,fit,risk,action in [
        ('Local offset and pooled fallback','training_farm_week.locality_no and target_lice','Each fit','Future farm outcomes','Subtract fitted farm mean. Use global mean for unseen farms'),
        ('Persistence','lice_lag_2 and local level','Each fit','Missing current record','Use local level on missing'),
        ('Missing indicators','All nine input columns','Fixed Ridge flags','Reporting bias','One flag per input, no future filling'),
        ('Median and standardization','Lag, mean and seasonal columns','Each fit','Distribution leakage','Pipeline imputer, flags and scaler'),
        ('Slope and intercept','Residual target and standardized inputs','Each fit','Target leakage','Refit after each embargo'),
        ('Range guard','Observed training minima and maxima','Each fit','Extreme values','Return farm level outside training range'),
        ('Ridge alpha','Earlier validation MAE','Inner windows','Optimism','Select inside each origin'),
        ('Alarm definitions','Existing M6 cutoffs','Fixed','Outcome-driven tuning','No cut optimization'),
        ('Forest inputs and settings','Same archived rows, development only','Inner windows','Search bias','See supplementary audit. No historical forest score')]:
        rows.append([key,source,'Before issue','Almost' if key=='Persistence' else 'Yes',fit,risk,action])
    return table('Feature|Comes from|Becomes known at|Known by prediction time?|Fitted on|Leakage risk|Mitigation',rows)


def headline(c):
    u=c['uncertainty']
    return (f"Historical Ridge MAE {fmt(c['metrics']['ridge'])} versus persistence {fmt(c['metrics']['persistence'])} lice/fish. "
            f"Ridge minus persistence {fmt(u['value'])}, paired 95% interval [{fmt(u['ci95'][0])}, {fmt(u['ci95'][1])}]. "
            "Persistence has lower error.")


def report(c):
    u,t,f,a=c['uncertainty'],c['table'],c['final'],c['calendar']
    ceiling=c['ceiling']
    drill=(DOC/'evidence/m7_training.txt').read_text().splitlines()
    return '\n\n'.join([
        '# Model report | Weekly salmon lice intensity',
        '## 1. The Problem Card',
        table('Row|Answer',[
            ['Unit',f"One farm and target ISO Monday in the original {c['cohort_size']}-farm cohort."],
            ['Target',c['target']+'. Restrict scoring to observed valid targets.'],
            ['Prediction time and horizon',c['prediction_time']],
            ['Known at that time','Calendar and eligible lagged reports under the reporting assumption below.'],
            ['Decision','Plan next-week inspection workload. Flag projected exceedances for review.'],
            ['Cost of errors','Staffing error grows with absolute intensity error. A missed high week can delay review, while a false alarm consumes inspection time.'],
            ['Baselines to beat','Local historical mean and persistence. The stronger control is selected by pooled development MAE.']]),
        'The fixed M6 review cutoffs are not legal determinations. The regression question determines model choice. Alarm metrics describe the same continuous forecasts.',
        table('Period|Limit|Rows|Positive weeks|Confirmed starts|Starts after gap or boundary',
              ([e[k] for k in ['period','threshold','rows','positives','starts','uncertain_starts']] for e in t['events'])),
        'Adjacent positive weeks at the same farm can describe one continuing event. A missing predecessor leaves the start uncertain. These counts approximate separate occasions and cannot establish independence.',
        '## 2. The Training Table',
        f"After the serving step and before validation, [build_training.py](../src/build_training.py) drops, creates and populates training_farm_week in one transaction. The [schema](../sql/training_schema.sql) keys locality and target Monday. Exact dated joins retain missing weeks across ISO years. {t['rows']} rows span {t['first']} through {t['last']}. {t['missing_lag_2']} lack the nearest observation and {t['empty_window']} have no valid lice in the rolling window.",
        'The validator reconstructs each feature and source Monday, target, issue time and unique grain independently. The disposable [failure drill](../notebooks/check_m7_training.py) moved the latest source to T-1. An injected insert failure also preserved the prior table. [Full evidence](evidence/m7_training.txt).',
        '```text\n'+'\n'.join(x for x in drill if 'training_clock' in x or 'restored' in x)+'\n```',
        '## 3. Leakage Audit',
        audit(c),
        'The availability label "Almost" assumes that a report for T-2 is available after the following Tuesday deadline. Retrieval times cannot prove first availability or exclude later revisions. The selected cohort also reflects historical reporting activity. Results condition on observed target reports. Full-history cleaning flags can change across snapshots. Both ordinary and valid unusual readings contribute identically. Neither flag identity nor annual coverage enters the fitted inputs.',
        '**Removed features and reasons.** We excluded T-1 and target measurements, target-week treatment, annual aggregates, revision times and geographical proxies. They are late, potentially retrospective or outside the feature contract. Only the calendar uses target-week information.',
        '## 4. Baselines and Evaluation Design',
        f"We fitted Ridge on eligible labels from {c['training_window'][0]} to {c['training_window'][1]}. Each annual development origin excludes the Monday immediately before it. Each forecast uses only lags eligible at issue time. The historical evaluation covers {c['test_window'][0]} through {c['test_window'][1]} ({f['n_eval']} reports). MAE is primary because a single extreme should not dominate staffing costs. RMSE highlights large deviations.",
        'The original project recorded aggregate event counts before fitting. The frozen Ridge comparison is historical. This rebuild replays an already reviewed test and provides no fresh independent evaluation. The [forest comparison](development_analysis.md) is confined to earlier development years.',
        '## 5. Models and Tuning',
        f"We fitted farm offsets and a shared Ridge correction using fold medians, missing flags and standardized features. We truncated negative predictions at zero. The range guard fell back on {c['guard']['count']} test rows. {c['settings_chosen_by']} Final alpha {f['alpha']}.",
        table('Alpha|Mean inner MAE',f['grid_mae'].items()),
        '## 6. Diagnosis',
        error_table([('Historical',c['training_statistics'],c['test_statistics'])]),
        table('Origin|Fit rows|Evaluation rows|Alpha|Guard falls|Fit Ridge MAE|Outer Ridge MAE',
            ([y,z['n_fit'],z['n_eval'],z['alpha'],z['guard_count'],z['train']['ridge'],z['scores']['ridge']] for y,z in c['development'].items())),
        'The historical Ridge test error is below its fit error. A simple fit gap does not explain why persistence wins. Later development folds show larger generalization gaps. Coefficient and upper-tail sensitivity are reported in the supplement. Missing recent measurements and unpredictable jumps limit information.',
        '## 7. The Ceiling',
        f"We subtracted training farm means from the target and eligible T-2 reading on {ceiling['pairs']} paired training rows. Correlation phi is {ceiling['phi']}. For a stable single linear signal, sqrt(1 - phi squared) gives {ceiling['relative_rmse']} relative residual RMSE versus the farm level. This leaves little room for that signal alone. It cannot bound MAE or nonlinear forecasts. Persistence can still win under absolute loss.",
        '## 8. Results',
        table('Method|Pooled development MAE|Historical test MAE|Historical test RMSE',
              ([k,c['pooled_development_mae'][k],v,c['test_statistics'][k]['rmse']] for k,v in c['metrics'].items())),
        alert_table(c['test_statistics']),
        'Alarm decisions apply the fixed target cutoff to continuous intensity. Average precision (AP) uses the continuous ranking. Undefined precision means no alerts. The guarded Ridge missed every critical positive in this historical comparison. Do not rely on it to trigger critical action.',
        '## 9. Uncertainty',
        headline(c),
        f"We used {u['draws']} paired moving-block draws, seed {u['seed']}, over {u['weeks']} test weeks. Each {u['block_weeks']}-week block includes all farms to retain common shocks and short dependence over the rolling window. Longer dependence and limited nonoverlapping blocks can make intervals unstable. The same guarded forecasts enter the MAE and interval.",
        '## 10. The Model Card',
        f"[Original card](../models/original/lice_forecast.json) and [archived estimator](../models/original/lice_forecast.joblib) correspond to `{c['original_run_id']}` at {c['original_time']}. [Replay card](../models/lice_forecast.json) and [estimator](../models/lice_forecast.joblib) use run `{c['built_from_run_id']}`. The runner passes the actual build ID. The original protocol and nine inputs are unchanged.",
        '## 11. What Would Change the Answer',
        'Collect publication vintages and a larger set of independent onset episodes. Prioritize a prospective comparison before adopting any challenger. Keep persistence for the current planning decision.'
    ])+'\n'


def supplement(d):
    folds=d['annual']
    choices=[(y,o['choice']) for y,o in folds.items()]+[('Refit',d['settings'])]
    coef=[x['coefficients'] for x in folds.values()]
    span=max(max(z)-min(z) for z in zip(*coef))
    names=d['input_columns']+['missing_'+x for x in d['input_columns']]
    out=['# Supplementary development comparison',
        f"The development comparison uses the same forecast clock and {d['farms']} localities. {d['rows']} observed rows in the archive from {d['training_window'][0]} through {d['training_window'][1]} support {d['evaluated']} outer predictions from {d['development_window'][0]} through {d['development_window'][1]}. {d['evaluation_status']}",
        '## Selection and leakage controls',
        'The original Ridge design remains fixed. At each annual origin, all methods used the same eligible rows. We first selected an input group with the reference forest and then varied one capacity setting at a time. Selection minimized mean MAE across three equally weighted four-week validation blocks with a one-week label embargo. The first configuration resolved ties. Outer outcomes played no role in selection.',
        table('Feature|Comes from|Becomes known at|Known by prediction time?|Fitted on|Leakage risk|Mitigation',[
            ['Base inputs','M6 serving via training_farm_week','Through T-2','Almost','Fixed','Revisions','See main audit for each source'],
            ['growth','lice_lag_2 minus lice_lag_3','After T-2 report','Almost','Fixed','Gaps','Missing if either slot absent'],
            ['volatility','Sample SD of available lice T-2 to T-4','After T-2 report','Almost','Fixed','Thin history','Require two observed values'],
            ['thermal','lice_lag_2 times temperature_lag_2','After both reports','Almost','Fixed','Misaligned exposure','Same Monday only'],
            ['Historical mean','training_farm_week.target_lice','Before origin','Yes','Each train fold','Future outcome','All eligible training labels only'],
            ['Mean imputation and missing flags','Selected continuous columns','Before origin','Yes','Each train fold','Future distribution','Pipeline mean and training-missing indicators'],
            ['Group and tree choices','Earlier fold errors','Before origin','Yes','Inner validation','Multiple comparisons','Finite design, no test access'],
            ['Leaf values','Training features and labels','Before origin','Yes','Each train fold','Overfit','Depth and leaf constraints']]),
        'All candidates use the same M6 validity rules. The original forecast audit covers offsets, scaling, Ridge penalty and fixed cutoffs. Growth captures momentum, variation describes instability and the product allows temperature-dependent history. No claim of causation follows.',
        table('Group|Inputs',([k,', '.join(v)] for k,v in d['candidate_groups'].items())),
        table('Configuration|Trees|Depth|Minimum leaf|Feature fraction',
              ([k,v['n_estimators'],v['max_depth'],v['min_samples_leaf'],v['max_features']] for k,v in d['candidates'].items())),
        table('Origin|Last training label|Selected inputs|Selected configuration',
              ([y,folds[y]['fit_end'] if y in folds else d['training_window'][1],v['group'],v['key']] for y,v in choices)),
        'Mean inner MAE by group and then by configuration. Outer results come from the annual choices. The final saved refit uses all eligible development labels and is not scored as a test.',
        *[table('Origin|'+'|'.join(d['settings'][key]),([y,*v[key].values()] for y,v in choices)) for key in ('ablation','grid')],
        '## Regression',
        error_table([(y,o['training'],o['evaluation']) for y,o in folds.items()]),
        table('Method|Pooled MAE|Pooled RMSE|Fractional MAE gain over persistence',
              ([k,v['mae'],v['rmse'],v['relative_gain']] for k,v in d['metrics'].items())),
        f"The Random Forest Regressor reduced pooled development MAE by {d['metrics']['forest']['relative_gain']:.2%} relative to persistence. This estimate covers 2023–2025 only. Later outer errors exceed apparent training errors, consistent with variance or temporal drift. Removing temperature in later folds is a local selection result. It cannot establish that temperature has no predictive value.",
        '## Diagnosis',
        table('Origin|Alpha|Guard rows|Upper percentile removal coefficient movement|Training phi|Relative RMSE',
             ([y,z['alpha'],z['guard'],z['trimmed_change'],z['ceiling']['phi'],z['ceiling']['relative_rmse']] for y,z in folds.items())),
        f"Maximum standardized coefficient span {fmt(span)}. The Euclidean movement after a training-only refit without the upper percentile includes changes in scaling and offsets. Sensitivity is largest in the last fold. Scoring retained extreme observations. The limited T-2 signal and abrupt jumps constrain critical warnings even when average error improves.",
        table('Coefficient|'+'|'.join(folds),([k,*z] for k,z in zip(names,zip(*coef)))),
        '## Fixed exceedance analysis',
        alert_table(d['metrics']),
        table('Limit|Positive rows|Fraction|Farms|Runs|Multiweek runs|Confirmed starts|Unknown predecessor|Continuations|Jumps',
            ([l,*[v[k] for k in 'positive base_rate farms runs multiweek starts unknown continuing jumps'.split()]] for l,v in d['events'].items())),
        table('Limit|Method|Runs hit|Missed starts|Missed jumps|False alarms missing T-2',
            ([l,k,*v.values()] for l,g in d['events'].items() for k,v in g['details'].items())),
        'Consecutive positive Mondays at a farm form an observed run. Any alert within a run counts as a detection, including late alerts. A gap breaks the run without implying recovery. Starts require a preceding measured value below the limit. T-1 is used only after scoring for this attribution. A jump rises by at least the early cutoff from T-2. Neither repeated weeks nor runs are demonstrably independent. Sparse starts, the observation gap and absolute-loss tuning limit critical sensitivity. AP ranks continuous predictions. Undefined precision means no alerts.',
        '## Paired uncertainty',
        f"We used {d['uncertainty']['draws']} shared moving-block draws with seed {d['random_seed']} and blocks of {d['uncertainty']['block']} complete weeks, preserving within-week common conditions and short farm dependence. We recomputed each paired difference on the sampled rows and excluded draws without events from F2 intervals. Percentiles condition on these fitted predictions and do not include search uncertainty."]
    rows=[]
    for metric,pairs in d['uncertainty']['results'].items():
        def score(k):
            v=d['metrics'][k]
            return v['mae'] if metric=='mae' else v['alarms'][metric]['f2']
        for pair,info in pairs.items():
            a,b=pair.split('-')
            rows.append([metric,pair,score(a)-score(b),*info['ci95'],info['skipped']])
    out.extend([table('MAE or F2 cutoff|Difference|Estimate|Low 95%|High 95%|Skipped',rows),
        'The forest improved development MAE and F2 at 0.2 relative to Ridge and persistence. At 0.5, both paired F2 intervals include zero. The evidence does not establish superiority at this cutoff. The forest remains a supplementary comparison.',
        f"[Development card](../models/lice_development.json) and [refit](../models/lice_development.joblib) use run `{d['built_from_run_id']}`. The saved model accepts the original nine columns and derives its selected inputs internally."])
    return '\n\n'.join(out)+'\n'


def section(c, dev):
    return """## Model

We predict mean adult female lice per fish for each cohort farm in target week T at noon UTC on the preceding Wednesday, using observations through T-2.

"""+headline(c)+"""

"""+f"""The supplementary Random Forest Regressor reduced pooled MAE by {dev['metrics']['forest']['relative_gain']:.2%} relative to persistence in 2023–2025 development folds. It has no 2026 test result. At 0.5 lice per fish, the paired F2 intervals include zero.

After [installation and archive extraction](#installation-and-reproduction), run these commands from the repository root. The offline training step regenerates both reports and this section from the same pair of model cards.

```bash
python src/run_pipeline.py --skip-ingest
cat models/lice_forecast.json
cat models/lice_development.json
python notebooks/check_m7_model.py
python notebooks/m7_tables.py
```

[Historical Ridge evaluation](docs/model_report.md) | [Ridge card](models/lice_forecast.json) | [Supplementary forest comparison](docs/development_analysis.md) | [Forest card](models/lice_development.json)
"""


def load(name):
    return json.loads((ROOT/'models'/name).read_text(encoding='utf8'))


def render(card, dev):
    """Render a consistent set of reports before publishing any files."""
    if not card['built_from_run_id'] or card['built_from_run_id'] != dev['built_from_run_id']:
        raise ValueError('Model cards refer to different pipeline runs')
    readme = ROOT/'README.md'
    prefix, marker, _ = readme.read_text(encoding='utf8').partition('\n## Model\n')
    if not marker:
        raise ValueError('Missing README Model section')
    return {DOC/'model_report.md': report(card),
            DOC/'development_analysis.md': supplement(dev),
            readme: prefix.rstrip()+'\n\n'+section(card, dev)}


def check(card,text):
    dev=load('lice_development.json')
    assert card['built_from_run_id']==dev['built_from_run_id']
    assert report(card)==text
    assert supplement(dev)==(DOC/'development_analysis.md').read_text(encoding='utf8')
    assert (ROOT/'README.md').read_text(encoding='utf8').endswith(section(card, dev))


if __name__=='__main__':
    card=load('lice_forecast.json')
    path=DOC/'model_report.md'
    if '--write' in sys.argv:
        for target, body in render(card,load('lice_development.json')).items():
            target.write_text(body,encoding='utf8')
    check(card,path.read_text(encoding='utf8'))
    print('PASS both reports and README match the cards')

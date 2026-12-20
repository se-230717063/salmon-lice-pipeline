"""Training-only persistence ceiling and week-block uncertainty for locked forecasts."""
from datetime import date

import numpy as np
import pandas as pd

from build_training import TEST_START, LAST
from forecast import FarmMean, inputs, evaluate, split

SEED = 42
DRAWS = 10_000
BLOCK = 4


def development(frame):
    origins = {}
    for year in range(2023, 2026):
        start = pd.Timestamp(date.fromisocalendar(year, 1, 1))
        stop = pd.Timestamp(date.fromisocalendar(year+1, 1, 1))
        fit, check = split(frame, start, stop)
        origins[str(year)] = evaluate(fit, check, start)[2]
    pooled = {name: round(sum(r['scores'][name]*r['n_eval'] for r in origins.values())
                          / sum(r['n_eval'] for r in origins.values()), 8)
              for name in ('farm_mean', 'persistence', 'ridge')}
    return origins, pooled, min(('farm_mean', 'persistence'), key=pooled.get)


def ceiling(fit):
    means = FarmMean().fit(inputs(fit), fit.target_lice).predict(inputs(fit))
    valid = fit.lice_lag_2.notna()
    y = (fit.target_lice - means)[valid]
    x = (fit.lice_lag_2 - means)[valid]
    phi = float(np.corrcoef(x, y)[0, 1])
    return dict(pairs=len(x), phi=round(phi, 8),
                relative_rmse=round(float(np.sqrt(max(0, 1-phi**2))), 8))


def intervals(test, predictions, baseline):
    # All farms in a week share a draw. Blocks may overlap across starting weeks.
    weeks = (LAST-TEST_START).days//7 + 1
    index = ((test.target_week-pd.Timestamp(TEST_START)).dt.days//7).to_numpy()
    rng = np.random.default_rng(SEED)
    starts = rng.integers(0, weeks-BLOCK+1, size=(DRAWS, weeks//BLOCK))
    sampled = (starts[:, :, None]+np.arange(BLOCK)).reshape(DRAWS, weeks)
    weights = np.zeros((DRAWS, weeks), dtype=int)
    np.add.at(weights, (np.arange(DRAWS)[:, None], sampled), 1)
    y = test.target_lice.to_numpy()

    def weekly(values):
        return np.bincount(index, weights=values, minlength=weeks)

    def ratio(num, den):
        n, d = weekly(num), weekly(den)
        draws = weights @ d
        ok = draws > 0
        valid = (weights @ n)[ok] / draws[ok]
        return dict(value=round(float(n.sum()/d.sum()), 8) if d.sum() else None,
                    ci95=np.percentile(valid, [2.5, 97.5]).round(8).tolist() if len(valid) else None,
                    defined_draws=len(valid))

    gain = np.abs(y-predictions['ridge']) - np.abs(y-predictions[baseline])
    comparison = ratio(gain, np.ones(len(y)))
    comparison.update(baseline=baseline, seed=SEED, draws=DRAWS, block_weeks=BLOCK,
                      unit='moving four-week blocks including all farms', weeks=weeks)
    alarms = {}
    for threshold in (0.2, 0.5):
        truth = y >= threshold
        results = {}
        for name, pred in predictions.items():
            flagged = pred >= threshold
            tp = (truth & flagged).astype(int)
            results[name] = dict(tp=int(tp.sum()), fp=int((flagged & ~truth).sum()),
                                 fn=int((truth & ~flagged).sum()),
                                 precision=ratio(tp, flagged), recall=ratio(tp, truth),
                                 f1=ratio(2*tp, truth.astype(int)+flagged))
        alarms[str(threshold)] = dict(base_rate=round(float(truth.mean()), 8), forecasts=results)
    return comparison, alarms

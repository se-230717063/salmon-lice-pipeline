"""Farm-week baselines and chronological validation boundaries."""
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin


def split(frame, start, stop):
    """Exclude the last pre-origin Monday: its report is not due at issue."""
    start = pd.Timestamp(start)
    fit = frame[frame.target_week <= start - pd.Timedelta(weeks=2)]
    check = frame[(frame.target_week >= start) & (frame.target_week < stop)]
    if fit.empty or check.empty:
        raise ValueError('Empty fit or evaluation period')
    return fit, check


def inputs(frame):
    return frame.drop(columns='target_lice')


class FarmMean(RegressorMixin, BaseEstimator):
    def fit(self, X, y):
        self.levels_ = pd.Series(np.asarray(y), index=X.index).groupby(X.locality_no).mean()
        self.global_ = float(np.mean(y))
        return self

    def predict(self, X):
        return X.locality_no.map(self.levels_).fillna(self.global_).to_numpy()


def baselines(level, X):
    mean = level.predict(X)
    return {'farm_mean': mean,
            'persistence': np.where(X.lice_lag_2.isna(), mean, X.lice_lag_2)}


def mae(y, pred):
    return float(np.mean(np.abs(np.asarray(y) - pred)))

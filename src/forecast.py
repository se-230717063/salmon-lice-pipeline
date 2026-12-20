"""Farm-week baselines and chronological validation boundaries."""
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.impute import SimpleImputer, MissingIndicator
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from build_training import FEATURES
from sklearn.base import BaseEstimator, RegressorMixin


def split(frame, start, stop):
    """Exclude the last pre-origin Monday: its report is not due at issue."""
    start = pd.Timestamp(start)
    stop = pd.Timestamp(stop)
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


class FarmRidge(FarmMean):
    """Fit local offsets and a shared residual model on the same fold."""
    def __init__(self, alpha):
        self.alpha = alpha

    def fit(self, X, y):
        super().fit(X, y)
        data = X[list(FEATURES)]
        self.low_, self.high_ = data.min(), data.max()
        self.adjustment_ = Pipeline([
            ('impute', FeatureUnion([
                ('values', SimpleImputer(strategy='median', keep_empty_features=True)),
                ('missing', MissingIndicator(features='all'))
            ])),
            ('scale', StandardScaler()),
            ('ridge', Ridge(alpha=self.alpha, solver='svd'))
        ])
        self.adjustment_.fit(data, np.asarray(y) - super().predict(X))
        return self

    def outside(self, X):
        data = X[list(FEATURES)]
        return ((data < self.low_) | (data > self.high_)).any(axis=1).to_numpy()

    def predict(self, X):
        level = super().predict(X)
        prediction = level + self.adjustment_.predict(X[list(FEATURES)])
        return np.where(self.outside(X), level, np.maximum(0., prediction))


def fit_model(frame, alpha):
    return Pipeline([('forecast', FarmRidge(alpha))]).fit(inputs(frame), frame.target_lice)


GRID = (0.01, 0.1, 1., 10., 100., 1000.)


def tune(frame, origin):
    # Last due Monday is origin - 2 weeks. Three expanding four-week blocks.
    end = pd.Timestamp(origin) - pd.Timedelta(weeks=1)
    scores = {alpha: [] for alpha in GRID}
    for weeks in (12, 8, 4):
        start = end - pd.Timedelta(weeks=weeks)
        fit, check = split(frame, start, start + pd.Timedelta(weeks=4))
        for alpha in GRID:
            pred = fit_model(fit, alpha).predict(inputs(check))
            scores[alpha].append(mae(check.target_lice, pred))
    best = min(GRID, key=lambda a: np.mean(scores[a]))
    return best, {str(k): round(float(np.mean(v)), 8) for k,v in scores.items()}


def evaluate(fit, check, origin):
    alpha, grid = tune(fit, origin)
    model = fit_model(fit, alpha)
    level = FarmMean().fit(inputs(fit), fit.target_lice)

    def forecasts(frame):
        X = inputs(frame)
        return dict(baselines(level, X), ridge=model.predict(X))

    train = forecasts(fit)
    predictions = forecasts(check)
    estimator = model.named_steps['forecast']
    result = dict(alpha=alpha, grid_mae=grid, n_fit=len(fit), n_eval=len(check),
                  fit_end=str(fit.target_week.max().date()),
                  train={k: round(mae(fit.target_lice, v), 8) for k,v in train.items()},
                  scores={k: round(mae(check.target_lice, v), 8) for k,v in predictions.items()},
                  guard_count=int(estimator.outside(inputs(check)).sum()),
                  coefficients=estimator.adjustment_['ridge'].coef_.round(8).tolist())
    return model, predictions, result

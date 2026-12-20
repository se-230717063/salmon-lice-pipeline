-- Grain: one forecast per cohort farm and target ISO week with an observed label.
-- Week keys are Mondays. The Wednesday forecast uses reports due through T-2.
CREATE TABLE training_farm_week (
    locality_no INTEGER NOT NULL,
    target_week TEXT NOT NULL,
    prediction_time TEXT NOT NULL,
    feature_week TEXT NOT NULL,
    lag_3_week TEXT NOT NULL,
    lag_4_week TEXT NOT NULL,
    lag_5_week TEXT NOT NULL,
    lice_lag_2 REAL,
    lice_lag_3 REAL,
    lice_lag_4 REAL,
    temperature_lag_2 REAL,
    temperature_lag_3 REAL,
    temperature_lag_4 REAL,
    lice_mean_4w REAL,
    lice_count_4w INTEGER NOT NULL CHECK (lice_count_4w BETWEEN 0 AND 4),
    week_sin REAL NOT NULL,
    week_cos REAL NOT NULL,
    target_lice REAL NOT NULL CHECK (target_lice >= 0),
    PRIMARY KEY (locality_no, target_week)
) STRICT

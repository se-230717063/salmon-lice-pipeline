-- One row per cohort farm per due ISO reporting week.
CREATE TABLE serving_farm_week (
    locality_no INTEGER NOT NULL,
    iso_year INTEGER NOT NULL,
    iso_week INTEGER NOT NULL,
    week_start TEXT NOT NULL,
    has_reported INTEGER,
    lice REAL,
    temperature REAL,
    lice_flag TEXT,
    temperature_flag TEXT,
    lice_retrieved_at TEXT,
    temperature_retrieved_at TEXT,
    valid_lice INTEGER NOT NULL,
    strict_lice INTEGER NOT NULL,
    valid_temperature INTEGER NOT NULL,
    reaches_02 INTEGER NOT NULL,
    reaches_05 INTEGER NOT NULL,
    temp_regime TEXT,
    valid_weeks_in_year INTEGER NOT NULL,
    year_complete INTEGER NOT NULL,
    qualified_year INTEGER NOT NULL,
    PRIMARY KEY (locality_no, iso_year, iso_week)
) STRICT

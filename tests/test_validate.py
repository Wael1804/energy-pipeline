import pandas as pd
import pandera.errors
import pytest

from energy_pipeline.validate import validate_hourly


def hourly_table(consumption=(3000.0, 3200.0)):
    """A small hourly table that respects HOURLY_SCHEMA."""
    n = len(consumption)
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01", periods=n, freq="1h", tz="UTC"),
            "consumption_mw": list(consumption),
            "solar_mw": [0.0] * n,
            "wind_mw": [15.0] * n,
            "hydro_mw": [-50.0] * n,  # pumping: negative values are allowed
            "thermal_mw": [100.0] * n,
            "temperature_c": [12.5] * n,
            "wind_kmh": [20.0] * n,
            "humidity_pct": [65] * n,  # whole numbers, coerced to float
        }
    )


def test_validate_hourly_accepts_a_correct_table():
    result = validate_hourly(hourly_table())
    assert len(result) == 2
    assert result["humidity_pct"].dtype == float


def test_validate_hourly_rejects_negative_consumption():
    with pytest.raises(pandera.errors.SchemaErrors):
        validate_hourly(hourly_table(consumption=(3000.0, -40.0)))

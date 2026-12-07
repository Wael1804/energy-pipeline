import pandas as pd
import pytest

from energy_pipeline.kpis import daily_summary


def hourly_day(day: str, consumption: list[float], temperature: float = 10.0) -> pd.DataFrame:
    """24 hours of one local (Paris) day, given as 24 consumption values."""
    local = pd.date_range(day, periods=24, freq="1h", tz="Europe/Paris")
    return pd.DataFrame(
        {
            "timestamp": local.tz_convert("UTC"),
            "consumption_mw": consumption,
            "solar_mw": 100.0,
            "wind_mw": 50.0,
            "hydro_mw": 350.0,
            "thermal_mw": 0.0,
            "temperature_c": temperature,
            "wind_kmh": 10.0,
            "humidity_pct": 60.0,
        }
    )


def test_daily_summary_peak_energy_and_share():
    consumption = [2000.0] * 24
    consumption[19] = 4000.0  # peak at 19:00 local time
    daily = daily_summary(hourly_day("2025-01-15", consumption))

    assert len(daily) == 1
    row = daily.iloc[0]
    assert row["peak_mw"] == 4000.0
    assert row["peak_hour"] == 19
    assert row["energy_gwh"] == pytest.approx(50.0)  # 23 * 2000 + 4000 MWh
    assert row["renewable_share"] == pytest.approx(24 * 500 / 50_000)

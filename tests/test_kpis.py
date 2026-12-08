import pandas as pd
import pytest

from energy_pipeline.kpis import daily_summary, thermosensitivity, weekend_ratio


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


# Exercise A.1
def test_daily_summary_summer_day_is_one_local_day():
    daily = daily_summary(hourly_day("2025-07-01", [3000.0] * 24))
    assert len(daily) == 1
    assert str(daily.loc[0, "date"]) == "2025-07-01"


# Exercise A.2
def test_daily_summary_drops_incomplete_day():
    five_hours = hourly_day("2025-01-15", [3000.0] * 24).head(5)
    assert daily_summary(five_hours).empty


# Exercise A.3
def test_thermosensitivity_uses_cold_days_only():
    daily = pd.DataFrame(
        {
            "mean_temperature_c": [0.0, 5.0, 10.0, 25.0],
            "mean_mw": [5000.0, 4500.0, 4000.0, 9999.0],
        }
    )
    # 25 degrees is above the 15-degree threshold: that day is left out of the fit.
    assert thermosensitivity(daily) == pytest.approx(100.0)


# Exercise B
def test_weekend_ratio():
    daily = pd.DataFrame(
        {
            # 6 January 2025 is a Monday: five weekdays, then Saturday and Sunday
            "date": pd.date_range("2025-01-06", periods=7, freq="D").date,
            "mean_mw": [4000.0] * 5 + [3000.0] * 2,
        }
    )
    assert weekend_ratio(daily) == pytest.approx(0.75)

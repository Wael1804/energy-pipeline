from datetime import UTC, datetime

import pandas as pd

from energy_pipeline.monitoring import completeness, failed_checks, freshness


def hourly(start: str, hours: int) -> pd.DataFrame:
    return pd.DataFrame({"timestamp": pd.date_range(start, periods=hours, freq="1h", tz="UTC")})


def test_freshness_ok_when_recent():
    table = hourly("2026-01-01", 24)  # last row: 1 January, 23:00
    result = freshness(table, now=datetime(2026, 1, 2, 11, 0, tzinfo=UTC))
    assert result["age_hours"] == 12.0
    assert result["ok"]


# ---------------------------------------------------------------- Exercise A


def test_freshness_fails_when_nine_days_old():
    table = hourly("2026-01-01", 24)  # last row: 1 January, 23:00
    result = freshness(table, now=datetime(2026, 1, 10, 23, 0, tzinfo=UTC))  # 9 days later
    assert result["age_hours"] == 9 * 24
    assert not result["ok"]


def test_completeness_counts_two_missing_days():
    table = hourly("2026-01-01", 40 * 24)  # 40 full days
    end = table["timestamp"].max()
    # remove two days near the end (but not the last row, which fixes the window)
    gap_start = end - pd.Timedelta(days=5)
    gap_end = gap_start + pd.Timedelta(days=2)
    table = table[(table["timestamp"] < gap_start) | (table["timestamp"] >= gap_end)]

    result = completeness(table)
    assert result["expected_hours"] == 30 * 24
    assert result["missing_hours"] == 48
    assert not result["ok"]


def summary(fresh_ok: bool, complete_ok: bool, drifted: bool) -> dict:
    return {
        "freshness": {"ok": fresh_ok, "age_hours": 100.0},
        "completeness": {"ok": complete_ok, "missing_hours": 0},
        "drift": {"temperature_c": {"score": 0.4, "threshold": 0.1, "drifted": drifted}},
    }


def test_failed_checks_one_message_when_only_freshness_fails():
    problems = failed_checks(summary(fresh_ok=False, complete_ok=True, drifted=False))
    assert len(problems) == 1
    assert problems[0].startswith("data is stale")


def test_failed_checks_ignores_drift():
    assert failed_checks(summary(fresh_ok=True, complete_ok=True, drifted=True)) == []

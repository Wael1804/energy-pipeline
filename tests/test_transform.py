import pandas as pd

from energy_pipeline.transform import clean_consumption


def raw_consumption(rows):
    """rows: list of (date_heure, nature, consommation)."""
    df = pd.DataFrame(rows, columns=["date_heure", "nature", "consommation"])
    for column in ["thermique", "eolien", "solaire", "hydraulique"]:
        df[column] = 10
    return df


def test_clean_consumption_averages_within_the_hour():
    raw = raw_consumption(
        [
            ("2025-01-01T00:00:00+00:00", "Données définitives", 3000),
            ("2025-01-01T00:30:00+00:00", "Données définitives", 4000),
        ]
    )
    assert clean_consumption(raw).loc[0, "consumption_mw"] == 3500.0


def test_clean_consumption_prefers_consolidated():
    raw = raw_consumption(
        [
            ("2025-01-01T00:00:00+00:00", "Données temps réel", 9999),
            ("2025-01-01T00:00:00+00:00", "Données consolidées", 3000),
        ]
    )
    result = clean_consumption(raw)
    assert len(result) == 1
    assert result.loc[0, "consumption_mw"] == 3000.0


def test_clean_consumption_converts_text_numbers():
    raw = raw_consumption([("2025-01-01T00:00:00+00:00", "Données définitives", "3000")])
    value = clean_consumption(raw).loc[0, "consumption_mw"]
    assert value == 3000.0
    assert isinstance(value, float)


def test_clean_consumption_dst_day_has_24_hours():
    # 30 March 2025: the local day in France has 23 hours, the UTC day still has 24.
    timestamps = pd.date_range("2025-03-30T00:00", "2025-03-30T23:30", freq="30min", tz="UTC")
    raw = raw_consumption([(ts.isoformat(), "Données définitives", 3000) for ts in timestamps])
    result = clean_consumption(raw)
    assert result["timestamp"].nunique() == 24

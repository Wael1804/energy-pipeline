"""Turn the daily and hourly tables into inputs for the models of TP4."""

import pandas as pd

from energy_pipeline.kpis import LOCAL_TIMEZONE

CLASSIFIER_FEATURES = [
    "mean_temperature_c",
    "temperature_lag1",
    "mean_mw_lag1",
    "mean_mw_lag7",
    "day_of_week",
    "month",
    "is_weekend",
]


def build_daily_features(daily: pd.DataFrame) -> pd.DataFrame:
    """One row per day with what is known on the morning of that day, plus mean_mw (the outcome).

    Lagged columns use previous days only. The day's own temperature stands for the weather
    forecast that would be available in real use.
    """
    df = daily.sort_values("date").reset_index(drop=True).copy()
    dates = pd.to_datetime(df["date"])
    df["day_of_week"] = dates.dt.dayofweek
    df["month"] = dates.dt.month
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    df["temperature_lag1"] = df["mean_temperature_c"].shift(1)
    df["mean_mw_lag1"] = df["mean_mw"].shift(1)
    df["mean_mw_lag7"] = df["mean_mw"].shift(7)
    df = df.dropna(subset=CLASSIFIER_FEATURES)
    return df[["date", *CLASSIFIER_FEATURES, "mean_mw"]].reset_index(drop=True)


def time_split(features: pd.DataFrame, test_days: int = 365) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train on the past, test on the most recent days. Never shuffle time-ordered data.

    The default test period is a full year, so that it contains every season. A shorter
    period could miss winter entirely and contain no high-demand day at all.
    """
    if not 0 < test_days < len(features):
        raise ValueError(f"test_days must be between 1 and {len(features) - 1}")
    ordered = features.sort_values("date")
    return ordered.iloc[:-test_days], ordered.iloc[-test_days:]


def make_target(
    train: pd.DataFrame, test: pd.DataFrame, quantile: float = 0.85
) -> tuple[pd.Series, pd.Series, float]:
    """Label high-demand days. The threshold comes from the training period only."""
    threshold = float(train["mean_mw"].quantile(quantile))
    if (test["mean_mw"] > threshold).nunique() < 2:
        raise ValueError(
            "The test period contains only one class: no model can be evaluated on it. "
            "Use a longer test period (it must include both high-demand and ordinary days)."
        )
    return (
        (train["mean_mw"] > threshold).astype(int),
        (test["mean_mw"] > threshold).astype(int),
        threshold,
    )


def daily_profiles(hourly: pd.DataFrame) -> pd.DataFrame:
    """One row per local day, 24 columns h00..h23: consumption divided by the day's mean.

    Dividing by the mean keeps the shape of the day and removes its level, so a cold weekday
    and a mild weekday with the same rhythm look alike. Days without exactly 24 local hours
    (clock changes, gaps) are left out.
    """
    df = hourly[["timestamp", "consumption_mw"]].copy()
    local = df["timestamp"].dt.tz_convert(LOCAL_TIMEZONE)
    df["date"] = local.dt.date
    df["hour"] = local.dt.hour
    table = df.pivot_table(index="date", columns="hour", values="consumption_mw", aggfunc="mean")
    counts = df.groupby("date")["hour"].agg(["size", "nunique"])
    complete = counts[(counts["size"] == 24) & (counts["nunique"] == 24)].index
    table = table.loc[table.index.isin(complete)].dropna()
    table = table.div(table.mean(axis=1), axis=0)
    table.columns = [f"h{hour:02d}" for hour in table.columns]
    return table


SEASON_MONTHS = {
    "Winter": (12, 1, 2),
    "Spring": (3, 4, 5),
    "Summer": (6, 7, 8),
    "Autumn": (9, 10, 11),
}
SEASONS = {month: season for season, months in SEASON_MONTHS.items() for month in months}


def peak_moment(hour: int) -> str:
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 17:
        return "midday"
    if 17 <= hour < 23:
        return "evening"
    return "night"


def name_day_types(profiles: pd.DataFrame, labels: pd.Series) -> dict[int, str]:
    """A readable name for each type of day (TP4, Exercise F): its main season and its peak.

    For example "Winter days, evening peak (19:00)". The name is computed from the days of the
    cluster, so it stays right even if k-means numbers the clusters differently after a new run.
    """
    seasons = pd.Series(pd.to_datetime(profiles.index).month, index=profiles.index).map(SEASONS)
    names = {}
    for cluster in sorted(int(label) for label in labels.unique()):
        days = labels.index[labels == cluster]
        season = seasons[days].mode()[0]
        peak_hour = int(profiles.loc[days].mean().to_numpy().argmax())
        names[cluster] = f"{season} days, {peak_moment(peak_hour)} peak ({peak_hour}:00)"
    if len(set(names.values())) < len(names):  # two types with the same description
        names = {cluster: f"{name} [type {cluster}]" for cluster, name in names.items()}
    return names

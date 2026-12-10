"""The application of the project: KPIs, a prediction, the clusters, and the monitoring.

Run locally:   streamlit run app/streamlit_app.py
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import joblib
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
# A copy of the repository may have the packages installed but not this project itself.
# Adding src/ to the search path makes the import below work in both cases.
sys.path.insert(0, str(ROOT / "src"))

from energy_pipeline import features, kpis  # noqa: E402
from energy_pipeline.monitoring import MAX_AGE_HOURS, completeness, freshness  # noqa: E402

TEAL, AMBER = "#0E7C86", "#F2A33A"  # the two colours of the charts
TABLE = ROOT / "data" / "processed" / "energy_hourly.parquet"
MODELS = ROOT / "models"
MONITORING = ROOT / "reports" / "monitoring.json"

st.set_page_config(page_title="Energy in PACA", page_icon=":material/bolt:", layout="wide")


@st.cache_data(ttl=3600)  # read the file again at most once an hour
def load_hourly() -> pd.DataFrame:
    return pd.read_parquet(TABLE)


@st.cache_resource
def load_model(name: str):
    """Return (model, card), or (None, None) when the model has not been exported yet."""
    model_path, card_path = MODELS / f"{name}.joblib", MODELS / f"{name}.json"
    if not model_path.exists():
        return None, None
    return joblib.load(model_path), json.loads(card_path.read_text(encoding="utf-8"))


hourly = load_hourly()
daily = kpis.daily_summary(hourly)

st.title("Electricity in Provence-Alpes-Côte d'Azur")
st.caption("Sources: ODRÉ éCO2mix regional data and Open-Meteo (Marseille). Course project.")

fresh = freshness(hourly, now=datetime.now(UTC))
last_update = fresh["last_timestamp"][:16].replace("T", " ")
message = f"Data up to {last_update} UTC, {fresh['age_hours']:.0f} hours ago."
if fresh["ok"]:
    st.success(message, icon=":material/check_circle:")
else:
    st.error(
        f"{message} Older than {MAX_AGE_HOURS} hours: the daily refresh may be broken.",
        icon=":material/error:",
    )

tab_kpis, tab_predict, tab_clusters, tab_monitoring = st.tabs(
    ["Indicators", "High-demand day", "Types of day", "Monitoring"]
)

# ------------------------------------------------------------------------------ Indicators
with tab_kpis:
    last = daily.iloc[-1]
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric(
        f"Peak on {last['date']}, at {last['peak_hour']}:00",
        f"{last['peak_mw']:,.0f} MW",
        border=True,
    )
    col2.metric("Energy that day", f"{last['energy_gwh']:.0f} GWh", border=True)
    col3.metric("Thermosensitivity", f"{kpis.thermosensitivity(daily):.0f} MW per °C", border=True)
    col4.metric("Regional renewable share", f"{daily['renewable_share'].mean():.0%}", border=True)
    # Exercise A: the KPI defined in TP4
    col5.metric("Weekend ratio", f"{kpis.weekend_ratio(daily):.2f}", border=True)
    st.caption(
        "Thermosensitivity: extra mean consumption for each degree lost below 15 °C. "
        "Renewable share: regional solar, wind and hydro production divided by regional "
        "consumption. It is not the share of renewable electricity consumed, because the "
        "region also imports and exports."
    )
    st.caption(
        "Weekend ratio: mean daily consumption on Saturdays and Sundays divided by the mean "
        "on weekdays. Below 1 means that weekends consume less (offices and industry closed)."
    )

    left, right = st.columns([3, 2])
    with left.container(border=True):
        st.subheader("Daily mean consumption")
        st.line_chart(daily.set_index("date")["mean_mw"], y_label="MW", color=TEAL, height=360)
    with right.container(border=True):
        st.subheader("Consumption against temperature")
        st.scatter_chart(
            daily,
            x="mean_temperature_c",
            y="mean_mw",
            x_label="Mean temperature of the day (°C)",
            y_label="MW",
            color=AMBER,
            height=360,
        )

# ------------------------------------------------------------------------- High-demand day
with tab_predict:
    classifier, card = load_model("high-demand-classifier")
    if classifier is None:
        st.warning(
            "No model yet. Run `python -m energy_pipeline.export_models` and commit models/."
        )
    else:
        threshold = float(card["params"]["threshold_mw"])
        st.write(
            f"A day is **high-demand** when its mean consumption is above **{threshold:.0f} MW**. "
            f"Model: {card['params']['model']}, version {card['version']}, "
            f"F1 on the test year: {card['metrics']['f1']:.2f}."
        )
        table = features.build_daily_features(daily)
        latest = table.iloc[-1]

        st.subheader("One day")
        left, right = st.columns(2)
        day = left.date_input("Day", value=pd.Timestamp(latest["date"]) + pd.Timedelta(days=1))
        temperature = left.number_input("Forecast mean temperature (°C)", value=8.0, step=0.5)
        temperature_lag1 = left.number_input(
            "Mean temperature the day before (°C)", value=float(latest["mean_temperature_c"])
        )
        mean_mw_lag1 = right.number_input(
            "Mean consumption the day before (MW)", value=float(latest["mean_mw"]), step=50.0
        )
        mean_mw_lag7 = right.number_input(
            "Mean consumption 7 days before (MW)", value=float(table.iloc[-7]["mean_mw"]), step=50.0
        )
        day = pd.Timestamp(day)
        row = pd.DataFrame(
            [
                {
                    "mean_temperature_c": temperature,
                    "temperature_lag1": temperature_lag1,
                    "mean_mw_lag1": mean_mw_lag1,
                    "mean_mw_lag7": mean_mw_lag7,
                    "day_of_week": day.dayofweek,
                    "month": day.month,
                    "is_weekend": int(day.dayofweek >= 5),
                }
            ]
        )[features.CLASSIFIER_FEATURES]
        probability = classifier.predict_proba(row)[0, 1]

        # Exercise B: a decision, with a threshold chosen by the user
        decision_threshold = st.slider(
            "Decision threshold: announce a high-demand day from this probability",
            min_value=0.05,
            max_value=0.95,
            value=0.5,
            step=0.05,
        )
        with st.container(border=True):
            st.metric("Probability of a high-demand day", f"{probability:.0%}")
            st.progress(float(probability))
            if probability >= decision_threshold:
                st.error(
                    f"Decision: **{day:%A %d %B %Y} will be a high-demand day** "
                    f"({probability:.0%} ≥ {decision_threshold:.0%}).",
                    icon=":material/warning:",
                )
            else:
                st.success(
                    f"Decision: **{day:%A %d %B %Y} will be an ordinary day** "
                    f"({probability:.0%} < {decision_threshold:.0%}).",
                    icon=":material/check_circle:",
                )
        st.caption(
            "A lower threshold announces more high-demand days: fewer are missed, but there are "
            "more false alarms. A higher threshold gives fewer false alarms, but misses more "
            "real high-demand days."
        )

        st.subheader("Many days at once")
        st.write("Upload a CSV with these columns: " + ", ".join(features.CLASSIFIER_FEATURES))
        uploaded = st.file_uploader("CSV file", type="csv")
        if uploaded is not None:
            batch = pd.read_csv(uploaded)
            missing = [c for c in features.CLASSIFIER_FEATURES if c not in batch.columns]
            if missing:
                st.error(f"Missing columns: {', '.join(missing)}")
            else:
                batch["probability_high_demand"] = classifier.predict_proba(
                    batch[features.CLASSIFIER_FEATURES]
                )[:, 1]
                batch["high_demand"] = batch["probability_high_demand"] >= decision_threshold
                st.dataframe(batch)
                st.download_button(
                    "Download the predictions",
                    batch.to_csv(index=False).encode("utf-8"),
                    file_name="predictions.csv",
                    mime="text/csv",
                )

# ---------------------------------------------------------------------------- Types of day
with tab_clusters:
    clustering, card = load_model("daily-profile-clusters")
    if clustering is None:
        st.warning(
            "No model yet. Run `python -m energy_pipeline.export_models` and commit models/."
        )
    else:
        profiles = features.daily_profiles(hourly)
        labels = pd.Series(clustering.predict(profiles), index=profiles.index, name="cluster")
        # Exercise C: the names of TP4 instead of "Type 0", "Type 1"
        names = features.name_day_types(profiles, labels)
        st.write(
            f"{card['params']['n_clusters']} types of day, found by k-means on the shape of the "
            f"day (each hour divided by the day's mean). Silhouette "
            f"{card['metrics']['silhouette']:.2f}, "
            f"stability {card['metrics']['stability_ari']:.2f}."
        )

        left, right = st.columns(2)
        with left.container(border=True):
            st.subheader("Mean profile of each type")
            mean_profiles = profiles.groupby(labels).mean().T
            mean_profiles.index = range(24)
            mean_profiles.columns = [names[int(c)] for c in mean_profiles.columns]
            st.line_chart(
                mean_profiles, x_label="Hour of the day", y_label="Share of the daily mean"
            )
        with right.container(border=True):
            st.subheader("When each type occurs")
            months = pd.to_datetime(pd.Series(labels.index, index=labels.index)).dt.month
            st.bar_chart(
                pd.crosstab(months, labels).rename(columns=lambda c: names[int(c)]),
                x_label="Month",
                y_label="Number of days",
            )

        st.subheader("Which type was a given day?")
        chosen = st.selectbox("Day", options=list(labels.index)[::-1])
        st.write(f"{chosen} was a day of type **{names[int(labels[chosen])]}**.")

# ------------------------------------------------------------------------------ Monitoring
with tab_monitoring:
    complete = completeness(hourly)
    col1, col2, col3 = st.columns(3)
    col1.metric("Rows in the table", f"{len(hourly):,}", border=True)
    col2.metric("Age of the last row", f"{fresh['age_hours']:.0f} h", border=True)
    col3.metric("Hours missing in the last 30 days", complete["missing_hours"], border=True)

    if not MONITORING.exists():
        st.info("No drift report yet. Run `python -m energy_pipeline.monitoring`.")
    else:
        summary = json.loads(MONITORING.read_text(encoding="utf-8"))
        st.subheader("Drift: last 30 days against the same days one year earlier")
        st.caption(
            f"Computed on {summary['generated_at'][:16].replace('T', ' ')} UTC. "
            "Score: normalised Wasserstein distance between the two periods. "
            "Drift is a signal to investigate, not a failure."
        )
        drift = pd.DataFrame(summary["drift"]).T.rename_axis("column").reset_index()
        st.dataframe(
            drift,
            hide_index=True,
            column_config={
                "score": st.column_config.ProgressColumn(
                    "score", format="%.2f", min_value=0, max_value=1
                ),
                "drifted": st.column_config.CheckboxColumn("drifted"),
            },
        )

# energy-pipeline

![tests](https://github.com/Wael1804/energy-pipeline/actions/workflows/tests.yml/badge.svg)

Joins the electricity consumption and production of Provence-Alpes-Côte d'Azur with the
weather in Marseille into one clean hourly table.

## Data sources

Frozen copies are stored in `data/frozen/` (committed to Git):

| File | Content | Source |
|---|---|---|
| `consumption_paca.csv` | Consumption and production in PACA (MW), every 15 or 30 min, since November 2024. Separator `;` | ODRÉ, éCO2mix regional open data |
| `weather_marseille.csv` | Temperature, wind speed and humidity in Marseille, every hour | Open-Meteo |

## Installation

Requires Python ≥ 3.11 (3.12 recommended).

**With uv**

```bash
git clone <url-of-this-repository>
cd energy-pipeline
uv sync
```

**With conda**

```bash
git clone <url-of-this-repository>
cd energy-pipeline
conda create -n mlops python=3.12 -y
conda activate mlops
pip install -e . --group dev
```

With conda, omit `uv run` from the commands below.

## Settings

Settings live in `config.toml` (data folder, region code, coordinates of Marseille).
To read the data from another folder, set the `DATA_DIR` environment variable.

## Pipeline

```
ingest   ->   validate    ->   transform     ->     validate   ->    save
```

One command builds the whole table and writes it to `data/processed/energy_hourly.parquet`:

```bash
uv run python -m energy_pipeline.pipeline --source frozen           # frozen copy, no network
uv run python -m energy_pipeline.pipeline --source api --days 10    # live ODRÉ + Open-Meteo APIs
```

The pipeline is idempotent: it can be re-run safely any number of times, because rows already
on disk are replaced by the new ones for the same hour instead of being duplicated.
If the data fails validation, the command exits with code 1 and nothing is saved.

## Usage in Python

```python
import pandas as pd
from energy_pipeline.config import load_config
from energy_pipeline.transform import build_hourly_table, clean_consumption, clean_weather

config = load_config()
consumption = clean_consumption(
    pd.read_csv(config.data_dir / "frozen" / "consumption_paca.csv", sep=";")
)
weather = clean_weather(pd.read_csv(config.data_dir / "frozen" / "weather_marseille.csv"))
hourly = build_hourly_table(consumption, weather)  # 18190 rows x 9 columns on the frozen data
```

## Checks



```bash
uv run ruff check   # static analysis
uv run pytest       # tests
```

## Automation

Two GitHub Actions workflows live in `.github/workflows/`:

| Workflow | When it runs | What it does |
|---|---|---|
| `tests` (`tests.yml`) | On every push to any branch and on every pull request | Installs the exact locked versions (`uv sync --locked`), then runs `ruff check`, `ruff format --check` and `pytest` |
| `refresh data` (`refresh.yml`) | Every day at 05:17 UTC (06:17 in Paris in winter, 07:17 in summer), or manually with the **Run workflow** button | Runs the pipeline on the last 10 days from the live APIs (`--source api --days 10`), runs the monitoring checks (see [Monitoring](#monitoring)), then commits `data/processed/energy_hourly.parquet` and `reports/monitoring.json` if they changed |

Because the pipeline is idempotent, re-fetching 10 days every morning never duplicates rows. It also
picks up hours published late and corrected values.

**Where to see the results**

- The **tests** badge at the top of this README shows whether the last run passed.
- The **Actions** tab on GitHub lists every run, with the log of each step.
- The daily data updates appear in the commit history as `Refresh data YYYY-MM-DD`, made by
  `github-actions[bot]`. When nothing new was published, the run prints `No new data.` and makes
  no commit.
- If a run fails (validation error, API down), nothing is saved or committed and GitHub sends an
  email notification.

Scheduled runs may start late when GitHub is busy. In a public repository, GitHub switches the schedule off
after 60 days without activity. Re-enable it from the Actions tab.

Run `git pull` at the start of each working session: the scheduled workflow commits to `main`.

## Monitoring

A data failure raises no error: the application still loads, but the figures are old or wrong.
`src/energy_pipeline/monitoring.py` checks the hourly table after each refresh:

```bash
uv run python -m energy_pipeline.monitoring           # writes reports/monitoring.html and .json
uv run python -m energy_pipeline.monitoring --check   # same, exits with code 1 if a check fails
```

| Check | Question | Threshold | Blocking? |
|---|---|---|---|
| Freshness | Is the last row recent? | Older than **72 hours** = stale | Yes |
| Completeness | Are hours missing from the last 30 days? | More than **2 %** of hours missing (about 14 h out of 720) | Yes |
| Drift | Are the last 30 days distributed like the same 30 days one year earlier? | Wasserstein distance > 0.1 on `consumption_mw`, `temperature_c`, `wind_kmh`, `humidity_pct`, `solar_mw` | No, reported only |

Drift is not blocking: a warmer autumn than last year is a change in the world, not a broken
pipeline. It is shown in the **Monitoring** tab of the application and in the Evidently page.

**Outputs**

- `reports/monitoring.json`: a short summary, committed by the scheduled workflow every day.
- `reports/monitoring.html`: the full Evidently page (not committed, see `.gitignore`). In the
  workflow it is kept for 14 days as the `monitoring-report` artifact of each run.

**What a red run means.** The `refresh data` workflow runs the monitoring with `--check` after the
pipeline. If it turns red at *Monitor the data*, the table is stale or has a gap: read the
`CHECK FAILED` line in the log. Usually an API did not publish (start the run again later), or the
table has a gap older than the 10 refreshed days (fill it once with
`uv run python -m energy_pipeline.pipeline --source api --days 20`). The monitoring report and
summary are still saved and committed (`if: always()`), and GitHub emails the owner of the
workflow.

## API keys

Keys are never written in a file tracked by Git.

- **Locally:** put them in a `.env` file at the project root (already in `.gitignore`), for example
  `DEMO_API_KEY=...`, and run with `uv run --env-file .env python ...`.
- **On GitHub:** add them under *Settings → Secrets and variables → Actions*. Workflows receive them
  as environment variables (`${{ secrets.DEMO_API_KEY }}`), and GitHub masks their value in logs.

## Output columns (`build_hourly_table`)

One row per UTC hour present in both sources.

| Column | Unit | Meaning |
|---|---|---|
| `timestamp` | UTC datetime | Start of the hour |
| `consumption_mw` | MW | Mean electricity consumption in PACA over the hour |
| `solar_mw` | MW | Mean solar production |
| `wind_mw` | MW | Mean wind production |
| `hydro_mw` | MW | Mean hydroelectric production |
| `thermal_mw` | MW | Mean thermal (fossil) production |
| `temperature_c` | °C | Air temperature at 2 m in Marseille |
| `wind_kmh` | km/h | Wind speed at 10 m |
| `humidity_pct` | % | Relative humidity at 2 m |

When the same timestamp is published several times, the most reviewed version is kept
(définitives > consolidées > temps réel).

## Application

```bash
uv run streamlit run app/streamlit_app.py     # conda: streamlit run app/streamlit_app.py
```

The browser opens http://localhost:8501 (stop with Ctrl+C). Four tabs: the indicators with their
definitions, the probability and decision for a high-demand day (one day, or many from a CSV), the
types of day found by clustering, and the monitoring of the data.

The application only reads files committed to Git, so it works from a fresh clone:
`data/processed/energy_hourly.parquet` (refreshed every day), `models/*.joblib` and their cards
`models/*.json`. After retraining, run `python -m energy_pipeline.export_models` and commit `models/`.

## Project layout

```
config.toml               settings
src/energy_pipeline/      code (config.py, ingest.py, validate.py, transform.py, pipeline.py, monitoring.py)
reports/                  monitoring.json (committed) and monitoring.html (not committed)
tests/                    automatic tests
notebooks/                exploration only (archived messy notebook)
data/frozen/              frozen copy of the data
data/processed/           output of the pipeline (not committed)
app/                      the Streamlit application
.streamlit/config.toml    colours and fonts of the application
models/                   exported models (.joblib) and their cards (.json)
```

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

## Project layout

```
config.toml               settings
src/energy_pipeline/      code (config.py, ingest.py, validate.py, transform.py, pipeline.py)
tests/                    automatic tests
notebooks/                exploration only (archived messy notebook)
data/frozen/              frozen copy of the data
data/processed/           output of the pipeline (not committed)
```

\# energy-pipeline



Joins the electricity consumption and production of Provence-Alpes-Côte d'Azur with the

weather in Marseille into one clean hourly table.



\## Data sources



Frozen copies are stored in `data/frozen/` :



| File | Content | Source |

| `consumption\_paca.csv` | Consumption and production in PACA (MW), every 15 or 30 min, since November 2024. Separator `;` | ODRÉ, éCO2mix regional open data |

| `weather\_marseille.csv` | Temperature, wind speed and humidity in Marseille, every hour | Open-Meteo |



\## Installation



Requires Python ≥ 3.11 (3.12 recommended).



\*\*With uv\*\*



```bash

git clone <url-of-this-repository>

cd energy-pipeline

uv sync

```



\*\*With conda\*\*



```bash

git clone <url-of-this-repository>

cd energy-pipeline

conda create -n mlops python=3.12 -y

conda activate mlops

pip install -e . --group dev

```



With conda, omit `uv run` from the commands below.



\## Settings



Settings live in `config.toml` (data folder, region code, coordinates of Marseille).

To read the data from another folder, set the `DATA\_DIR` environment variable.



\## Usage



```python

import pandas as pd

from energy\_pipeline.config import load\_config

from energy\_pipeline.transform import build\_hourly\_table, clean\_consumption, clean\_weather



config = load\_config()

consumption = clean\_consumption(

&#x20;   pd.read\_csv(config.data\_dir / "frozen" / "consumption\_paca.csv", sep=";")

)

weather = clean\_weather(pd.read\_csv(config.data\_dir / "frozen" / "weather\_marseille.csv"))

hourly = build\_hourly\_table(consumption, weather)  # 18190 rows x 9 columns on the frozen data

```



\## Checks



```bash

uv run ruff check   # static analysis

uv run pytest       # tests

```



\## Output columns (`build\_hourly\_table`)



One row per UTC hour present in both sources.



| Column | Unit | Meaning |

| `timestamp` | UTC datetime | Start of the hour |

| `consumption\_mw` | MW | Mean electricity consumption in PACA over the hour |

| `solar\_mw` | MW | Mean solar production |

| `wind\_mw` | MW | Mean wind production |

| `hydro\_mw` | MW | Mean hydroelectric production |

| `thermal\_mw` | MW | Mean thermal (fossil) production |

| `temperature\_c` | °C | Air temperature at 2 m in Marseille |

| `wind\_kmh` | km/h | Wind speed at 10 m |

| `humidity\_pct` | % | Relative humidity at 2 m |



When the same timestamp is published several times, the most reviewed version is kept

(définitives > consolidées > temps réel).



\## Project layout



```

config.toml               settings

pyproject.toml            settings

src/energy\_pipeline/      code (config.py, transform.py)

tests/                    automatic tests

notebooks/                exploration only (archived messy notebook)

data/frozen/              frozen copy of the data

```


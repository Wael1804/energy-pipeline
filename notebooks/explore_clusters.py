import matplotlib.pyplot as plt
import mlflow
import pandas as pd

from energy_pipeline import features
from energy_pipeline.train import CLUSTERING_NAME, TRACKING_URI, load_hourly

mlflow.set_tracking_uri(TRACKING_URI)
profiles = features.daily_profiles(load_hourly())


def describe(model_uri: str, title: str) -> None:
    model = mlflow.sklearn.load_model(model_uri)
    labels = pd.Series(model.predict(profiles), index=pd.to_datetime(profiles.index), name="cluster")
    print(f"===== {title}")
    print(pd.crosstab(labels, labels.index.month))
    print(pd.crosstab(labels, labels.index.dayofweek >= 5).rename(columns={False: "weekday", True: "weekend"}))
    profiles.groupby(labels.values).mean().T.plot(marker="o", title=title)
    plt.ylabel("consumption / daily mean")


describe(f"models:/{CLUSTERING_NAME}/latest", "k=2 (registered)")
describe("runs:/299ed84f42fa477988ff4bd529129f47/model", "k=4")
plt.show()
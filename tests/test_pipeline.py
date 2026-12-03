import shutil
from pathlib import Path

import pandas as pd
import pytest
import requests

from energy_pipeline import pipeline

FROZEN = Path(__file__).resolve().parents[1] / "data" / "frozen"


@pytest.fixture
def no_internet(monkeypatch):
    def refuse(*args, **kwargs):
        raise requests.ConnectionError("no internet in this test")

    monkeypatch.setattr(requests, "get", refuse)


def data_dir_with_frozen_copy(folder: Path) -> Path:
    shutil.copytree(FROZEN, folder / "frozen")
    return folder


def test_pipeline_frozen_runs_offline(tmp_path, no_internet):
    output = pipeline.run("frozen", data_dir_with_frozen_copy(tmp_path))
    table = pd.read_parquet(output)
    assert len(table) > 10_000
    assert table["consumption_mw"].notna().all()


def test_pipeline_is_idempotent(tmp_path, no_internet):
    data_dir = data_dir_with_frozen_copy(tmp_path)
    first = pd.read_parquet(pipeline.run("frozen", data_dir))
    second = pd.read_parquet(pipeline.run("frozen", data_dir))
    assert len(second) == len(first)
    assert second["timestamp"].is_unique


# Exercise C.1
def test_pipeline_works_in_path_with_spaces_and_accents(tmp_path, no_internet):
    folder = tmp_path / "Mes données 2026"
    folder.mkdir()
    output = pipeline.run("frozen", data_dir_with_frozen_copy(folder))
    table = pd.read_parquet(output)
    assert output.is_relative_to(folder)
    assert len(table) > 10_000
    assert table["consumption_mw"].notna().all()


# Exercise B: the new row wins and the result is sorted
def test_merge_with_existing_keeps_new_rows_and_sorts(tmp_path):
    hours = pd.date_range("2025-01-01", periods=3, freq="1h", tz="UTC")
    output_path = tmp_path / "hourly.parquet"
    pd.DataFrame({"timestamp": hours[:2], "consumption_mw": [1000.0, 2000.0]}).to_parquet(
        output_path, index=False
    )
    # New data: hour 1 has been corrected, hour 2 is new; given in reverse order.
    new = pd.DataFrame({"timestamp": [hours[2], hours[1]], "consumption_mw": [3000.0, 2500.0]})

    merged = pipeline.merge_with_existing(new, output_path)

    assert list(merged["timestamp"]) == list(hours)
    assert list(merged["consumption_mw"]) == [1000.0, 2500.0, 3000.0]


# Exercise D (optional)
def test_main_exits_with_code_1_and_saves_nothing_on_invalid_data(
    tmp_path, monkeypatch, no_internet
):
    data_dir = data_dir_with_frozen_copy(tmp_path)
    consumption_file = data_dir / "frozen" / "consumption_paca.csv"
    raw = pd.read_csv(consumption_file, sep=";")
    raw.loc[0, "consommation"] = -40
    raw.to_csv(consumption_file, sep=";", index=False)

    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setattr("sys.argv", ["pipeline", "--source", "frozen"])

    with pytest.raises(SystemExit) as exit_info:
        pipeline.main()

    assert exit_info.value.code == 1
    assert not (data_dir / "processed" / pipeline.OUTPUT_NAME).exists()

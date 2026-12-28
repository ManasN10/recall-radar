import numpy as np
import pandas as pd
import pytest

from radar import evaluate
from radar.evaluate import bootstrap, caught, measure, monthly_alerts, recalled_pairs
from radar.models import METHODS
from radar.panel import FEATURES


def rows(n_vehicles=120, months=range(24289, 24297)):
    frame = pd.DataFrame(
        [(m, v, 0) for m in months for v in range(n_vehicles)],
        columns=["as_of", "vehicle", "component"],
    )
    frame["n_new"] = 0.0
    frame["recall_next_6m"] = (frame["vehicle"] == 0).astype(int)
    frame["recall_on"] = pd.Timestamp("2024-08-15")
    return frame


def test_lists_are_full_and_repeats_wait_six_months():
    frame = rows(n_vehicles=400)
    alerts = monthly_alerts(frame, -frame["vehicle"].to_numpy())
    assert (alerts.groupby("as_of").size() == 50).all()
    top = alerts[alerts["vehicle"] == 0]["as_of"].tolist()
    assert top == [24289, 24295]


def test_measures_by_hand():
    frame = rows()
    alerts = monthly_alerts(frame[frame["as_of"] == 24289], -frame["vehicle"].to_numpy()[:120])
    recalled = recalled_pairs(frame)
    result = measure(alerts, recalled)
    assert (result["alerts"], result["correct"], result["recall"]) == (50, 1, 1.0)
    assert result["precision"] == 0.02 and result["false_alarms_per_correct"] == 49
    assert (
        result["median_warning_days"]
        == (pd.Timestamp("2024-08-15") - pd.Timestamp("2024-02-01")).days
    )
    interval = bootstrap({"a": alerts, "b": alerts}, recalled, "a")
    assert interval["a"]["precision"][0] <= 0.02 <= interval["a"]["precision"][1]
    assert interval["b"]["precision_gain_over_threshold"] == [0.0, 0.0]


def test_a_missed_recall_has_no_warning():
    frame = rows()
    missed = pd.DataFrame(
        {"vehicle": [7], "component": [0], "recall_on": [pd.Timestamp("2024-03-01")]}
    )
    alerts = monthly_alerts(frame, frame["vehicle"].to_numpy())
    assert caught(alerts, missed)["warning_days"].isna().all()


@pytest.mark.parametrize("method", METHODS)
def test_models_rank_a_planted_signal(method):
    rng = np.random.default_rng(0)
    data = pd.DataFrame(rng.poisson(2, (4000, len(FEATURES))).astype("float32"), columns=FEATURES)
    data["component"] = rng.integers(0, 3, 4000)
    label = (data["z_vs_peers"] + rng.normal(0, 0.5, 4000) > 4).astype(int).to_numpy()
    score = METHODS[method](FEATURES).fit(data, label, np.ones(4000)).score(data)
    assert score[label == 1].mean() > score[label == 0].mean()


def test_test_years_need_permission_and_run_once(tmp_path, monkeypatch):
    monkeypatch.delenv("FINAL", raising=False)
    with pytest.raises(SystemExit, match="FINAL=1"):
        evaluate.final()
    monkeypatch.setenv("FINAL", "1")
    monkeypatch.setattr(evaluate, "FINAL_LOG", tmp_path / "runs")
    (tmp_path / "runs").write_text("{}")
    with pytest.raises(SystemExit, match="already scored"):
        evaluate.final()

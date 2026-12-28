from datetime import date

import numpy as np
import pandas as pd
import pytest

from radar.labels import HORIZON, SPLITS, split_bounds
from radar.leakage import differences, rebuild, with_names
from radar.panel import FEATURES, Tables, build, month_index, month_start, read_tables
from radar.sample import sample_warehouse

CAR = "ACME|ROCKET|2010"


def tables(complaints, recalls=(), investigations=()):
    def frame(rows, columns):
        table = pd.DataFrame(list(rows), columns=columns)
        for column in columns:
            if column in ("date_added", "reported_on", "opened_on", "closed_on"):
                table[column] = pd.to_datetime(table[column]).astype("datetime64[s]")
        return table

    return Tables(
        frame(
            [(CAR, 2010, *c) for c in complaints],
            [
                "vehicle_id",
                "model_year",
                "component_group",
                "odi_no",
                "date_added",
                "crash",
                "fire",
            ],
        ),
        frame(
            [(CAR, 2010, *r) for r in recalls],
            ["vehicle_id", "model_year", "component_group", "reported_on"],
        ),
        frame(
            [(CAR, 2010, *i) for i in investigations],
            ["vehicle_id", "model_year", "component_group", "opened_on", "closed_on"],
        ),
    )


def run(data, start, end):
    frames = [frame.assign(day=month_start(int(frame["as_of"].iloc[0])) if len(frame) else None)
              for _, frame in build(data, start, end)]  # fmt: skip
    return pd.concat(frames, ignore_index=True)


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    return read_tables(sample_warehouse(tmp_path_factory.mktemp("w") / "s.duckdb"))


def test_one_complaint_counts_once_per_component():
    data = tables([
        ("engine", 1, "2012-01-05", 1, 0),
        ("engine", 1, "2012-01-05", 0, 0),  # the same complaint, another engine part
        ("steering", 1, "2012-01-05", 1, 0),
        ("engine", 1, "2012-02-09", 0, 1),  # listed again a month later
        ("engine", 2, "2012-01-20", 0, 0),
    ])  # fmt: skip
    january = run(data, date(2012, 2, 1), date(2012, 2, 1))
    assert january["n_new"].tolist() == [2, 1]
    assert january["total_complaints_vehicle"].tolist() == [2, 2]
    assert january["crash_share"].tolist() == [0.5, 1.0]
    assert run(data, date(2012, 3, 1), date(2012, 3, 1))["n_new"].tolist() == [0, 0]


def test_months_without_complaints_stay_in_the_panel():
    data = tables([("engine", 1, "2012-01-05", 0, 0), ("engine", 2, "2012-05-05", 0, 0)])
    rows = run(data, date(2012, 1, 1), date(2012, 6, 1))
    assert rows["n_new"].tolist() == [1, 0, 0, 0, 1]
    assert rows["n_prev_3"].tolist() == [0, 1, 1, 1, 0]


def test_rows_stop_at_the_recall_and_labels_look_six_months_ahead():
    data = tables([("engine", 1, "2012-01-05", 0, 0)], [("engine", "2012-10-15")])
    rows = run(data, date(2012, 2, 1), date(2013, 1, 1))
    # The last row is scored on the first day of the recall month, before the recall.
    assert rows["day"].tolist() == [date(2012, m, 1) for m in range(2, 11)]
    assert rows["recall_next_6m"].tolist() == [0, 0, 0, 1, 1, 1, 1, 1, 1]


def test_investigation_counts_only_while_open():
    data = tables([("engine", 1, "2012-01-05", 0, 0)], (), [("engine", "2012-03-10", "2012-05-20")])
    rows = run(data, date(2012, 2, 1), date(2012, 7, 1))
    assert rows["open_investigation"].tolist() == [0, 0, 1, 1, 0, 0]


def test_splits_leave_no_label_reaching_into_the_next_period():
    names = ["train", "validate", "test"]
    for earlier, later in zip(names, names[1:], strict=False):
        assert split_bounds(earlier)[1] + HORIZON < split_bounds(later)[0] + 1
    assert SPLITS["train"][0] == date(2010, 2, 1)


def test_rebuilding_a_past_month_gives_the_same_rows(sample):
    checked = 0
    for day in (date(2007, 6, 1), date(2009, 3, 1), date(2010, 3, 1), date(2016, 9, 1)):
        history, full = next(build(sample, day, day))
        # A longer history must not change the month either.
        longer, later = list(build(sample, day, date(day.year + 1, 1, 1)))[0]
        past = rebuild(sample, month_index(day))
        full = with_names(full, history.vehicles, history.groups)
        assert differences(full, past) == 0
        assert differences(with_names(later, longer.vehicles, longer.groups), past) == 0
        checked += len(full)
    assert checked > 100


def test_planted_future_complaints_change_no_feature(sample):
    day = date(2010, 3, 1)
    planted = sample.complaint.iloc[:300].assign(date_added=pd.Timestamp(day), crash=1, fire=1)
    planted["odi_no"] += 10**8
    dirty = Tables(
        pd.concat([sample.complaint, planted], ignore_index=True), sample.recall,
        sample.investigation,
    )  # fmt: skip
    _, clean_rows = next(build(sample, day, day))
    _, dirty_rows = next(build(dirty, day, date(2010, 6, 1)))
    assert np.array_equal(clean_rows[FEATURES], dirty_rows[FEATURES])
    earlier = planted.assign(date_added=pd.Timestamp("2010-02-10"))
    early = Tables(pd.concat([sample.complaint, earlier]), sample.recall, sample.investigation)
    _, moved = next(build(early, day, day))
    assert moved["n_new"].sum() > clean_rows["n_new"].sum()  # the test can see a change


def test_a_leak_would_be_caught(sample):
    day = date(2010, 3, 1)
    history, full = next(build(sample, day, day))
    full = with_names(full, history.vehicles, history.groups)
    full.loc[0, "n_new"] += 1
    assert differences(full, rebuild(sample, month_index(day))) == 1

import zipfile

import pytest

from radar.components import OTHER, read_map, suggest_group
from radar.download import zip_is_whole
from radar.layouts import (
    COMPLAINTS,
    LayoutError,
    ParseStats,
    check,
    open_lines,
    parse_date,
    parse_lines,
)
from radar.sample import FILES, FIXTURES


def line(**values):
    fields = [b""] * COMPLAINTS.n_fields
    for name, value in values.items():
        fields[COMPLAINTS.fields[name] - 1] = value
    return b"\t".join(fields) + b"\r\n"


@pytest.mark.parametrize("name", FILES)
def test_fixture_matches_the_documented_layout(name):
    stats = ParseStats()
    rows = list(parse_lines(open_lines(FIXTURES / name), FILES[name], stats))
    assert stats.bad == 0 and len(rows) == stats.lines > 50
    check(stats, FILES[name])


def test_fixture_holds_no_text_or_personal_fields():
    allowed = set(COMPLAINTS.fields.values()) | {3}  # 3 is the manufacturer
    with (FIXTURES / "complaints.txt").open("rb") as handle:
        for raw in handle:
            for position, value in enumerate(raw.rstrip(b"\r\n").split(b"\t"), start=1):
                assert position in allowed or value == b""


def test_stray_quotes_are_ordinary_characters():
    lines = [line(cmplid=b"1", model=b'3" LIFT'), line(cmplid=b"2", model=b'"X')]
    rows = list(parse_lines(iter(lines), COMPLAINTS, ParseStats()))
    assert [r["model"] for r in rows] == ['3" LIFT', '"X']


def test_wrong_field_count_fails_the_load():
    stats = ParseStats()
    assert list(parse_lines(iter([b"a\tb\n", b"\n"]), COMPLAINTS, stats)) == []
    assert (stats.bad, stats.blank) == (1, 1)
    with pytest.raises(LayoutError):
        check(stats, COMPLAINTS)
    with pytest.raises(LayoutError):
        check(ParseStats(), COMPLAINTS)


@pytest.mark.parametrize("text", ["", "20230230", "2023011", "00000000", "abcdefgh"])
def test_bad_dates_become_missing(text):
    assert parse_date(text) is None


def test_half_written_zip_is_refused(tmp_path):
    whole = tmp_path / "a.zip"
    with zipfile.ZipFile(whole, "w") as archive:
        archive.writestr("a.txt", "x" * 5000)
    assert zip_is_whole(whole)
    cut = tmp_path / "b.zip"
    cut.write_bytes(whole.read_bytes()[:-40])
    assert not zip_is_whole(cut)


def test_component_map_is_complete_for_the_sample():
    mapping = read_map()
    assert OTHER not in mapping.values()
    for name, layout in FILES.items():
        for row in parse_lines(open_lines(FIXTURES / name), layout, ParseStats()):
            assert row["component_raw"] in mapping
    assert suggest_group("SOMETHING NEW") == OTHER

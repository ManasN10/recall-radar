"""Field positions in NHTSA's flat files, and a strict line parser.

Positions are 1-based, as in NHTSA's own layout documents (CMPL.txt, RCL.txt, INV.txt).
Free text, partial VINs, cities and names are never read past this module.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


class LayoutError(ValueError):
    """The file does not match the documented layout, so nothing may be loaded."""


@dataclass(frozen=True)
class Layout:
    name: str
    n_fields: int
    fields: dict[str, int]
    max_bad_share: float = 0.0001


COMPLAINTS = Layout(
    "complaints",
    51,
    {
        "cmplid": 1,
        "odi_no": 2,
        "make": 4,
        "model": 5,
        "model_year": 6,
        "crash": 7,
        "date_failed": 8,
        "fire": 9,
        "injured": 10,
        "deaths": 11,
        "component_raw": 12,
        "date_added": 16,
        "date_received": 17,
        "product_type": 46,
    },
)
RECALLS = Layout(
    "recalls",
    29,
    {
        "record_id": 1,
        "campaign_no": 2,
        "make": 3,
        "model": 4,
        "model_year": 5,
        "component_raw": 7,
        "product_type": 11,
        "influenced_by": 14,
        "reported_on": 16,
        "record_created": 17,
    },
)
INVESTIGATIONS = Layout(
    "investigations",
    11,
    {
        "action_no": 1,
        "make": 2,
        "model": 3,
        "model_year": 4,
        "component_raw": 5,
        "opened_on": 7,
        "closed_on": 8,
        "campaign_no": 9,
    },
)

SOURCES: dict[str, Layout] = {
    "cmpl/FLAT_CMPL.zip": COMPLAINTS,
    "rcl/FLAT_RCL_PRE_2010.zip": RECALLS,
    "rcl/FLAT_RCL_POST_2010.zip": RECALLS,
    "inv/FLAT_INV.zip": INVESTIGATIONS,
}


@dataclass
class ParseStats:
    lines: int = 0
    blank: int = 0
    bad: int = 0
    bad_examples: list[int] = field(default_factory=list)


def parse_date(text: str) -> date | None:
    """YYYYMMDD, or None when blank or impossible."""
    text = text.strip()
    if len(text) != 8 or not text.isdigit():
        return None
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:]))
    except ValueError:
        return None


def parse_int(text: str) -> int:
    text = text.strip()
    return int(text) if text.isdigit() else 0


def parse_lines(
    lines: Iterator[bytes], layout: Layout, stats: ParseStats
) -> Iterator[dict[str, str]]:
    """Yield the wanted fields of each line. Quotes are ordinary characters.

    A line with the wrong number of fields is counted, never guessed at.
    """
    wanted = [(name, position - 1) for name, position in layout.fields.items()]
    for raw in lines:
        stats.lines += 1
        parts = raw.rstrip(b"\r\n").split(b"\t")
        if len(parts) == 1 and not parts[0].strip():
            stats.blank += 1
            continue
        if len(parts) != layout.n_fields:
            stats.bad += 1
            if len(stats.bad_examples) < 5:
                stats.bad_examples.append(stats.lines)
            continue
        yield {name: parts[i].decode("cp1252", "replace").strip() for name, i in wanted}


def check(stats: ParseStats, layout: Layout) -> None:
    if stats.lines == 0:
        raise LayoutError(f"{layout.name}: the file is empty")
    if stats.bad / stats.lines > layout.max_bad_share:
        raise LayoutError(
            f"{layout.name}: {stats.bad} of {stats.lines} lines do not have "
            f"{layout.n_fields} fields (first at lines {stats.bad_examples})"
        )


def open_lines(path: Path) -> Iterator[bytes]:
    """Lines of a flat file, read straight from its zip so nothing is unpacked."""
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            names = [n for n in archive.namelist() if n.lower().endswith(".txt")]
            if len(names) != 1:
                raise LayoutError(f"{path.name}: expected one .txt inside, found {names}")
            with archive.open(names[0]) as handle:
                yield from io.BufferedReader(handle, 1 << 20)  # type: ignore[type-var]
    else:
        with path.open("rb") as handle:
            yield from handle

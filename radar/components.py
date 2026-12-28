"""Maps NHTSA's component text to a short list of part groups.

`data_ref/component_map.csv` is the source of truth and is meant to be edited by hand.
`suggest_group` only proposes a group for text the file has not seen before.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

MAP_PATH = Path(__file__).parent.parent / "data_ref" / "component_map.csv"
OTHER = "other"  # text the map does not know: AC7 limits this
UNSPECIFIED = "unspecified"  # NHTSA's own "unknown or other", or blank

_PREFIXES: list[tuple[str, str]] = [
    ("AIR BAGS", "air_bags"),
    ("SEAT BELTS", "seat_belts"),
    ("SEATS", "seats"),
    ("CHILD SEAT", "child_seat"),
    ("Chest Clip", "child_seat"),
    ("Carry Handle", "child_seat"),
    ("Tether", "child_seat"),
    ("Insert, Padding", "child_seat"),
    ("Harness", "child_seat"),
    ("I suspect the car seat", "child_seat"),
    ("HYBRID PROPULSION", "electrical"),
    ("ELECTRICAL SYSTEM", "electrical"),
    ("ENGINE", "engine"),
    ("FUEL", "fuel"),
    ("POWER TRAIN", "power_train"),
    ("SERVICE BRAKES", "service_brakes"),
    ("PARKING BRAKE", "parking_brake"),
    ("STEERING", "steering"),
    ("SUSPENSION", "suspension"),
    ("STRUCTURE", "structure"),
    ("LATCHES", "latches"),
    ("VISIBILITY", "visibility"),
    ("EXTERIOR LIGHTING", "lighting"),
    ("INTERIOR LIGHTING", "lighting"),
    ("VEHICLE SPEED CONTROL", "speed_control"),
    ("FORWARD COLLISION", "driver_assist"),
    ("LANE DEPARTURE", "driver_assist"),
    ("BACK OVER PREVENTION", "backup_camera"),
    ("ELECTRONIC STABILITY", "stability_control"),
    ("TRACTION CONTROL", "stability_control"),
    ("ROLLOVER", "stability_control"),
    ("TIRES", "tires_wheels"),
    ("WHEELS", "tires_wheels"),
    ("EQUIPMENT", "equipment"),
    ("TRAILER", "equipment"),
    ("COMMUNICATION", "equipment"),
    ("UNKNOWN", UNSPECIFIED),
    ("Other/", UNSPECIFIED),
    ("OTHER", UNSPECIFIED),
    ("NONE", UNSPECIFIED),
    ("FIRERELATED", UNSPECIFIED),
]


def suggest_group(raw: str) -> str:
    text = raw.strip()
    if not text:
        return UNSPECIFIED
    for prefix, group in _PREFIXES:
        if text.upper().startswith(prefix.upper()):
            return group
    return OTHER


def read_map(path: Path = MAP_PATH) -> dict[str, str]:
    mapping: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["raw_text"] in mapping:
                raise ValueError(f"{path.name}: {row['raw_text']!r} is mapped twice")
            mapping[row["raw_text"]] = row["group"]
    return mapping


def extend_map(raw_values: Iterable[str], path: Path = MAP_PATH) -> int:
    """Append unseen text with a suggested group and reviewed=no. Existing rows never change."""
    known = read_map(path) if path.exists() else {}
    new = sorted({v.strip() for v in raw_values} - known.keys())
    first = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        if first:
            writer.writerow(["raw_text", "group", "reviewed"])
        for value in new:
            writer.writerow([value, suggest_group(value), "no"])
    return len(new)

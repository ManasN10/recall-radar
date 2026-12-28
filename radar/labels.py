"""Labels and the year splits. A label looks six months ahead, so the splits leave gaps."""

from __future__ import annotations

from datetime import date

import numpy as np

HORIZON = 6
NO_RECALL = 10**6

# As-of dates. The month being watched is the one before, so the row for January 2010 is scored on
# February 1, 2010. Its label covers the six months from that day.
SPLITS: dict[str, tuple[date, date]] = {
    "train": (date(2010, 2, 1), date(2021, 7, 1)),  # January 2010 to June 2021
    "validate": (date(2022, 2, 1), date(2023, 7, 1)),  # January 2022 to June 2023
    "test": (date(2024, 2, 1), date(2026, 1, 1)),  # January 2024 to December 2025
}


def label_at(first_recall_month: np.ndarray, as_of: int) -> np.ndarray:
    """1 when the first recall is reported in the HORIZON months starting on the as-of date."""
    return ((first_recall_month >= as_of) & (first_recall_month < as_of + HORIZON)).astype(np.int8)


def split_bounds(name: str) -> tuple[int, int]:
    first, last = SPLITS[name]
    return first.year * 12 + first.month - 1, last.year * 12 + last.month - 1

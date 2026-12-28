"""Check that the README's numbers match the result files and that its last line is the AI note."""

from __future__ import annotations

import json
from pathlib import Path

from radar.evaluate import RESULTS

NOTE_HEADING = "## AI assistance"


def expected() -> list[str]:
    read = {
        n: json.loads((RESULTS / f"{n}.json").read_text())
        for n in ("test", "campaigns", "gate", "panel", "leakage", "map_coverage")
    }
    texts = [
        f"{100 * read['test']['base_rate']:.2f}%",
        f"{read['gate']['with_10_or_more']:,}",
        f"{read['panel']['rows'] / 1e6:.1f} million",
        f"{read['campaigns']['recalls_in_window']:,}",
        f"{read['campaigns']['recalls_in_reach']}",
        f"{100 * read['map_coverage']['unspecified_share']:.1f}%",
    ]
    for key, row in read["test"]["methods"].items():
        low, high = read["campaigns"]["methods"][key]["precision_95_by_make_and_component"]
        texts.append(
            f"| {100 * row['precision']:.1f}% | {100 * low:.1f}% to {100 * high:.1f}% "
            f"| {100 * row['recall']:.1f}% | {row['median_warning_days']:g} days |"
        )
    if not read["leakage"]["passed"]:
        raise SystemExit("the leakage check did not pass")
    return texts


def main() -> None:
    readme = Path("README.md").read_text()
    missing = [t for t in expected() if t not in readme]
    if missing:
        raise SystemExit(f"README numbers that don't match the result files: {missing}")
    ending = [line for line in readme.splitlines() if line.strip()][-2:]
    if ending[0] != NOTE_HEADING:
        raise SystemExit("the AI assistance note must be the README's last line")
    print("README matches the result files")


if __name__ == "__main__":
    main()

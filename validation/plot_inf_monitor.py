#!/usr/bin/env python3
"""Plot the Inf/Fin monitor evaluation as a row-normalized heatmap.

Reads ``submitted/data-inf-monitor.csv`` and writes
``submitted/fig/inf-monitor.pdf`` (and ``.png``).

Rows are networks, ordered by group and state width.  Columns are monitor
outcomes: Good, Bad, Ugly, Resource Limit, and any other non-verdict reason
present in the data.  Cell colour is the share of cases in that row; the text
shows the share and the raw count.  The colour map is Viridis.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import rc  # noqa: E402

rc("text", usetex=True)
rc("font", family="serif", size=12)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "submitted" / "data-inf-monitor.csv"
FIGDIR = ROOT / "submitted" / "fig"

STATUS_KEYS = (
    "good",
    "bad",
    "ugly",
    "resource_limit",
    "inconclusive",
    "indeterminate",
    "backend_unavailable",
)
STATUS_LABELS = {
    "good": "Good",
    "bad": "Bad",
    "ugly": "Ugly",
    "resource_limit": "Resource\nLimit",
    "inconclusive": "Inconclusive",
    "indeterminate": "Indeterminate",
    "backend_unavailable": "Backend\nUnavailable",
}

TICK = 12
TITLE = 14
CELL = 9.5
TIER_ORDER = {"small": 0, "large": 1}


def _read() -> list[dict]:
    with DATA.open(newline="") as handle:
        return list(csv.DictReader(handle))


def _bucket(row: dict) -> str:
    if row["status"] == "decided":
        bucket = row["actual"].lower()
        return bucket if bucket in STATUS_KEYS else "inconclusive"
    return {
        "resource-limit": "resource_limit",
        "inconclusive": "inconclusive",
        "indeterminate": "indeterminate",
        "backend-unavailable": "backend_unavailable",
    }.get(row["status"], "inconclusive")


def _collect(rows: list[dict]):
    grouped: dict[tuple[str, str], dict[str, int]] = {}
    network_n: dict[str, int] = {}
    for row in rows:
        tier, network = row["tier"], row["network"]
        network_n[network] = int(row["|B|"])
        key = (tier, network)
        if key not in grouped:
            grouped[key] = {status: 0 for status in STATUS_KEYS}
        grouped[key][_bucket(row)] += 1

    order = sorted(
        grouped,
        key=lambda key: (TIER_ORDER[key[0]], network_n[key[1]], key[1]))
    columns = [
        status for status in STATUS_KEYS
        if any(grouped[key][status] for key in order)
    ]
    counts = np.array(
        [[grouped[key][status] for status in columns] for key in order],
        dtype=int)
    totals = counts.sum(axis=1)
    shares = counts / totals[:, None]
    return order, network_n, columns, counts, shares


def main() -> None:
    if not DATA.is_file():
        print(f"{DATA} is missing; run `python -m validation.inf_monitor` "
              "first", file=sys.stderr)
        raise SystemExit(1)

    rows = _read()
    order, network_n, columns, counts, shares = _collect(rows)

    fig, ax = plt.subplots(figsize=(8.0, 4.2))
    ax.imshow(shares, cmap="viridis", vmin=0.0, vmax=1.0,
              aspect="auto")

    ax.set_xticks(
        range(len(columns)),
        [STATUS_LABELS[column] for column in columns],
        fontsize=TICK)
    ax.set_yticks(
        range(len(order)),
        [f"{network} ($|B|={network_n[network]}$)"
         for _, network in order],
        fontsize=TICK)
    ax.set_title("Monitor outcomes by network", fontsize=TITLE, pad=2)

    for row_index in range(counts.shape[0]):
        for column_index in range(counts.shape[1]):
            count = int(counts[row_index, column_index])
            share = float(shares[row_index, column_index])
            if count == 0:
                text = "—"
            else:
                text = f"{share:.0%} ({count})".replace("%", r"\%")
            colour = "black" if share > 0.55 else "white"
            ax.text(column_index, row_index, text, ha="center",
                    va="center", fontsize=CELL, color=colour)

    small_rows = sum(1 for tier, _ in order if tier == "small")
    if 0 < small_rows < len(order):
        ax.axhline(small_rows - 0.5, color="black", linewidth=1.0)

    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0, pad=2, labelsize=TICK)
    ax.tick_params(axis="x", pad=1)

    fig.tight_layout(pad=0.2)
    FIGDIR.mkdir(parents=True, exist_ok=True)
    for suffix in ("pdf", "png"):
        path = FIGDIR / f"inf-monitor.{suffix}"
        fig.savefig(path, bbox_inches="tight", pad_inches=0.03)
        print(f"wrote {path}", file=sys.stderr)


if __name__ == "__main__":
    main()

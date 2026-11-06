#!/usr/bin/env python3
"""Box plots of per-case Inf/Fin monitor time as if computed separately.

Reads ``submitted/data-inf-monitor.csv`` and writes two figures::

    submitted/fig/inf-monitor-times-small.pdf
    submitted/fig/inf-monitor-times-large.pdf

The figures are split into **small** and **large** networks.

Each observation is one monitor case, timed as if it were computed separately
with no engine sharing.  Every case therefore pays the full symbolic engine
build for its cone (``setup_ms``) plus its own check (``time_ms``)::

    case_s = (time_ms + setup_ms) / 1000

This is deliberately not an amortized or cached cost.  A case in a terminal
group (empty ``cone``) has no engine setup and is timed by its check alone.
Cases below the data's 0.001 ms resolution are clamped to ``FLOOR_S`` for the
logarithmic axis.
"""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import rc  # noqa: E402

from boolnet_random_walk.plot import set_size  # noqa: E402

rc("text", usetex=True)
rc("font", family="serif", size=11)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "submitted" / "data-inf-monitor.csv"
FIGDIR = ROOT / "submitted" / "fig"

GROUPS = ("small", "large")
GROUP_LABELS = {"small": "Small networks", "large": "Large networks"}

FLOOR_S = 5e-7
COLOUR = "#4c72b0"

AXIS = 8.5
TICK = 7.5


def _read() -> list[dict]:
    with DATA.open(newline="") as handle:
        return list(csv.DictReader(handle))


def _case_times(rows: list[dict]) -> tuple[dict[str, list[float]], dict]:
    """Return one standalone time per monitor case."""
    times: dict[str, list[float]] = defaultdict(list)
    meta: dict[str, dict] = {}
    for row in rows:
        network = row["network"]
        case_ms = float(row["time_ms"]) + float(row["setup_ms"])
        times[network].append(max(case_ms / 1000.0, FLOOR_S))
        meta[network] = {"tier": row["tier"], "size": int(row["|B|"])}

    return times, meta


def _networks(times: dict[str, list[float]], meta: dict,
              tier: str) -> list[str]:
    names = [name for name in times if meta[name]["tier"] == tier]
    return sorted(names, key=lambda name: (meta[name]["size"], name))


def _draw(ax, names: list[str], times: dict[str, list[float]],
          meta: dict, xlim: tuple[float, float]) -> None:
    data = [times[name] for name in names]
    positions = np.arange(len(names))

    ax.boxplot(
        data,
        vert=False,
        positions=positions,
        widths=0.52,
        patch_artist=True,
        showfliers=True,
        boxprops={"facecolor": COLOUR, "edgecolor": "black",
                  "linewidth": 0.6, "alpha": 0.75},
        medianprops={"color": "black", "linewidth": 0.9},
        whiskerprops={"color": "black", "linewidth": 0.6},
        capprops={"color": "black", "linewidth": 0.6},
        flierprops={"marker": ".", "markersize": 2.0,
                    "markerfacecolor": "black", "markeredgecolor": "none",
                    "alpha": 0.35},
    )

    ax.set_xscale("log")
    ax.set_xlim(*xlim)
    ax.set_yticks(
        positions,
        [f"{name}\n($|B|={meta[name]['size']}$)" for name in names],
        fontsize=TICK, fontfamily="monospace")
    ax.set_ylim(len(names) - 0.5, -0.5)
    ax.tick_params(axis="both", labelsize=TICK, length=2, pad=1)
    ax.grid(axis="x", which="major", linewidth=0.3, alpha=0.35)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)


def main() -> None:
    if not DATA.is_file():
        print(f"{DATA} is missing; run `python -m validation.inf_monitor` "
              "first", file=sys.stderr)
        raise SystemExit(1)

    rows = _read()
    times, meta = _case_times(rows)
    finite = [value for values in times.values() for value in values]
    xlim = (min(finite) * 0.6, max(finite) * 2.0)

    FIGDIR.mkdir(parents=True, exist_ok=True)
    for group in GROUPS:
        names = _networks(times, meta, group)
        if not names:
            continue

        fig, ax = plt.subplots(
            figsize=set_size(347.12354, fraction=1.0,
                             ratio=0.075 * len(names) + 0.12))
        fig.patch.set_facecolor("white")
        ax.set_facecolor("white")
        _draw(ax, names, times, meta, xlim)
        ax.set_xlabel("Per case monitor time (s)", fontsize=AXIS)
        fig.subplots_adjust(left=0.31, right=0.995, top=0.99, bottom=0.18)

        for suffix in ("pdf", "png"):
            path = FIGDIR / f"inf-monitor-times-{group}.{suffix}"
            fig.savefig(path, bbox_inches="tight")
            print(f"wrote {path}", file=sys.stderr)
        plt.close(fig)

        for name in names:
            values = np.asarray(times[name])
            print(
                f"{GROUP_LABELS[group]}: {name} "
                f"({len(values)} cases, median "
                f"{np.median(values):.3g} s)", file=sys.stderr)


if __name__ == "__main__":
    main()

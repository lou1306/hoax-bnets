#!/usr/bin/env python3
"""Plot the 3-tool CTMC runtime benchmark: mixed weighted vs ASSA-PBN vs MaBoSS.

Reads the aggregate ``submitted/data-bench-units.csv`` (recomputed from
``submitted/data-bench-units-raw.csv``) and writes
``submitted/fig/maboss-bench-runtime.pdf``.

Run from the repository root (with the harness venv that ships matplotlib)::

    python -m validation.plot_bench_maboss
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from boolnet_random_walk.plot import set_size

ROOT = Path(__file__).resolve().parents[1]
UNITS = ROOT / "submitted" / "data-bench-units.csv"
FIGDIR = ROOT / "submitted" / "fig"

NAMES = sorted([
    "mammalian-cell-cycle",
    "budding-yeast-cell-cycle",
    "pancreatic-cancer-reduced",
    "merge-hematopoiesis",
    "tournier-apoptosis",
    "immune-system",
    "epithelial",
    "breast-cancer-mdamb231",
    "breast-cancer-bt549",
])

TOOLS = [
    ("mixed-weighted", r"$\mathsf{Hbs}$", "mixed weighted", "#2a6fdb"),
    ("assa", r"$\mathsf{As}$", "ASSA", "#d9a441"),
    ("maboss", r"$\mathsf{Mb}$", "MaBoSS", "#b4443c"),
]

AXIS = 10
TICK = 8.5
XTICK = 7.0
VALLABEL = 6.0


def select(df: pd.DataFrame, **kwargs) -> pd.DataFrame:
    mask = pd.Series(True, index=df.index)
    for key, value in kwargs.items():
        mask &= df[key] == value
    return df[mask]


def _value(frame: pd.DataFrame, tool: str) -> float:
    row = select(frame, tool=tool)
    if row.empty:
        return float("nan")
    value = row["per_event_s"].iat[0]
    return float("nan") if pd.isna(value) else float(value)


def main() -> None:
    if not UNITS.exists():
        print("benchmark data missing; run `python -m validation.bench_maboss` "
              "first.", file=sys.stderr)
        raise SystemExit(1)

    units = pd.read_csv(UNITS)
    FIGDIR.mkdir(parents=True, exist_ok=True)

    values = []
    for name in NAMES:
        frame = select(units, network=name)
        values.extend(_value(frame, tool) for tool, _, _, _ in TOOLS)
    finite = [value for value in values if np.isfinite(value)]
    lower = min(finite) * 0.45 if finite else 0.4
    upper = max(finite) * 3.0 if finite else 100.0

    fig, axes = plt.subplots(
        3, 3, figsize=set_size(347.12354, fraction=1.0, ratio=0.70),
        sharex=True)
    fig.subplots_adjust(left=0.10, right=0.995, bottom=0.14, top=0.99,
                        wspace=0.26, hspace=0.30)

    for ax, name in zip(axes.flat, NAMES):
        frame = select(units, network=name)
        vals = [_value(frame, tool) for tool, _, _, _ in TOOLS]
        ys = np.arange(len(TOOLS)) * 0.22
        ax.barh(ys, vals, color=[colour for _, _, _, colour in TOOLS],
                height=0.14, edgecolor="white", linewidth=0.4)
        for y, value in zip(ys, vals):
            if not np.isfinite(value):
                continue
            ax.text(value * 1.06, y, f"{value:.1e}", ha="left",
                    va="center", fontsize=VALLABEL)
        ax.set_xscale("log")
        ax.set_xlim(lower, upper)
        ax.set_title(name, fontsize=7.4, pad=2, fontfamily="monospace")
        ax.tick_params(axis="both", labelsize=TICK, length=2)
        ax.set_yticks(ys)
        ax.set_yticklabels([label for _, label, _, _ in TOOLS],
                           fontsize=XTICK)
        ax.set_ylim(ys[-1] + 0.12, ys[0] - 0.12)
        for spine in ax.spines.values():
            spine.set_visible(False)

    fig.supxlabel("Startup-adjusted per-event time (s)", fontsize=AXIS)

    fig.savefig(FIGDIR / "maboss-bench-runtime.pdf", bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {FIGDIR / 'maboss-bench-runtime.pdf'}", file=sys.stderr)

    # --- numeric headline ---------------------------------------------------
    for name in NAMES:
        frame = select(units, network=name)
        pe_mb = _value(frame, "maboss")
        pe_opt = _value(frame, "mixed-weighted")
        pe_assa = _value(frame, "assa")
        if not np.isfinite(pe_mb) or not np.isfinite(pe_opt):
            continue
        parts = [
            f"{name}: MaBoSS {pe_mb:.2e} s/event",
            f"mixed weighted {pe_opt:.2e} s/event "
            f"({pe_opt / pe_mb:.1f}x)",
        ]
        if np.isfinite(pe_assa):
            parts.append(f"ASSA {pe_assa:.2e} s/event "
                         f"({pe_assa / pe_mb:.1f}x)")
        print(" | ".join(parts), file=sys.stderr)


if __name__ == "__main__":
    main()

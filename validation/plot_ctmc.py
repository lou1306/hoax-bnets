#!/usr/bin/env python3
"""Plot the V3 exact-enumeration results.

Reads ``submitted/data-v3.csv`` and writes ``submitted/fig/ctmc.pdf``.

Run from the repository root (with the harness venv that ships matplotlib)::

    python -m validation.plot_ctmc
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

# Importing plot sets the shared paper style (including usetex).
from boolnet_random_walk.plot import set_size

from validation.kernels import loglog_slope

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "submitted" / "data-v3.csv"
FIG = ROOT / "submitted" / "fig" / "ctmc.pdf"

ASYMPTOTIC = 0.01

NAMES = {
    "tiny": "tiny",
    "ring6": "ring-6",
    "toggle": "toggle",
    "mammalian-cell-cycle": "mammalian-cell-cycle",
}

AXIS = 9
TICK = 7.5
LEGEND = 6.5


def slope(frame: pd.DataFrame, lo: float | None = None,
          hi: float | None = None) -> float:
    """Least-squares log-log slope over an (optional) window.

    ``hi`` defaults to ``ASYMPTOTIC`` so the O(h^2) curves are fit on the
    asymptotically clean tail.  The O(h^4) ``stay`` curve is fit over its own
    noise-free window instead of a default ``hi``.
    """
    frame = frame[frame["param_value"] >= (lo if lo is not None else 0.0)]
    frame = frame[frame["param_value"] <= (hi if hi is not None else ASYMPTOTIC)]
    return loglog_slope(frame["param_value"], frame["value"])


def select(df: pd.DataFrame, **kwargs) -> pd.DataFrame:
    mask = pd.Series(True, index=df.index)
    for key, value in kwargs.items():
        mask &= df[key] == value
    return df[mask].sort_values("param_value")


def panel_label(ax, label: str) -> None:
    ax.text(0.04, 0.95, label, transform=ax.transAxes, fontsize=AXIS,
            va="top", ha="left")


def style(ax, xlabel: str, ylabel: str) -> None:
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel(xlabel, fontsize=AXIS)
    ax.set_ylabel(ylabel, fontsize=AXIS)
    ax.tick_params(axis="both", labelsize=TICK)
    ax.legend(loc="lower right", fontsize=LEGEND, frameon=False,
              handlelength=1.6, labelspacing=0.25, borderpad=0.1,
              prop={"family": "monospace", "size": LEGEND})


def main() -> None:
    if not DATA.exists():
        print(f"{DATA} is missing; run `python -m validation.ctmc` first.",
              file=sys.stderr)
        raise SystemExit(1)

    df = pd.read_csv(DATA)
    colors = plt.rcParams["axes.prop_cycle"].by_key()["color"]

    fig, axes = plt.subplots(
        1, 3, figsize=set_size(347.12354, fraction=1.0, ratio=0.38))
    fig.subplots_adjust(wspace=0.42)

    # (a) uniform rates: the TV is quadratic in h for every network.
    ax = axes[0]
    slopes = []
    for i, network in enumerate(("tiny", "ring6", "mammalian-cell-cycle")):
        measured = select(df, experiment="ctmc", network=network,
                          mode="uniform", stat="max")
        slopes.append(slope(measured))
        ax.plot(measured["param_value"], measured["value"], marker="o",
                markersize=2.2, linewidth=0.9, color=colors[i],
                label=NAMES[network])
    ax.text(0.05, 0.80, f"slope {min(slopes):.2f}",
            transform=ax.transAxes, fontsize=LEGEND, va="top")
    ax.set_xlim(8e-5, 0.75)
    ax.set_ylim(1e-5, 1.05)
    style(ax, r"Timescale $h$", "One-step TV")
    panel_label(ax, "(a)")

    # (b) heterogeneous rates: still quadratic, smaller prefactor on the
    # mammalian cell-cycle model.
    ax = axes[1]
    uniform = select(df, experiment="ctmc", network="mammalian-cell-cycle",
                     mode="uniform", stat="max")
    hetero = select(df, experiment="ctmc", network="mammalian-cell-cycle",
                    mode="hetero", stat="max")
    ax.plot(uniform["param_value"], uniform["value"], marker="o",
            markersize=2.2, linewidth=0.9, color=colors[0],
            label=rf"uniform ({slope(uniform):.2f})")
    ax.plot(hetero["param_value"], hetero["value"], marker="s",
            markersize=2.0, linewidth=0.9, color=colors[1],
            label=rf"heterogeneous ({slope(hetero):.2f})")
    ax.set_xlim(8e-5, 0.75)
    ax.set_ylim(1e-5, 1.05)
    style(ax, r"Timescale $h$", "One-step TV")
    panel_label(ax, "(b)")

    # (c) the O(h^2) discrepancy is dominated by the multi-event term: the CTMC
    # re-evaluates f_i between events, the raw mixed weighted applies a single 2^k leap.
    # The diagonal (stay) mass matches to second order, so it sits below the
    # O(h^2) single and multi terms.  Its tiny-h values are roundoff, so we
    # restrict the stay curve to the noise-free window.
    ax = axes[2]
    multi = select(df, experiment="ctmc", network="mammalian-cell-cycle",
                   mode="uniform", stat="mean_multi")
    single = select(df, experiment="ctmc", network="mammalian-cell-cycle",
                    mode="uniform", stat="mean_single")
    stay = select(df, experiment="ctmc", network="mammalian-cell-cycle",
                  mode="uniform", stat="mean_stay")
    stay = stay[stay["param_value"] >= 0.005]
    ax.plot(multi["param_value"], multi["value"], marker="o",
            markersize=2.2, linewidth=0.9, color=colors[0],
            label=rf"multi ({slope(multi):.2f})")
    ax.plot(single["param_value"], single["value"], marker="s",
            markersize=2.0, linewidth=0.9, color=colors[1],
            label=rf"single ({slope(single):.2f})")
    ax.plot(stay["param_value"], stay["value"], marker="^",
            markersize=2.0, linewidth=0.9, color=colors[2],
            label=rf"stay ({slope(stay, lo=0.005, hi=0.05):.2f})")
    ax.set_xlim(8e-5, 0.75)
    ax.set_ylim(1e-9, 1.05)
    style(ax, r"Timescale $h$", "Mean component TV")
    panel_label(ax, "(c)")

    FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG, bbox_inches="tight")
    fig.savefig(FIG.with_suffix(".png"), bbox_inches="tight", dpi=300)
    print(f"wrote {FIG}", file=sys.stderr)


if __name__ == "__main__":
    main()

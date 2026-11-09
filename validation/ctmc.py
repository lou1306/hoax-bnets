#!/usr/bin/env python3
"""V3: the raw (stuttering) mixed weighted kernel against the pure CTMC, by enumeration.

For every state of a small network and every time horizon ``h`` on a grid,
compute the exact one-step total-variation distance between

  * the raw (stuttering) mixed weighted kernel obtained from ``BNet.trel(..., stutter=True)``
    with per-variable firing probability ``p_i = 1 - exp(-lambda_i h)``, and
  * the pure continuous-time Markov chain with generator ``Q``,
    ``q(x -> x xor i) = lambda_i`` iff ``f_i(x) != x_i`` (changeable-only),
    else ``0``, and ``q(x, x) = -sum_i lambda_i`` over the changeable variables.

This is the constant per-variable rate convention of MaBoSS: ``set_rate``
turns ``rate_up = @logic ? rt_up : 0`` and ``rate_down = @logic ? 0 : rt_down``
into the changeable-only generator when ``rt_up = rt_down = lambda_i``.

The two kernels agree in the ``h -> 0`` limit: the ``p -> 0`` limit of the raw
kernel is the asynchronous chain, and ``exp(h Q)`` is the CTMC law after time
``h``.  The no-event (stay) mass matches to high order whenever a fired
variable becomes stable (self-loop-free rules), so the one-step TV stays
``Theta(h^2)`` and is driven by the off-diagonal discrepancy, whose real source
is that the CTMC re-evaluates ``f_i`` between events (its single-event law
depends on the destination state's exit rate) whereas the raw mixed weighted applies a
single parallel ``2**k`` leap.

Run from the repository root::

    python -m validation.ctmc

Outputs ``results/v3/data-v3.csv``.
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import numpy as np
from scipy.linalg import expm

from validation.kernels import loglog_slope, unconditional_row
from validation.nets import hetero_weights, networks

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "v3" / "data-v3.csv"

# Horizon grid for the free small parameter:
# p_i = 1 - exp(-lambda_i h) ~ lambda_i h for small h.
H_GRID = [
    0.5, 0.3, 0.2, 0.1, 0.05, 0.03, 0.02, 0.01,
    0.005, 0.003, 0.002, 0.001, 0.0005, 0.0002, 0.0001,
]

# Smallest h used when fitting the asymptotic slope.
ASYMPTOTIC = 0.01


def generator(net, lam: dict[str, float]) -> np.ndarray:
    """The changeable-only CTMC generator with constant per-variable rates."""
    n = net.n
    size = 1 << n
    q = np.zeros((size, size))
    for state in range(size):
        rate = 0.0
        for i in net.potential_changes(state):
            q[state, state ^ (1 << i)] = lam[net.names[i]]
            rate += lam[net.names[i]]
        q[state, state] = -rate
    return q


def ctmc_row(ph: np.ndarray, state: int) -> dict[int, float]:
    """The CTMC one-step law ``exp(h Q)`` as a state -> probability map."""
    return {s: ph[state, s] for s in range(ph.shape[0])}


def decomposed_tv(
        row_a: dict[int, float], row_b: dict[int, float],
        state: int) -> tuple[float, float, float, float]:
    """TV split by Hamming distance from ``state``.

    Returns ``(tv, stay, single, multi)`` where ``stay`` collects the
    ``y == state`` coincidence, ``single`` the ``|y xor state| == 1`` single
    flips, and ``multi`` everything at Hamming distance >= 2.
    """
    stay = single = multi = 0.0
    total = 0.0
    for y in set(row_a) | set(row_b):
        diff = abs(row_a.get(y, 0.0) - row_b.get(y, 0.0))
        total += diff
        distance = bin(state ^ y).count("1")
        if distance == 0:
            stay += diff
        elif distance == 1:
            single += diff
        else:
            multi += diff
    return 0.5 * total, 0.5 * stay, 0.5 * single, 0.5 * multi


def one_step_stats(
        net, ph: np.ndarray, pr: dict[str, float], state: int) -> tuple:
    """Exact one-step ``(tv, stay, single, multi)`` for one state."""
    row_a = unconditional_row(net, pr, state)
    row_b = ctmc_row(ph, state)
    return decomposed_tv(row_a, row_b, state)


def sweep_states(
        net, ph: np.ndarray, pr: dict[str, float]) -> dict[str, float]:
    """Aggregate one-step statistics over every non-fixed state."""
    max_tv = max_stay = max_single = max_multi = 0.0
    sum_tv = sum_stay = sum_single = sum_multi = 0.0
    count = 0
    for state in range(1 << net.n):
        if not net.potential_changes(state):
            continue
        count += 1
        tv, stay, single, multi = one_step_stats(net, ph, pr, state)
        max_tv = max(max_tv, tv)
        max_stay = max(max_stay, stay)
        max_single = max(max_single, single)
        max_multi = max(max_multi, multi)
        sum_tv += tv
        sum_stay += stay
        sum_single += single
        sum_multi += multi
    if count == 0:
        return {"max": 0.0, "mean": 0.0, "max_stay": 0.0, "mean_stay": 0.0,
                "max_single": 0.0, "mean_single": 0.0,
                "max_multi": 0.0, "mean_multi": 0.0}
    return {
        "max": max_tv,
        "mean": sum_tv / count,
        "max_stay": max_stay,
        "mean_stay": sum_stay / count,
        "max_single": max_single,
        "mean_single": sum_single / count,
        "max_multi": max_multi,
        "mean_multi": sum_multi / count,
    }


def row(experiment: str, network: str, mode: str, param: str,
        param_value: float, stat: str, value: float) -> dict:
    return {
        "experiment": experiment,
        "network": network,
        "mode": mode,
        "param": param,
        "param_value": param_value,
        "K": 1,
        "stat": stat,
        "value": value,
    }


def main() -> None:
    nets = networks()
    rows: list[dict] = []

    # n <= 10 only: the CTMC reference needs the dense exp(h Q), which is
    # intractable for the 2^12 state space of tournier-apoptosis.
    for name in ("tiny", "ring6", "toggle", "mammalian-cell-cycle"):
        net = nets[name]

        for mode, lam in (("uniform", {v: 1.0 for v in net.names}),
                          ("hetero", hetero_weights(net))):
            q = generator(net, lam)
            for h in H_GRID:
                ph = expm(h * q)
                pr = {v: 1.0 - math.exp(-lam[v] * h) for v in net.names}
                stats = sweep_states(net, ph, pr)
                for stat in ("max", "mean", "max_stay", "mean_stay",
                             "max_single", "mean_single",
                             "max_multi", "mean_multi"):
                    rows.append(row("ctmc", name, mode, "h", h, stat,
                                    stats[stat]))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "experiment", "network", "mode", "param", "param_value", "K",
            "stat", "value"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT}", file=sys.stderr)

    # --- headline slopes ---------------------------------------------------
    def slope(network: str, mode: str, stat: str) -> float:
        points = [(r["param_value"], r["value"]) for r in rows
                  if r["experiment"] == "ctmc"
                  and r["network"] == network
                  and r["mode"] == mode
                  and r["stat"] == stat
                  and r["param_value"] <= ASYMPTOTIC]
        return loglog_slope(*(zip(*points)))

    for name in ("mammalian-cell-cycle", "ring6"):
        for mode in ("uniform", "hetero"):
            print(f"{name} {mode} slope (max): "
                  f"{slope(name, mode, 'max'):.3f}", file=sys.stderr)


if __name__ == "__main__":
    main()

"""Exact kernels and total-variation distances for mixed weighted validation.

Everything here is exact: no sampling is involved.  ``conditional_row``
turns ``BNet.trel(..., stutter=False)`` into a state -> probability map,
``async_row`` builds the single-flip asynchronous kernel, and ``tv`` is the
total-variation distance ``1/2 * sum_y |P(y) - Q(y)|``.

The one-step statistics also have a closed form.  With ``K_i`` the
probability that exactly variable ``i`` fires and ``A_i = w_i / sum_U w``
the asynchronous target,

    TV = 1/2 * (multi_flip_mass + singleton_spread)

where ``multi_flip_mass = 1 - sum_i K_i`` and
``singleton_spread = sum_i |K_i - A_i|``.  ``one_step_stats`` evaluates
that form in O(|U|); ``one_step_stats_enum`` recomputes it by enumerating
all non-empty firing subsets through ``trel`` and is used to check it.
"""

from __future__ import annotations

import math
from typing import Iterable, Mapping

from hoax.bnet import BNet

State = int
Dist = dict[State, float]


def distribution(cumulative: Iterable) -> Dist:
    """Turn ``BNet.trel`` cumulative entries into a state -> probability map."""
    dist: Dist = {}
    previous = 0.0
    for cum, (_, _, nxt) in cumulative:
        mass = cum - previous
        if mass > 0.0:
            dist[nxt] = dist.get(nxt, 0.0) + mass
        previous = cum
    return dist


def conditional_row(net: BNet, pr: Mapping[str, float], state: State) -> Dist:
    """Stutter-free mixed weighted row; a fixed point is absorbing."""
    return distribution(net.trel(state, pr, stutter=False)) or {state: 1.0}


def unconditional_row(net: BNet, pr: Mapping[str, float], state: State) -> Dist:
    """Raw (stuttering) mixed weighted row, used by the V3 CTMC comparison."""
    return distribution(net.trel(state, pr, stutter=True))


def async_row(net: BNet, weights: Mapping[str, float], state: State) -> Dist:
    """Single flip of one unstable variable, weighted by ``weights``."""
    changes = net.potential_changes(state)
    if not changes:
        return {state: 1.0}
    names = [net.names[i] for i in changes]
    total = sum(weights[name] for name in names)
    if total <= 0.0:
        raise ValueError(f"non-positive async weights in state {state}")
    dist: Dist = {}
    for i, name in zip(changes, names):
        nxt = state ^ (1 << i)
        dist[nxt] = dist.get(nxt, 0.0) + weights[name] / total
    return dist


def tv(p: Mapping[State, float], q: Mapping[State, float]) -> float:
    """Total variation distance between two distributions on the same states."""
    return 0.5 * sum(
        abs(p.get(state, 0.0) - q.get(state, 0.0))
        for state in p.keys() | q.keys())


def one_step_stats(
        net: BNet, pr: Mapping[str, float], weights: Mapping[str, float],
        state: State) -> tuple[float, float, float]:
    """Exact one-step ``(tv, multi_flip_mass, singleton_spread)``.

    A fixed point contributes zeros: the conditional kernel is undefined
    there, but both chains are absorbing.
    """
    changes = net.potential_changes(state)
    if not changes:
        return 0.0, 0.0, 0.0
    ps = [pr[net.names[i]] for i in changes]
    if len(ps) == 1:
        # A singleton selection is deterministic: both kernels flip the same
        # variable with probability one.
        return 0.0, 0.0, 0.0
    qs = [1.0 - p for p in ps]
    k = len(ps)
    prefix = [1.0] * (k + 1)
    for i, q in enumerate(qs):
        prefix[i + 1] = prefix[i] * q
    suffix = [1.0] * (k + 1)
    for i in range(k - 1, -1, -1):
        suffix[i] = suffix[i + 1] * qs[i]
    total = 1.0 - prefix[k]
    if total <= 0.0:
        raise ValueError(f"no variable can fire in state {state}")
    singleton = [ps[i] * prefix[i] * suffix[i + 1] / total for i in range(k)]
    ws = [weights[net.names[i]] for i in changes]
    wsum = sum(ws)
    if wsum <= 0.0:
        raise ValueError(f"non-positive async weights in state {state}")
    multi = 1.0 - sum(singleton)
    spread = sum(abs(s - w / wsum) for s, w in zip(singleton, ws))
    return 0.5 * (multi + spread), multi, spread


def one_step_stats_enum(
        net: BNet, pr: Mapping[str, float], weights: Mapping[str, float],
        state: State) -> tuple[float, float, float]:
    """Same as :func:`one_step_stats`, by enumerating all firing subsets."""
    changes = net.potential_changes(state)
    if not changes:
        return 0.0, 0.0, 0.0
    names = [net.names[i] for i in changes]
    wsum = sum(weights[name] for name in names)
    if wsum <= 0.0:
        raise ValueError(f"non-positive async weights in state {state}")
    dist = conditional_row(net, pr, state)
    singleton = {state ^ (1 << i): dist.get(state ^ (1 << i), 0.0)
                 for i in changes}
    multi = 1.0 - sum(singleton.values())
    spread = sum(abs(singleton[state ^ (1 << i)] - weights[net.names[i]] / wsum)
                 for i in changes)
    return 0.5 * (multi + spread), multi, spread


def leading_tv(
        net: BNet, pr: Mapping[str, float], state: State) -> float:
    """Leading term ``e2 / sum(p)`` of the one-step TV as ``p -> 0``."""
    changes = net.potential_changes(state)
    if not changes:
        return 0.0
    ps = [pr[net.names[i]] for i in changes]
    total = sum(ps)
    e2 = sum(ps[i] * ps[j]
             for i in range(len(ps)) for j in range(i + 1, len(ps)))
    return e2 / total if total > 0.0 else 0.0


def sweep_states(
        net: BNet, pr: Mapping[str, float],
        weights: Mapping[str, float]) -> dict[str, float]:
    """Aggregate one-step statistics over every non-fixed state.

    Fixed points are absorbing in the stutter-free chain, so their
    conditional kernel is undefined; they are left out of the mean rather
    than counted as zeros.
    """
    max_tv = 0.0
    sum_tv = 0.0
    max_lead = 0.0
    sum_lead = 0.0
    count = 0
    for state in range(1 << net.n):
        if not net.potential_changes(state):
            continue
        count += 1
        value, _, _ = one_step_stats(net, pr, weights, state)
        lead = leading_tv(net, pr, state)
        max_tv = max(max_tv, value)
        sum_tv += value
        max_lead = max(max_lead, lead)
        sum_lead += lead
    if count == 0:
        return {"max": 0.0, "mean": 0.0,
                "leading_max": 0.0, "leading_mean": 0.0}
    return {
        "max": max_tv,
        "mean": sum_tv / count,
        "leading_max": max_lead,
        "leading_mean": sum_lead / count,
    }


def step(dist: Mapping[State, float], row) -> Dist:
    """One sparse vector-matrix multiplication."""
    out: Dist = {}
    for state, mass in dist.items():
        if mass == 0.0:
            continue
        for nxt, probability in row(state).items():
            out[nxt] = out.get(nxt, 0.0) + mass * probability
    return out


def k_step_tv(
        net: BNet, pr: Mapping[str, float], weights: Mapping[str, float],
        k: int, initial: State | None = None) -> float:
    """TV between the ``k``-step laws, from ``initial`` or a uniform start."""
    if initial is None:
        start: Dist = {state: 1.0 / (1 << net.n) for state in range(1 << net.n)}
    else:
        start = {initial: 1.0}

    pcache: dict[State, Dist] = {}
    acache: dict[State, Dist] = {}

    def prow(state: State) -> Dist:
        if state not in pcache:
            pcache[state] = conditional_row(net, pr, state)
        return pcache[state]

    def arow(state: State) -> Dist:
        if state not in acache:
            acache[state] = async_row(net, weights, state)
        return acache[state]

    pdist = dict(start)
    adist = dict(start)
    for _ in range(k):
        pdist = step(pdist, prow)
        adist = step(adist, arow)
    return tv(pdist, adist)


def loglog_slope(xs: Iterable[float], ys: Iterable[float]) -> float:
    """Least-squares slope of ``log y`` against ``log x``."""
    xs = list(xs)
    ys = list(ys)
    lx = [math.log(x) for x in xs]
    ly = [math.log(y) for y in ys]
    n = len(xs)
    mean_x = sum(lx) / n
    mean_y = sum(ly) / n
    var = sum((x - mean_x) ** 2 for x in lx)
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(lx, ly))
    return cov / var

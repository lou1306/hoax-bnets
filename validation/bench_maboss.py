#!/usr/bin/env python3
"""3-tool CTMC: wall-clock cost of mixed weighted vs MaBoSS and ASSA-PBN.

The mixed weighted kernel and the MaBoSS-convention CTMC use the same
monitored quantity ``P(occupy subspace | t)``.  This script asks the
*performance* question: what is the wall-clock cost per unit of work?

Three objects are compared, all realising the same stuttering law from the same
state:

* **mixed weighted** -- the on-the-fly sampler with the
  no-event shortcut, using ``SamplingMode.STUTTERING`` and
  ``p_i = 1 - exp(-lambda_i h)``.  Each *step* is one parallel leap over the
  horizon ``h``; it may fire a subset of the unstable variables (a multi-flip
  "parallel event"), or none (a stutter self-loop).  Time advances by exactly
  ``h`` per step, so ``k = t / h`` steps reach time ``t``.  A step is therefore
  the natural work unit here, and the *effective* work per step is measured in
  variable flips (the Hamming distance between consecutive states).

* **MaBoSS** -- the native continuous-time simulator that realises the same
  CTMC as a genuine single-event process: each *event* flips exactly one
  variable and advances time by an exponentially distributed amount.  MaBoSS
  batches ``sample_count`` trajectories and reports their occupancy at a fixed
  time; it does not expose a per-trajectory event count, so the number of
  events used to normalise its wall-clock is the exact CTMC expected number of
  jumps ``E[#events] = int_0^t E[exit_rate(X_s)] ds`` (computed here from
  ``exp(s Q)``, the same object used in :mod:`validation.ctmc`).

* **ASSA-PBN** -- a native Java probabilistic-Boolean-network simulator.  The
  weighted ``.pbn`` is written on the fly with the *same* stuttering law as
  the mixed weighted sampler: each gene ``v`` gets predictor functions
  ``p_v : f_v`` (selection
  probability ``p_v = 1 - exp(-lambda_v h)``) and ``1 - p_v : v`` (hold its
  current value), under ``type=synchronous`` updates.  ASSA's ``-sim`` mode
  exports a single trajectory; each run is paired with a zero-step run, whose
  time is subtracted as the JVM/model-load startup.

**No monitoring in the timed region.**  The mixed weighted sampler never tests the
monitored subspace while its timer is running: final states are recorded
during the run and the membership test is applied after the timer stops.
The per-unit calibration disables monitoring entirely.  MaBoSS's occupancy
post-processing is likewise outside its timed ``sim.run()``/output region.

**Shared write protocol.**  The wall-timing harness discards every walker's
stdout, so each tool emits one state per step with no consumer.  This script
mirrors that: ``mixed_weighted_runs`` writes ``format_state`` per step to ``/dev/null``
exactly as ``hoaxbn`` does, ASSA's ``-sim`` trajectory is sunk to ``/dev/null``,
and MaBoSS writes its per-tick ``probtraj``/``fp``/``run`` output tables to
``/dev/null``.  The two trajectory exporters (mixed weighted, ASSA) pay a
per-event export; MaBoSS pays a coarser per-tick export (its in-process
C-extension exposes no per-event trajectory -- ``display_traj`` is a no-op
there).  That export dominates the mixed weighted/ASSA per-step cost (a do-nothing
network of the same width costs nearly the same per step), so their per-event
figures are close; MaBoSS's output is a genuine but smaller (~20% of a run)
add-on.

**Shared start.**  ASSA's ``-sim`` CLI always starts from a *random* state and
cannot be told a start state.  We therefore run ASSA first, read the sampled
initial state ``s0`` from its trajectory, and hand ``s0`` to the mixed weighted
sampler and MaBoSS, so every tool starts from the same state.  ``s0`` is recorded in
the output (``start_s0``) for auditability; because ASSA is unseeded it changes
from run to run (the per-unit-cost ratios are robust to the start, but the
exact occupancy values are not byte-reproducible).  ASSA's CLI cannot produce
*N* trajectories from a fixed start, so it is a per-unit-cost and law-parity
comparator only.

Output columns.

``submitted/lazy-timing-all.csv`` -- one row per timing observation:

| column | meaning |
| --- | --- |
| ``network`` | benchmark name |
| ``tool`` | ``mixed-weighted``, ``assa`` or ``maboss`` |
| ``run`` | observation index within the network/tool |
| ``seed`` | HOAX per-trajectory seed or MaBoSS batch seed; blank for unseeded ASSA |
| ``n_trajectories`` | trajectories in this observation |
| ``start_s0`` | start state for this observation |
| ``total_s`` | measured wall-clock |
| ``startup_s`` | ASSA only: paired zero-step invocation time |
| ``adjusted_s`` | ``total_s - startup_s`` |
| ``events`` | variable flips/CTMC jumps in this observation |
| ``events_per_traj`` | ``events / n_trajectories`` |
| ``per_event_s`` | ``adjusted_s / events`` |
| ``status`` | ``ok`` |

ASSA contributes 200 rows per network (one per zero-step/step pair),
mixed-weighted contributes 200 rows per network (one per trajectory), and
MaBoSS contributes one row per network because its native API times a batch
of 200 trajectories at once.  MaBoSS's event count is the exact CTMC expected
number of jumps, scaled by the batch size.

``submitted/lazy-timing-summary.csv`` -- aggregated to one row per (network, tool):

| column | meaning |
| --- | --- |
| ``network`` | benchmark name |
| ``tool`` | ``mixed-weighted``, ``assa`` or ``maboss`` |
| ``N`` | total trajectories across the aggregated observations |
| ``start_s0`` | start state of the first observation |
| ``total_s`` | sum of ``total_s`` over observations |
| ``startup_s`` | sum of ``startup_s`` over observations |
| ``adjusted_s`` | ``total_s - startup_s`` |
| ``events`` | sum of measured/expected event counts |
| ``events_per_traj`` | ``events / N`` |
| ``per_event_s`` | ``adjusted_s / events`` |

Run from the repository root::

    python -m validation.bench_maboss

To recompute the aggregate from an existing raw file without rerunning::

    python -m validation.bench_maboss --aggregate-only
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import expm

import maboss

from hoax.bnet import And, Const, Not, Or, Var
from hoax.bnet_acceptance import Pattern
from hoax.bnet_runner import (
    BnetRunner, RandomDriver, SamplingMode, format_state)
from hoax.util import PRG_SEED, PRG_UNIFORM

from validation.ctmc import generator
from validation.nets import benchmark_networks, model_path

ROOT = Path(__file__).resolve().parents[1]
OUT_SUMMARY = ROOT / "submitted" / "lazy-timing-summary.csv"
OUT_RAW = ROOT / "submitted" / "lazy-timing-all.csv"

RAW_FIELDS = [
    "network",
    "tool",
    "run",
    "seed",
    "n_trajectories",
    "start_s0",
    "total_s",
    "startup_s",
    "adjusted_s",
    "events",
    "events_per_traj",
    "per_event_s",
    "status",
]

SUMMARY_FIELDS = [
    "network",
    "tool",
    "N",
    "start_s0",
    "total_s",
    "startup_s",
    "adjusted_s",
    "events",
    "events_per_traj",
    "per_event_s",
]

# Benchmark networks, small to large.  The exact CTMC normaliser is only
# available up to ``EXACT_MAX_N``; larger networks use a Monte-Carlo event
# count and generic one-variable subspaces.
BENCH_NETWORKS = [
    "mammalian-cell-cycle",
    "budding-yeast-cell-cycle",
    "pancreatic-cancer-reduced",
    "merge-hematopoiesis",
    "tournier-apoptosis",
    "immune-system",
    "epithelial",
    "breast-cancer-mdamb231",
    "breast-cancer-bt549",
]
EXACT_MAX_N = 12

# ASSA's JVM startup dominates at t=3.0; t=60.0 (600 steps) leaves a
# comfortable margin above the startup-adjusted noise floor.
BENCH_T = 60.0
BENCH_H = 0.1
BENCH_K = round(BENCH_T / BENCH_H)

# Exact integration used to get E[#events] (CTMC expected jump count).
INTEG_STEPS = 60

# Calibration batch sizes (per-trajectory/step/event cost).  MaBoSS batches
# ``sample_count`` trajectories in one call; the mixed weighted batch loops trajectories.
MIXED_WEIGHTED_CALIB_N = 200
MABOSS_CALIB_N = 200
SEED_BASE = 20261029

# ASSA-PBN ``-sim`` calibration.  Each ASSA trajectory is paired with a
# zero-step invocation; the zero-step time is the JVM/model-load startup that
# is subtracted from the timed run.
ASSA_JARS = sorted(
    (ROOT / "boolnet_random_walk" / "boolnet_random_walk" / "jars" / "assa")
    .glob("*.jar"))

# Fallback start state per network.  When ASSA is available, its first
# sampled state is used instead so Hbs and MaBoSS share that start.
STARTS = {
    "mammalian-cell-cycle": "0100100101",
    "tournier-apoptosis": "000000000001",
}

LAM = 1.0

# The MaBoSS model files, as used by :mod:`validation.nets`.
MODEL_PATHS = {name: model_path(name) for name in BENCH_NETWORKS}

# Some ``.bnet`` files use free inputs on the right-hand side without
# defining them.  MaBoSS rejects an undefined used node, so ``_patched_bnet``
# materialises each such input as a self-loop (a constant node holding its
# value), exactly as hoax's parser already does.


def sorted_order(net) -> tuple[str, ...]:
    return tuple(sorted(net.names))


def start_state(net, order, pattern) -> int:
    return next(s for s in range(1 << net.n)
                if Pattern.from_text(pattern, order, net.index).matches(s))


def fallback_start(net, seed: int = SEED_BASE) -> int:
    """A deterministic non-fixed start state for networks without a table."""
    rng = random.Random(seed)
    for _ in range(1000):
        state = rng.getrandbits(net.n)
        if net.potential_changes(state):
            return state
    return 0


def lam_and_pr(net) -> tuple[dict[str, float], dict[str, float]]:
    lam = {v: LAM for v in net.names}
    pr = {v: 1.0 - math.exp(-lam[v] * BENCH_H) for v in net.names}
    return lam, pr


# ---------------------------------------------------------------------------
# mixed weighted (stuttering kernel) sampler
# ---------------------------------------------------------------------------

class MixedWeightedWalker:
    """Optimised mixed weighted walker with an O(k) (post-setup) no-event shortcut.

    ``BnetRunner(mode=STUTTERING)`` draws one uniform and *always* runs the O(k)
    inverse-CDF descent over every changeable variable, even when the outcome is
    the all-stutter (no-fire) leaf.  Here the no-event mass

        exp(-a(x)h) = PROD_{v changeable} (1 - p_v),   p_v = 1 - exp(-lambda_v h),

    is computed as a plain product and tested with a single fastrand draw; on a
    stutter the walker returns the unchanged state without any O(k) descent or
    assembly.  Only the (minority) event branch runs the conditional descent,
    via :meth:`hoax.bnet.BNet.sample` with ``stutter=False`` -- which is exactly
    the "conditioned on at least one variable firing" law.  Because

        P(no fire) = exp(-a(x)h),   P(S fire) = (1 - exp(-a(x)h)) * P(S | fire),

    the distribution is identical to the canonical mixed weighted law; the
    shortcut only removes the work spent discovering a stutter.
    """

    def __init__(self, net, pr):
        # ``BnetRunner.potential_changes`` is an LRU/incremental cache; the raw
        # ``BNet.potential_changes`` rescans the whole network every call.  We
        # borrow the runner's cached changeable set so the shortcut does not pay the
        # same O(n) fresh scan the canonical step avoids.
        self.runner = BnetRunner(net, RandomDriver(list(net.names)),
                                 mode=SamplingMode.STUTTERING, weights=pr)
        self.net = net
        self.pr = pr
        self.state = 0

    def init(self, state):
        self.state = state

    def step(self):
        net = self.net
        pr = self.pr
        changes = self.runner.potential_changes(self.state)
        if not changes:
            return self.state                      # steady state: always stutters
        prod = 1.0
        names = net.names
        for v in changes:                          # no-event mass = exp(-a(x)h)
            prod *= 1.0 - pr[names[v]]
        if PRG_UNIFORM() < prod:                   # no-fire leaf: O(k) product only
            return self.state
        r = PRG_UNIFORM()                          # event: condition on a fire
        _, _, nxt = net.sample(self.state, pr, r, changes, stutter=False)
        self.state = nxt
        return nxt


def mixed_weighted_runs(network: str, net, pr, start, k, n, seed):
    """Run ``n`` mixed weighted trajectories and return per-trajectory rows.

    The walker is :class:`MixedWeightedWalker`.  Each trajectory is seeded
    independently with ``seed + run`` via :func:`hoax.util.PRG_SEED` and is
    timed separately; the aggregate sums those timings and event counts.
    """
    walker = MixedWeightedWalker(net, pr)
    # Same per-step export-to-/dev/null as the other walkers.
    sink = open(os.devnull, "w")
    raw_rows: list[dict] = []
    try:
        for run in range(1, n + 1):
            PRG_SEED(seed + run)
            walker.init(state=start)
            prev = start
            cur = start
            events = 0
            t0 = time.perf_counter()
            for _ in range(k):
                sink.write(format_state(net, cur) + "\n")
                cur = walker.step()
                events += (prev ^ cur).bit_count()
                prev = cur
            elapsed = time.perf_counter() - t0
            raw_rows.append({
                "network": network,
                "tool": "mixed-weighted",
                "run": run,
                "seed": seed + run,
                "n_trajectories": 1,
                "start_s0": start,
                "total_s": elapsed,
                "startup_s": 0.0,
                "adjusted_s": elapsed,
                "events": events,
                "events_per_traj": events,
                "per_event_s": (
                    elapsed / events if events > 0 else float("nan")),
                "status": "ok",
            })
    finally:
        sink.close()
    return raw_rows


# ---------------------------------------------------------------------------
# MaBoSS sampler
# ---------------------------------------------------------------------------

def _bnet_targets(text: str) -> set[str]:
    """Names defined on the left-hand side of a ``.bnet`` file."""
    targets = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or "," not in line:
            continue
        target, expression = line.split(",", 1)
        if (target.strip().lower() == "targets"
                and expression.strip().lower() == "factors"):
            continue
        targets.add(target.strip())
    return targets


def _patched_bnet(net_name: str, net=None) -> Path:
    """Return a MaBoSS-readable ``.bnet``, adding self-loops for free inputs."""
    src = MODEL_PATHS[net_name]
    text = src.read_text()
    targets = _bnet_targets(text)
    missing = [name for name in (net.names if net is not None else [])
               if name not in targets]
    if not missing:
        return src
    text = text.rstrip("\n") + "\n" + "\n".join(
        f"{name}, {name}" for name in missing) + "\n"
    fd, path = tempfile.mkstemp(prefix=f"{net_name}-", suffix=".bnet")
    with open(fd, "w") as handle:
        handle.write(text)
    return Path(path)


def load_maboss(net_name: str, net=None):
    """Return ``(sim, cs, path)`` for the cmaboss native backend."""
    bnet = _patched_bnet(net_name, net)
    sim = maboss.loadBNet(str(bnet), cmaboss=True)
    cs = sim.cmaboss_sim
    return sim, cs, bnet


def set_istate(cs, order, pattern) -> None:
    for name, value in zip(order, pattern):
        cs.network.set_istate(name, int(value))


def maboss_occ(sim, cs, net, order, space, n, seed):
    """Run ``n`` MaBoSS trajectories to time ``t``; return ``(p_hat, wallclock_s)``.

    The native backend records occupancy at the last tick strictly before
    ``max_time``, so ``max_time = t + time_tick`` puts a tick exactly at ``t``.

    The timed region also writes MaBoSS's own output tables (run summary,
    per-tick probability trajectory, fixed points) to ``/dev/null``.  This is
    the same sink the harness applies to the other tools; ``display_traj`` is a
    no-op in the in-process C-extension (it exposes no trajectory accessor), so
    the per-tick ``probtraj`` is the output MaBoSS actually produces.  It is
    coarser than the per-event export of ASSA/hoaxbn but is a genuine cost
    (~20% of a run at ``BENCH_H``).
    """
    cs.update_parameters(
        time_tick=BENCH_H,
        max_time=BENCH_T + BENCH_H,
        sample_count=n,
        thread_count=1,
        seed_pseudorandom=seed,
    )
    t0 = time.perf_counter()
    result = sim.run()
    cr = result.cmaboss_result
    cr.display_run(os.devnull)
    cr.display_probtraj(os.devnull)
    cr.display_fp(os.devnull)
    elapsed = time.perf_counter() - t0
    last = cr.get_last_probtraj()
    times = np.asarray(last[1])
    columns = list(last[2])
    data = np.atleast_2d(last[0])
    df = pd.DataFrame(data, index=times, columns=columns)
    # The last tick is exactly t.
    t_index = np.argmin(np.abs(np.asarray(df.index, dtype=float) - BENCH_T))
    row = df.iloc[t_index]
    occ = 0.0
    for col in row.index:
        on = {tok.strip() for tok in str(col).split(" -- ") if tok.strip()}
        if on == {"<nil>"} or not on:
            on = set()
        state = net.state_from_values({name: (name in on) for name in net.names})
        if space is not None and space.matches(state):
            occ += float(row[col])
    # Guard against tiny negative round-off in the summed probabilities.
    return min(max(occ, 0.0), 1.0), elapsed


def maboss_run(network: str, sim, cs, net, order, start, expected_events,
               batch_n=MABOSS_CALIB_N) -> dict:
    """Run one MaBoSS batch and return its raw observation row."""
    _, wall = maboss_occ(sim, cs, net, order, None, batch_n,
                         SEED_BASE)
    events = expected_events * batch_n
    return {
        "network": network,
        "tool": "maboss",
        "run": 1,
        "seed": SEED_BASE,
        "n_trajectories": batch_n,
        "start_s0": start,
        "total_s": wall,
        "startup_s": 0.0,
        "adjusted_s": wall,
        "events": events,
        "events_per_traj": expected_events,
        "per_event_s": wall / events if events > 0 else float("nan"),
        "status": "ok",
    }


# ---------------------------------------------------------------------------
# ASSA-PBN native simulator
# ---------------------------------------------------------------------------
#
# ASSA's ``-sim <pbn> <out> <bound>`` mode exports a single synchronous
# trajectory (a random initial state, then ``bound`` steps).  We write the
# weighted ``.pbn`` ourselves so that each gene realises the mixed weighted stuttering
# law (``p_v : f_v`` and ``1 - p_v : v``), then use the first sampled state as
# the shared start for every tool.


def _assa_available() -> bool:
    return shutil.which("java") is not None and bool(ASSA_JARS)


def _assa_expr(expr) -> str:
    """Render a hoax Boolean expression in ASSA-PBN's ``.pbn`` syntax."""
    if isinstance(expr, Var):
        return f"({expr.name})"
    if isinstance(expr, Const):
        return "TRUE" if expr.value else "FALSE"
    if isinstance(expr, Not):
        return f"(!{_assa_expr(expr.arg)})"
    if isinstance(expr, And):
        return "(" + "&".join(_assa_expr(a) for a in expr.args) + ")"
    if isinstance(expr, Or):
        return "(" + "|".join(_assa_expr(a) for a in expr.args) + ")"
    raise TypeError(f"unsupported expression {expr!r}")


def write_assa_pbn(net, order, pr) -> Path:
    """Write the weighted (stuttering-law) ``.pbn`` for ASSA-PBN.

    Each gene ``v`` selects its target ``f_v`` with probability ``p_v`` and
    otherwise holds its current value -- exactly the mixed weighted stuttering kernel
    (``p_v = 1 - exp(-lambda_v h)``).  ``order`` fixes ``nodeNames`` and hence
    the trajectory columns.
    """
    lines = ["type=synchronous", f"n={net.n}", "perturbation=0", "nodeNames"]
    lines.extend(order)
    lines.append("endNodeNames")
    for name in order:
        expr = net.update[net.index[name]]
        lines.append(f"node {name}")
        lines.append(f"{pr[name]!r} :    {_assa_expr(expr)}")
        lines.append(f"{1.0 - pr[name]!r} :   {name}")
        lines.append("endNode")
    fd, path = tempfile.mkstemp(prefix="assa-", suffix=".pbn")
    with open(fd, "w") as handle:
        handle.write("\n".join(lines) + "\n")
    return Path(path)


def _run_assa(pbn: Path, bound: int, out: Path, timeout: float = 600.0) -> float:
    """Run ASSA ``-sim`` for ``bound`` steps; return the wall-clock seconds."""
    cmd = ["java", "-classpath", ":".join(str(j) for j in ASSA_JARS),
           "userInterface/Assa", "-sim", str(pbn), str(out), str(bound)]
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE, text=True, timeout=timeout)
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"ASSA -sim failed: {proc.stderr.strip()[-2000:]}")
    return elapsed


def _read_assa_traj(path: Path, n_genes: int) -> list[list[int]]:
    """Parse an ASSA trajectory into bit rows (bits in ``nodeNames`` order)."""
    rows: list[list[int]] = []
    with path.open() as handle:
        next(handle)                     # header: gene names + step
        for line in handle:
            fields = line.rstrip("\n").split("\t")
            if len(fields) < n_genes:
                continue
            bits = [int(x) for x in fields[:n_genes] if x.strip() != ""]
            if len(bits) == n_genes:
                rows.append(bits)
    return rows


def _assa_state(net, order, bits) -> int:
    state = 0
    for gene, bit in zip(order, bits):
        if bit:
            state |= 1 << net.index[gene]
    return state


def assa_runs_fixed(network: str, pbn: Path, net, order,
                    n: int = MIXED_WEIGHTED_CALIB_N,
                    k: int = BENCH_K) -> tuple[list[dict], int | None]:
    """Time ``n`` ASSA trajectory/startup pairs and return per-pair rows.

    For every trajectory we also run the same ``.pbn`` with zero steps.  The
    difference is the simulation time; the pair subtracts the per-invocation
    JVM and model-load startup without assuming it is constant across runs.
    """
    raw_rows: list[dict] = []
    first_start = None
    for run in range(1, n + 1):
        fd, name = tempfile.mkstemp(prefix="assa-pair-", suffix=".txt")
        os.close(fd)
        path = Path(name)
        try:
            startup = _run_assa(pbn, 0, path)
            total = _run_assa(pbn, k, path)
            rows = _read_assa_traj(path, net.n)
        finally:
            path.unlink(missing_ok=True)
        if not rows:
            raise RuntimeError("ASSA produced an empty trajectory")
        start = _assa_state(net, order, rows[0])
        if first_start is None:
            first_start = start
        events = sum(
            sum(a != b for a, b in zip(prev, cur))
            for prev, cur in zip(rows, rows[1:]))
        adjusted = total - startup
        raw_rows.append({
            "network": network,
            "tool": "assa",
            "run": run,
            "seed": "",
            "n_trajectories": 1,
            "start_s0": start,
            "total_s": total,
            "startup_s": startup,
            "adjusted_s": adjusted,
            "events": events,
            "events_per_traj": events,
            "per_event_s": (
                adjusted / events if events > 0 else float("nan")),
            "status": "ok",
        })

    return raw_rows, first_start


def state_pattern(net, order, state) -> str:
    """The bit string of ``state`` in ``order`` (for MaBoSS's ``set_istate``)."""
    return "".join(str((state >> net.index[name]) & 1) for name in order)


# ---------------------------------------------------------------------------
# Exact CTMC expected number of events: E[#jumps] = int_0^t E[exit_rate(X_s)] ds
# ---------------------------------------------------------------------------

def expected_events(net, lam, start, t) -> float:
    q = generator(net, lam)
    size = 1 << net.n
    exit_rate = -np.diag(q)                     # a(x) = sum of changeable rates
    dt = t / INTEG_STEPS
    step_law = expm(dt * q)                     # exact law after one dt
    dist = np.zeros(size)
    dist[start] = 1.0
    integral = 0.0
    for _ in range(INTEG_STEPS):
        integral += float(dist @ exit_rate)
        dist = dist @ step_law
    # Trapezoid: weight the right endpoint half.
    integral += 0.5 * float(dist @ exit_rate)
    return integral * dt


def expected_events_mc(net, lam, start, t, trajectories=200) -> float:
    """Monte-Carlo estimate of the CTMC expected event count.

    Used for networks whose state space is too large for the exact ``expm``
    normaliser.  Each trajectory is a Gillespie walk with the same per-node
    rates ``lam``; the returned value is the mean number of jumps before ``t``.
    """
    rng = random.Random(SEED_BASE)
    total = 0
    for _ in range(trajectories):
        state = start
        left = t
        events = 0
        while True:
            changes = net.potential_changes(state)
            if not changes:
                break
            rates = [lam[net.names[i]] for i in changes]
            rate = sum(rates)
            if rate <= 0:
                break
            dt = rng.expovariate(rate)
            if dt > left:
                break
            left -= dt
            r = rng.random() * rate
            acc = 0.0
            for i, w in zip(changes, rates):
                acc += w
                if r <= acc:
                    state ^= 1 << i
                    break
            events += 1
        total += events
    return total / trajectories


def event_trajectories(net) -> int:
    if net.n <= 20:
        return 2000
    if net.n <= 60:
        return 500
    return 100


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def aggregate_rows(raw_rows: list[dict]) -> list[dict]:
    """Aggregate per-observation rows into one row per (network, tool)."""
    groups: dict[tuple[str, str], dict] = {}
    for row in raw_rows:
        if row.get("status") != "ok":
            continue
        key = (str(row["network"]), str(row["tool"]))
        acc = groups.setdefault(key, {
            "network": key[0],
            "tool": key[1],
            "N": 0,
            "start_s0": row["start_s0"],
            "total_s": 0.0,
            "startup_s": 0.0,
            "adjusted_s": 0.0,
            "events": 0.0,
        })
        acc["N"] += int(row["n_trajectories"])
        acc["total_s"] += float(row["total_s"])
        acc["startup_s"] += float(row["startup_s"])
        acc["adjusted_s"] += float(row["adjusted_s"])
        acc["events"] += float(row["events"])

    summary = []
    for acc in groups.values():
        events = acc["events"]
        summary.append({
            **acc,
            "events_per_traj": events / acc["N"] if acc["N"] else float("nan"),
            "per_event_s": (
                acc["adjusted_s"] / events
                if events > 0 else float("nan")),
        })
    return summary


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        description="3-tool CTMC performance benchmark.")
    parser.add_argument(
        "--networks", nargs="+", choices=BENCH_NETWORKS,
        default=BENCH_NETWORKS, help="Networks to benchmark.")
    parser.add_argument(
        "--out-raw", type=Path, default=OUT_RAW,
        help="Per-observation CSV.")
    parser.add_argument(
        "--out-summary", type=Path, default=OUT_SUMMARY,
        help="Aggregated timing summary CSV.")
    parser.add_argument(
        "--aggregate-only", action="store_true",
        help="Recompute --out-summary from --out-raw without benchmarking.")
    args = parser.parse_args(argv)

    if args.aggregate_only:
        with args.out_raw.open(newline="") as handle:
            raw_rows = list(csv.DictReader(handle))
        summary_rows = aggregate_rows(raw_rows)
        write_csv(args.out_summary, SUMMARY_FIELDS, summary_rows)
        print(
            f"wrote {len(summary_rows)} aggregate rows to {args.out_summary} "
            f"from {len(raw_rows)} raw rows in {args.out_raw}",
            file=sys.stderr)
        return

    n_trajectories = 200
    nets = benchmark_networks()
    assa = _assa_available()
    if not assa:
        print("ASSA-PBN unavailable (java or jars missing); "
              "skipping ASSA", file=sys.stderr)

    raw_rows: list[dict] = []
    for name in args.networks:
        net = nets[name]
        order = sorted_order(net)
        lam, pr = lam_and_pr(net)
        start = (start_state(net, order, STARTS[name])
                 if name in STARTS else fallback_start(net))

        if assa:
            pbn: Path | None = None
            try:
                pbn = write_assa_pbn(net, order, pr)
                assa_rows, assa_start = assa_runs_fixed(
                    name, pbn, net, order, n=n_trajectories)
                if assa_start is not None:
                    start = assa_start
                raw_rows.extend(assa_rows)
            except Exception as exc:
                print(f"ASSA skipped [{name}]: {exc}", file=sys.stderr)
            finally:
                if pbn is not None:
                    pbn.unlink(missing_ok=True)

        raw_rows.extend(mixed_weighted_runs(
            name, net, pr, start, BENCH_K, n_trajectories, SEED_BASE))

        if net.n <= EXACT_MAX_N:
            ev = expected_events(net, lam, start, BENCH_T)
        else:
            ev = expected_events_mc(
                net, lam, start, BENCH_T, event_trajectories(net))

        sim, cs, bnet = load_maboss(name, net)
        try:
            set_istate(cs, order, state_pattern(net, order, start))
            raw_rows.append(maboss_run(
                name, sim, cs, net, order, start, ev,
                batch_n=n_trajectories))
        finally:
            if bnet != MODEL_PATHS[name]:
                bnet.unlink(missing_ok=True)

    summary_rows = aggregate_rows(raw_rows)
    write_csv(args.out_raw, RAW_FIELDS, raw_rows)
    write_csv(args.out_summary, SUMMARY_FIELDS, summary_rows)

    print(
        f"wrote {len(raw_rows)} raw rows to {args.out_raw} and "
        f"{len(summary_rows)} aggregate rows to {args.out_summary}",
        file=sys.stderr)
    for row in summary_rows:
        print(
            f"{row['network']} {row['tool']}: "
            f"N={row['N']} total={row['total_s']:.3f}s "
            f"startup={row['startup_s']:.3f}s "
            f"adjusted={row['adjusted_s']:.3f}s "
            f"events={row['events']:.1f} "
            f"per_event={row['per_event_s']:.2e}s",
            file=sys.stderr)


if __name__ == "__main__":
    main()

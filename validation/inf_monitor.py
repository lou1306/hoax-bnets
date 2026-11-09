#!/usr/bin/env python3
"""Inf/Fin monitor evaluation on HOAX's Boolean-network backend.

The task is the three-valued ``Inf(subspace)`` verdict: does the run visit the
subspace infinitely often?  ``Fin`` is exactly the same query with the verdict
flipped, so it is not evaluated separately.

Two network groups are reported:

* **small** -- the five wall-timing networks, where AEON's symbolic attractor
  analysis is cheap enough to serve as ground truth;
* **large** -- the four large benchmark networks, where attractor ground truth
  is not computed.  These rows report only whether the monitor reaches a
  definitive verdict, how often it is undecided/timed out, and how long it
  takes.

The ground truth is built from reachable attractors under the single-bit
asynchronous update, matching ``SamplingMode.ASYNC_UNIFORM``.  Free inputs are
materialised as identity rules before AEON parses the network, exactly as
HOAX's own parser does.

The symbolic-check backend is the monolithic projected transition BDD.  By
default, engines are cached per distinct condition cone and built lazily on
the first symbolic fallback; each engine's reachable set and bottom SCCs are
reused by all subspaces with that cone.  Variable orders are tried min-fill
first, then BFS and reverse BFS.  ``--no-cone`` uses one full-mask engine per
start instead.

Run from the repository root::

    boolnet_random_walk/.venv/bin/python -m validation.inf_monitor
    boolnet_random_walk/.venv/bin/python -m validation.plot_inf_monitor
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Iterable, Sequence

from biodivine_aeon import (
    AsynchronousGraph,
    Attractors,
    BooleanNetwork,
    Reachability,
    Scc,
)

import networkx as nx
from oxidd.util import DDMemoryError

from hoax.bnet import BNet, parse_bnet_file, vars_of
from hoax.bnet_acceptance import parse_condition
from hoax.bnet_runner import BnetRunner, SamplingMode
from hoax.bnet_symbolic import (
    SymbolicBudgetExceeded,
    SymbolicEngine,
    _bfs_order,
    clear_symbolic_caches,
)
from hoax.drivers import RandomDriver
from hoax.verdict import (
    PrefixType,
    Resource,
    Undecided,
    UndecidedReason,
    Verdict,
)

from validation.nets import (
    BENCHMARK_DIRS,
    model_path,
)

ROOT = Path(__file__).resolve().parents[1]
OUT_DATA = ROOT / "submitted" / "inf-monitor-all.csv"
OUT_SUMMARY = ROOT / "submitted" / "inf-monitor-summary.csv"

SMALL_NETWORKS = [
    "mammalian-cell-cycle",
    "budding-yeast-cell-cycle",
    "pancreatic-cancer-reduced",
    "merge-hematopoiesis",
    "tournier-apoptosis",
]

LARGE_NETWORKS = [
    "immune-system",
    "epithelial",
    "breast-cancer-mdamb231",
    "breast-cancer-bt549",
]

# All benchmark-directory networks, including the four large ones above.
ALL_NETWORKS = list(BENCHMARK_DIRS) + ["tournier-apoptosis"]

# Keep the random-start seeds stable across the canonical-name migration.
SEED_NAMES = {
    "breast-cancer-bt549": "breast-cancer-signalling-pathways-bt549-complete",
    "breast-cancer-mdamb231": "breast-cancer-signalling-pathways-mdamb231-complete",
    "budding-yeast-cell-cycle": "budding-yeast-cell-cycle-2009",
    "epithelial": "epithelial-derived-cancer-cells",
    "mammalian-cell-cycle": "mammalian-cell-cycle-2006",
    "merge-hematopoiesis": "merge-hematopoiesis-177-271",
    "pancreatic-cancer-reduced": "pancreatic-cancer-microenvironment-reduced",
    "tournier-apoptosis": "tournier_apoptosis",
}

# Symbolic budgets used for the monitoring checks.  These match HOAX's
# defaults.  Larger values are available through --max-*; on the large
# networks they mostly increase the time spent before the same resource limit.
DEFAULT_MAX_NODES = 1_000_000
DEFAULT_MAX_SECONDS = 10.0
DEFAULT_MAX_SCCS = 100_000
DEFAULT_MAX_ITERATIONS = 1_000_000

# Wider subspaces sampled per network.  Width 1 is exhaustive; these add
# multi-bit patterns without making the case set explode.
WIDER = ((2, 20), (3, 20), (5, 10))
WIDER_COVERAGE = ((2, 10), (3, 10), (5, 5))


def _seed_for(name: str) -> int:
    """A stable seed, independent of Python's hash randomisation."""
    stable = SEED_NAMES.get(name, name)
    return int.from_bytes(hashlib.sha256(stable.encode()).digest()[:4], "big")


def required_vars(condition) -> int:
    required = 0
    for atom in condition.atoms():
        for pattern in atom.patterns:
            required |= pattern.required
    return required


def cone_from_required(
        net: BNet, required: int, changeable_mask: int) -> int:
    cone = required & changeable_mask
    frontier = cone
    while frontier:
        bit = frontier & -frontier
        v = bit.bit_length() - 1
        frontier ^= bit
        for dependency in vars_of(net.update[v]):
            j = net.index[dependency]
            dep_bit = 1 << j
            if (changeable_mask & dep_bit) and not (cone & dep_bit):
                cone |= dep_bit
                frontier |= dep_bit
    return cone


def condition_cone(net: BNet, condition, changeable_mask: int) -> int:
    """Backward cone of the condition's required variables."""
    return cone_from_required(
        net, required_vars(condition), changeable_mask)


_INTERACTION_CACHE: dict[int, tuple[BNet, nx.Graph]] = {}
_MINFILL_CACHE: dict[tuple[int, int], tuple[BNet, tuple[int, ...]]] = {}


def interaction_graph(net: BNet) -> nx.Graph:
    """Full primal interaction graph for ``net`` (cached per object)."""
    key = id(net)
    cached = _INTERACTION_CACHE.get(key)
    if cached is not None and cached[0] is net:
        return cached[1]

    graph = nx.Graph()
    graph.add_nodes_from(range(net.n))
    for target in range(net.n):
        regulators = {net.index[name] for name in vars_of(net.update[target])}
        group = regulators | {target}
        for left, right in itertools.combinations(group, 2):
            graph.add_edge(left, right)
    _INTERACTION_CACHE[key] = (net, graph)
    return graph


def minfill_order(net: BNet, mask: int) -> list[int]:
    """Min-fill elimination order on the induced interaction graph."""
    key = (id(net), mask)
    cached = _MINFILL_CACHE.get(key)
    if cached is not None and cached[0] is net:
        return list(cached[1])

    variables = [v for v in range(net.n) if mask & (1 << v)]
    graph = interaction_graph(net).subgraph(variables).copy()
    order: list[int] = []
    while graph:
        def fill_in(node: int) -> int:
            neighbours = list(graph.neighbors(node))
            return sum(
                1 for left, right in itertools.combinations(neighbours, 2)
                if not graph.has_edge(left, right))
        node = min(graph.nodes, key=fill_in)
        neighbours = list(graph.neighbors(node))
        for left, right in itertools.combinations(neighbours, 2):
            graph.add_edge(left, right)
        graph.remove_node(node)
        order.append(node)
    _MINFILL_CACHE[key] = (net, tuple(order))
    return order


def _bnet_targets(text: str) -> set[str]:
    targets: set[str] = set()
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


def _aeon_text(path: Path) -> str:
    """Patch free inputs as identity rules, then return the .bnet text."""
    text = path.read_text()
    probe = BooleanNetwork.from_bnet(text, repair_graph=True)
    targets = _bnet_targets(text)
    missing = [name for name in probe.variable_names() if name not in targets]
    if not missing:
        return text
    return (text.rstrip("\n") + "\n"
            + "\n".join(f"{name}, {name}" for name in missing) + "\n")


def _sorted_order(net: BNet) -> tuple[str, ...]:
    return tuple(sorted(net.names))


def _pattern_mapping(net: BNet, pattern: str) -> dict[str, bool]:
    order = _sorted_order(net)
    return {name: (char == "1")
            for name, char in zip(order, pattern)
            if char in "01"}


def _start_mapping(net: BNet, state: int) -> dict[str, bool]:
    return {name: bool((state >> net.index[name]) & 1)
            for name in net.names}


def _start_label(net: BNet, state: int) -> str:
    return "".join("1" if (state >> net.index[name]) & 1 else "0"
                   for name in _sorted_order(net))


def _non_fixed_starts(net: BNet, seed: int, count: int) -> list[int]:
    """Deterministic non-fixed transient states."""
    rng = random.Random(seed)
    seen: set[int] = set()
    result: list[int] = []
    for _ in range(1000):
        state = rng.getrandbits(net.n)
        if state in seen or not net.potential_changes(state):
            continue
        seen.add(state)
        result.append(state)
        if len(result) == count:
            return result

    # Deterministic exhaustive fallback for small networks.
    for state in range(1 << net.n):
        if state in seen or not net.potential_changes(state):
            continue
        result.append(state)
        if len(result) == count:
            break
    if len(result) < count:
        raise RuntimeError(f"could not find {count} non-fixed states")
    return result


def _attractor_states(
        graph: AsynchronousGraph,
        attractors: Sequence,
        net: BNet,
        count: int) -> list[int]:
    """One deterministic state from each of the largest attractors."""
    variable_names = {
        vid: name for vid, name in zip(
            graph.network_variables(), graph.network_variable_names())}
    states: list[int] = []
    for attractor in sorted(attractors, key=lambda item: -item.cardinality()):
        if len(states) >= count:
            break
        _, vertex = next(attractor.items())
        mapping = {
            variable_names[vid]: bool(value)
            for vid, value in vertex.to_dict().items()}
        state = 0
        for name, value in mapping.items():
            if value:
                state |= 1 << net.index[name]
        states.append(state)
    return states


def _exact_starts(
        graph: AsynchronousGraph,
        attractors: Sequence,
        net: BNet,
        seed: int,
        count: int) -> list[int]:
    """Attractor representatives first, then deterministic transient states."""
    starts = _attractor_states(graph, attractors, net, count)
    if len(starts) < count:
        starts.extend(_non_fixed_starts(net, seed, count - len(starts)))
    # Deduplicate while preserving order.
    seen: set[int] = set()
    unique: list[int] = []
    for state in starts:
        if state in seen:
            continue
        seen.add(state)
        unique.append(state)
    if len(unique) < count:
        unique.extend(_non_fixed_starts(net, seed, count - len(unique)))
    return unique[:count]


def _monitor_patterns(
        net: BNet, seed: int,
        wider: Sequence[tuple[int, int]]) -> list[tuple[str, str, int]]:
    """Return ``(label, pattern, width)`` cases, deduplicated."""
    order = _sorted_order(net)
    patterns: list[tuple[str, str, int]] = []
    seen: set[str] = set()

    def add(label: str, pattern: str) -> None:
        if pattern in seen:
            return
        seen.add(pattern)
        patterns.append((label, pattern,
                         sum(char in "01" for char in pattern)))

    # Every one-bit subspace.  This is the systematic backbone.
    for index, variable in enumerate(order):
        for bit in ("0", "1"):
            add(f"{variable}={bit}", "".join(
                bit if position == index else "x"
                for position in range(len(order))))

    # Seeded multi-bit patterns.
    rng = random.Random(seed)
    for width, amount in wider:
        if width > len(order):
            continue
        for index in range(amount):
            positions = rng.sample(range(len(order)), width)
            chars = ["x"] * len(order)
            for position in positions:
                chars[position] = rng.choice("01")
            add(f"w{width}-{index}", "".join(chars))

    return patterns


def _reachable_attractors(
        graph: AsynchronousGraph,
        attractors: Sequence,
        net: BNet,
        state: int) -> list:
    start = graph.mk_subspace(_start_mapping(net, state))
    reachable = Reachability.reach_fwd(graph, start)
    return [attractor for attractor in attractors
            if not attractor.intersect(reachable).is_empty()]


def _has_outside_cycle(graph: AsynchronousGraph, outside) -> bool:
    """Whether the subgraph induced by ``outside`` contains a cycle."""
    if outside.is_empty():
        return False
    return bool(Scc.fwd_bwd(graph.restrict(outside)))


def _expected_inf(
        graph: AsynchronousGraph,
        reachable: Sequence,
        pattern: str,
        net: BNet,
        space_cache: dict | None = None,
        cycle_cache: dict | None = None) -> str:
    """Expected ``Inf`` verdict for one subspace and one start.

    For one bottom SCC, ``Inf`` is BAD if the SCC is disjoint from the
    subspace.  Otherwise it is UGLY exactly when the SCC also contains a cycle
    entirely outside the subspace (an infinite path that eventually stops
    visiting the subspace); without such a cycle every infinite path keeps
    returning to the subspace, so the verdict is GOOD.

    A fixed point has no asynchronous transition of its own, so it is treated
    as a singleton: GOOD when it matches, BAD when it does not.
    """
    if not reachable:
        return "INDETERMINATE"

    if space_cache is None:
        space_cache = {}
    space = space_cache.get(pattern)
    if space is None:
        space = graph.mk_subspace(_pattern_mapping(net, pattern))
        space_cache[pattern] = space
    if cycle_cache is None:
        cycle_cache = {}

    verdicts: list[str] = []
    for attractor in reachable:
        if attractor.intersect(space).is_empty():
            verdicts.append("BAD")
        elif attractor.is_singleton():
            verdicts.append("GOOD")
        else:
            key = (id(attractor), pattern)
            cycle = cycle_cache.get(key)
            if cycle is None:
                cycle = _has_outside_cycle(graph, attractor.minus(space))
                cycle_cache[key] = cycle
            verdicts.append("UGLY" if cycle else "GOOD")

    if all(verdict == "GOOD" for verdict in verdicts):
        return "GOOD"
    if all(verdict == "BAD" for verdict in verdicts):
        return "BAD"
    if all(verdict == "UGLY" for verdict in verdicts):
        return "UGLY"
    return "INDETERMINATE"


def _build_engine(
        net: BNet, start: int, runner: BnetRunner, budgets: dict,
        mask: int | None = None
        ) -> tuple[SymbolicEngine | None, Verdict | None, float]:
    """Build one monolithic engine and cache its bottom SCCs."""
    if mask is None:
        mask = runner.changeable_mask(start)
    variables = {v for v in range(net.n) if mask & (1 << v)}
    active = [v for v in runner.enabled_changes(start)
              if mask & (1 << v)]
    minfill = tuple(minfill_order(net, mask))
    base = tuple(_bfs_order(net, variables, active))
    orders: list[tuple[int, ...]] = []
    for candidate in (minfill, base, tuple(reversed(base))):
        if candidate not in orders:
            orders.append(candidate)

    started = time.perf_counter()
    last: Verdict | None = None
    for order in orders:
        try:
            engine = SymbolicEngine(
                net, runner.mode, runner.pr, start, mask, order,
                max_nodes=budgets["max_nodes"],
                max_seconds=budgets["max_seconds"],
                max_sccs=budgets["max_sccs"],
                max_iterations=budgets["max_iterations"],
            )
        except SymbolicBudgetExceeded as exc:
            last = Undecided(
                UndecidedReason.RESOURCE_LIMIT, exc.resource, exc.detail)
            continue
        except DDMemoryError as exc:
            last = Undecided(
                UndecidedReason.RESOURCE_LIMIT,
                Resource.BDD_MEMORY, str(exc))
            continue
        return engine, None, (time.perf_counter() - started) * 1000.0
    if last is None:
        last = Undecided(UndecidedReason.INCONCLUSIVE)
    return None, last, (time.perf_counter() - started) * 1000.0


def _cone_label(net: BNet, mask: int) -> str:
    """Encode a cone mask in sorted-variable-name order."""
    return "".join(
        "1" if mask & (1 << net.index[name]) else "0"
        for name in _sorted_order(net))


def _start_rows(
        tier: str, name: str, net: BNet, start: int,
        patterns: Sequence[tuple[str, str, int]], budgets: dict,
        expected_fn=None, cone: bool = False) -> list[dict]:
    """Evaluate every subspace from one start, releasing cells per cone."""
    runner = BnetRunner(net, RandomDriver(list(net.names)),
                        mode=SamplingMode.ASYNC_UNIFORM)
    runner.init(state=start)
    terminal = not runner.enabled_changes(start)
    full_mask = None if terminal else runner.changeable_mask(start)

    cone_cache: dict[int, int] = {}
    cases: list[tuple[int, str, str, int, object, str | None,
                      int | None, str]] = []
    for index, (label, pattern, width) in enumerate(patterns):
        condition = parse_condition(f"Inf({pattern})", net)
        expected = expected_fn(pattern) if expected_fn is not None else None
        if terminal:
            mask = None
            cone_label = ""
        elif cone:
            required = required_vars(condition)
            mask = cone_cache.get(required)
            if mask is None:
                mask = full_mask & cone_from_required(
                    net, required, full_mask)
                cone_cache[required] = mask
            cone_label = _cone_label(net, mask)
        else:
            mask = None
            cone_label = "full"
        cases.append((index, label, pattern, width, condition, expected,
                      mask, cone_label))

    rows: list[dict | None] = [None] * len(cases)
    if terminal:
        for index, label, pattern, width, condition, expected, _, _ in cases:
            started = time.perf_counter()
            verdict: Verdict = condition.terminal(start)
            elapsed = time.perf_counter() - started
            rows[index] = _row(
                tier, name, net, start, label, pattern, width,
                expected, verdict.name, "decided", "", "", elapsed,
                0.0, "", budgets)
        return [row for row in rows if row is not None]

    def order_key(case):
        mask = case[6]
        if cone and mask is not None:
            return (mask.bit_count(), mask, case[0])
        return (0, 0, case[0])

    ordered = sorted(cases, key=order_key)
    sentinel = object()
    current_key = sentinel
    group_rows: list[tuple[int, dict]] = []
    engine: SymbolicEngine | None = None
    setup_error: Verdict | None = None
    setup_ms = 0.0

    def finish_group() -> None:
        nonlocal group_rows, engine, setup_error, setup_ms
        if not group_rows:
            return
        for _, row in group_rows:
            row["setup_ms"] = f"{setup_ms:.3f}"
        group_rows = []
        engine = None
        setup_error = None
        setup_ms = 0.0
        clear_symbolic_caches()

    for index, label, pattern, width, condition, expected, mask, cone_label in ordered:
        key = mask if cone else None
        if key != current_key:
            finish_group()
            current_key = key

        started = time.perf_counter()
        verdict = condition.check(runner)
        cheap_elapsed = time.perf_counter() - started
        if verdict is None:
            if engine is None and setup_error is None:
                engine, setup_error, setup_ms = _build_engine(
                    net, start, runner, budgets, mask=mask)
            if engine is None:
                verdict = setup_error or Undecided(
                    UndecidedReason.INCONCLUSIVE)
                elapsed = cheap_elapsed
            else:
                engine.reset_budget(budgets["max_seconds"])
                symbolic_started = time.perf_counter()
                try:
                    verdict = engine.verdict(condition)
                except SymbolicBudgetExceeded as exc:
                    verdict = Undecided(
                        UndecidedReason.RESOURCE_LIMIT,
                        exc.resource, exc.detail)
                except DDMemoryError as exc:
                    verdict = Undecided(
                        UndecidedReason.RESOURCE_LIMIT,
                        Resource.BDD_MEMORY, str(exc))
                elapsed = cheap_elapsed + (
                    time.perf_counter() - symbolic_started)
        else:
            elapsed = cheap_elapsed

        if isinstance(verdict, PrefixType):
            actual = verdict.name
            status = "decided"
            resource = ""
            detail = ""
        else:
            actual = "NONE"
            status = verdict.reason.value
            resource = "" if verdict.resource is None else verdict.resource.value
            detail = verdict.detail or ""
        row = _row(
            tier, name, net, start, label, pattern, width,
            expected, actual, status, resource, detail, elapsed,
            0.0, cone_label, budgets)
        rows[index] = row
        group_rows.append((index, row))

    finish_group()
    return [row for row in rows if row is not None]


def _budget_label(budgets: dict) -> str:
    return (f"nodes={budgets['max_nodes']},"
            f"seconds={budgets['max_seconds']},"
            f"sccs={budgets['max_sccs']},"
            f"iterations={budgets['max_iterations']}")


def _row(
        tier: str, name: str, net: BNet, start: int,
        label: str, pattern: str, width: int,
        expected: str | None, actual: str, status: str, resource: str,
        detail: str, elapsed: float, setup_ms: float, cone: str,
        budgets: dict) -> dict:
    correct = ""
    if expected is not None and actual != "NONE":
        correct = str(int(actual == expected))
    return {
        "tier": tier,
        "network": name,
        "|B|": net.n,
        "start": _start_label(net, start),
        "subspace": label,
        "pattern": pattern,
        "width": width,
        "expected": "" if expected is None else expected,
        "actual": actual,
        "status": status,
        "resource": resource,
        "detail": detail,
        "correct": correct,
        "cone": cone,
        "time_ms": f"{elapsed * 1000.0:.3f}",
        "setup_ms": f"{setup_ms:.3f}",
        "budget": _budget_label(budgets),
    }


def _small_rows(
        name: str, net: BNet, patterns: Sequence[tuple[str, str, int]],
        start_count: int, budgets: dict, *, cone: bool = False) -> list[dict]:
    path = model_path(name)
    aeon_net = BooleanNetwork.from_bnet(_aeon_text(path), repair_graph=True)
    graph = AsynchronousGraph(aeon_net)
    attractors = Attractors.attractors(graph)
    starts = _exact_starts(graph, attractors, net, _seed_for(name), start_count)
    print(f"  {name}: {len(attractors)} attractors, "
          f"{len(starts)} starts", file=sys.stderr)

    rows: list[dict] = []
    space_cache: dict = {}
    cycle_cache: dict = {}
    for start in starts:
        reachable = _reachable_attractors(graph, attractors, net, start)
        print(f"    start {_start_label(net, start)}: "
              f"{len(reachable)} reachable attractors", file=sys.stderr)
        rows.extend(_start_rows(
            "small", name, net, start, patterns, budgets,
            cone=cone,
            expected_fn=lambda pattern: _expected_inf(
                graph, reachable, pattern, net, space_cache, cycle_cache)))
    return rows


def _large_rows(
        name: str, net: BNet, patterns: Sequence[tuple[str, str, int]],
        starts: Sequence[int], budgets: dict, *, cone: bool = False) -> list[dict]:
    rows: list[dict] = []
    for start in starts:
        rows.extend(_start_rows(
            "large", name, net, start, patterns, budgets,
            cone=cone))
    return rows


def _summary_rows(rows: Iterable[dict]) -> list[dict]:
    grouped: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        grouped.setdefault((row["tier"], row["network"]), []).append(row)

    summary: list[dict] = []
    for (tier, network), group in sorted(
            grouped.items(), key=lambda item: (item[0][0] != "small",
                                               item[0][1])):
        times = [float(row["time_ms"]) for row in group]
        setups = {
            (row["tier"], row["network"], row["start"], row["cone"]):
                float(row["setup_ms"])
            for row in group
        }
        setup_ms = sum(setups.values())
        cones = len({row["cone"] for row in group if row["cone"]})
        case_ms = sum(times)
        definitive = [row for row in group if row["status"] == "decided"]
        statuses = Counter(row["status"] for row in group)
        resources = Counter(
            row["resource"] for row in group
            if row["status"] == "resource-limit")
        with_truth = tier == "small"
        correct = [row for row in definitive if row["correct"] == "1"]
        wrong = [row for row in definitive if row["correct"] == "0"]
        expected_indeterminate = [row for row in group
                                  if row["expected"] == "INDETERMINATE"]
        summary.append({
            "tier": tier,
            "network": network,
            "|B|": group[0]["|B|"],
            "cases": len(group),
            "definitive": len(definitive),
            "definitive_rate": f"{len(definitive) / len(group):.4f}",
            "correct": len(correct) if with_truth else "",
            "wrong": len(wrong) if with_truth else "",
            "agreement": (f"{len(correct) / len(definitive):.4f}"
                          if with_truth and definitive else ""),
            "inconclusive": statuses["inconclusive"],
            "indeterminate": statuses["indeterminate"],
            "resource_limit": statuses["resource-limit"],
            "backend_unavailable": statuses["backend-unavailable"],
            "res_time": resources["time"],
            "res_bdd_nodes": resources["bdd-nodes"],
            "res_bdd_memory": resources["bdd-memory"],
            "res_sccs": resources["sccs"],
            "res_iterations": resources["iterations"],
            "expected_indeterminate": (
                len(expected_indeterminate) if with_truth else ""),
            "cones": cones,
            "setup_ms": f"{setup_ms:.3f}",
            "case_ms": f"{case_ms:.3f}",
            "total_ms": f"{setup_ms + case_ms:.3f}",
            "median_ms": f"{statistics.median(times):.3f}",
            "max_ms": f"{max(times):.3f}",
        })
    return summary


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate HOAX's Inf/Fin subspace monitor.")
    parser.add_argument("--small-only", action="store_true",
                        help="Skip the large-network group.")
    parser.add_argument("--large-only", action="store_true",
                        help="Skip the small-network group.")
    parser.add_argument("--networks", nargs="+", choices=ALL_NETWORKS,
                        help="Restrict to these networks.")
    parser.add_argument("--quick", action="store_true",
                        help="Small smoke test: one start, no wider patterns.")
    parser.add_argument("--no-cone", dest="cone", action="store_false",
                        help="Use one full-mask engine per start instead of "
                             "cached per-condition cone engines.")
    parser.set_defaults(cone=True)
    parser.add_argument("--out-data", type=Path, default=OUT_DATA)
    parser.add_argument("--out-summary", type=Path, default=OUT_SUMMARY)
    parser.add_argument("--max-nodes", type=int, default=DEFAULT_MAX_NODES,
                        help="BDD inner-node budget per symbolic check.")
    parser.add_argument("--max-seconds", type=float,
                        default=DEFAULT_MAX_SECONDS,
                        help="Wall-clock budget per symbolic check.")
    parser.add_argument("--max-sccs", type=int, default=DEFAULT_MAX_SCCS,
                        help="SCC budget per symbolic check.")
    parser.add_argument("--max-iterations", type=int,
                        default=DEFAULT_MAX_ITERATIONS,
                        help="BDD iteration budget per symbolic check.")
    args = parser.parse_args(argv)

    budgets = {
        "max_nodes": args.max_nodes,
        "max_seconds": args.max_seconds,
        "max_sccs": args.max_sccs,
        "max_iterations": args.max_iterations,
    }
    print(f"budget: {_budget_label(budgets)}", file=sys.stderr)
    print(f"cone={args.cone}", file=sys.stderr)

    selected = set(args.networks) if args.networks else set(ALL_NETWORKS)
    nets = {name: parse_bnet_file(model_path(name)) for name in selected}
    small = [] if args.large_only else [
        name for name in SMALL_NETWORKS if name in selected]
    large = [] if args.small_only else [
        name for name in LARGE_NETWORKS if name in selected]

    rows: list[dict] = []
    for name in small:
        print(f"small: {name}", file=sys.stderr)
        net = nets[name]
        start_count = 1 if args.quick else 2
        wider = () if args.quick else WIDER
        patterns = _monitor_patterns(net, _seed_for(name), wider)
        rows.extend(_small_rows(
            name, net, patterns, start_count, budgets, cone=args.cone))

    for name in large:
        print(f"large: {name}", file=sys.stderr)
        net = nets[name]
        starts = _non_fixed_starts(net, _seed_for(name), 1)
        wider = () if args.quick else WIDER_COVERAGE
        patterns = _monitor_patterns(net, _seed_for(name), wider)
        rows.extend(_large_rows(
            name, net, patterns, starts, budgets, cone=args.cone))

    args.out_data.parent.mkdir(parents=True, exist_ok=True)
    fields = ["tier", "network", "|B|", "start", "subspace",
              "pattern", "width", "expected", "actual", "status", "resource",
              "detail", "correct", "cone", "time_ms", "setup_ms", "budget"]
    with args.out_data.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    summary = _summary_rows(rows)
    args.out_summary.parent.mkdir(parents=True, exist_ok=True)
    with args.out_summary.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0]) if summary else [])
        writer.writeheader()
        writer.writerows(summary)

    print(f"wrote {len(rows)} rows to {args.out_data}", file=sys.stderr)
    print(f"wrote {len(summary)} summaries to {args.out_summary}",
          file=sys.stderr)
    statuses = Counter(row["status"] for row in rows)
    resources = Counter(
        row["resource"] for row in rows
        if row["status"] == "resource-limit")
    aspects: list[str] = []
    if statuses["resource-limit"]:
        detail = ", ".join(f"{name}={count}"
                           for name, count in sorted(resources.items()))
        aspects.append(f"{statuses['resource-limit']} resource-limit case(s)"
                       + (f" ({detail})" if detail else ""))
    if statuses["inconclusive"]:
        aspects.append(f"{statuses['inconclusive']} inconclusive case(s)")
    if statuses["indeterminate"]:
        aspects.append(f"{statuses['indeterminate']} indeterminate case(s)")
    if statuses["backend-unavailable"]:
        aspects.append(
            f"{statuses['backend-unavailable']} backend-unavailable case(s)")
    if aspects:
        print("warning: " + "; ".join(aspects), file=sys.stderr)


if __name__ == "__main__":
    main()

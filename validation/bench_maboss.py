#!/usr/bin/env python3
"""3-tool trajectory-generation benchmark: mixed weighted, ASSA-PBN, MaBoSS.

The benchmark asks one question: how long does each tool need to generate
``N`` trajectories from the same fixed start state?

All three tools write their state sequence to ``/dev/null``.  The measured
quantity is the complete batch time divided by ``N``:

* **mixed-weighted** -- :class:`MixedWeightedWalker` with the stuttering law.
  One record is written per time step, including stutters.
* **ASSA-PBN** -- a small Java batch harness loads the weighted ``.pbn`` once,
  then runs ``N`` synchronous trajectories from the same fixed initial state.
* **MaBoSS** -- a small C++ harness calls the native ``MaBEstEngine`` once for
  ``N`` trajectories and writes its event trajectory to ``/dev/null``.  MaBoSS
  emits only real events, so it has fewer records than the two step-based
  tools; that is its natural advantage and is not compensated for.

No occupancy, expected-event count, or per-event normalisation is used.
Process/interpreter startup and model load are outside the timed region for
all three tools.  The only timing is the batch trajectory-generation loop.

Output columns.

``submitted/lazy-timing-all.csv`` -- one row per ``(network, tool, run)``:

| column | meaning |
| --- | --- |
| ``network`` | benchmark name |
| ``tool`` | ``mixed-weighted``, ``assa`` or ``maboss`` |
| ``run`` | batch index (currently always 1) |
| ``seed_first`` | first per-trajectory seed, or batch seed |
| ``seed_last`` | last per-trajectory seed, or batch seed |
| ``n_trajectories`` | trajectories generated in this batch |
| ``start_s0`` | fixed start state |
| ``total_s`` | timed trajectory-generation time |
| ``per_trajectory_s`` | ``total_s / n_trajectories`` |
| ``status`` | ``ok`` |

``submitted/lazy-timing-summary.csv`` aggregates the raw rows by
``(network, tool)``.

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
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

import maboss

from hoax.bnet import And, Const, Not, Or, Var
from hoax.bnet_acceptance import Pattern
from hoax.bnet_runner import (
    BnetRunner, RandomDriver, SamplingMode, format_state)
from hoax.util import PRG_SEED, PRG_UNIFORM

from validation.nets import benchmark_networks, model_path

ROOT = Path(__file__).resolve().parents[1]
OUT_SUMMARY = ROOT / "submitted" / "lazy-timing-summary.csv"
OUT_RAW = ROOT / "submitted" / "lazy-timing-all.csv"
MABOSS_TRAJ_SRC = Path(__file__).with_name("maboss_traj.cpp")
ASSA_BATCH_SRC = Path(__file__).with_name("AssaBatch.java")

RAW_FIELDS = [
    "network",
    "tool",
    "run",
    "seed_first",
    "seed_last",
    "n_trajectories",
    "start_s0",
    "total_s",
    "per_trajectory_s",
    "status",
]

SUMMARY_FIELDS = [
    "network",
    "tool",
    "N",
    "start_s0",
    "total_s",
    "per_trajectory_s",
    "status",
]

# Benchmark networks, small to large.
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

# The trajectories are generated for this simulated interval.  The two
# step-based tools use one step per BENCH_H units of simulated time.
BENCH_T = 60.0
BENCH_H = 0.1
BENCH_K = round(BENCH_T / BENCH_H)
N_TRAJECTORIES = 200
SEED_BASE = 20261029

# ASSA-PBN jars are shipped with the harness package.
ASSA_JARS = sorted(
    (ROOT / "boolnet_random_walk" / "boolnet_random_walk" / "jars" / "assa")
    .glob("*.jar"))

# Fixed start state per network.  Networks without an entry get a
# deterministic non-stationary fallback.
STARTS = {
    "mammalian-cell-cycle": "0100100101",
    "tournier-apoptosis": "000000000001",
}

LAM = 1.0

# The MaBoSS model files, as used by :mod:`validation.nets`.
MODEL_PATHS = {name: model_path(name) for name in BENCH_NETWORKS}

MABOSS_LIB_VERSION = "v2.6.3"
MABOSS_LIB_URL = (
    "https://github.com/maboss-bkmc/MaBoSS/releases/download/"
    f"{MABOSS_LIB_VERSION}/libMaBoSS-linux64.tar.gz"
)


def sorted_order(net) -> tuple[str, ...]:
    return tuple(sorted(net.names))


def start_state(net, order, pattern) -> int:
    return next(s for s in range(1 << net.n)
                if Pattern.from_text(pattern, order, net.index).matches(s))


def fallback_start(net, seed: int = SEED_BASE) -> int:
    """A deterministic non-fixed start state for networks without a table."""
    import random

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


def state_pattern(net, order, state) -> str:
    """The bit string of ``state`` in ``order`` (for ASSA and MaBoSS)."""
    return "".join(str((state >> net.index[name]) & 1) for name in order)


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


def mixed_weighted_batch(net, pr, start, k, n, seed) -> float:
    """Time ``n`` mixed weighted trajectories from ``start``.

    Each trajectory is seeded independently with ``seed + run``.  One timer
    surrounds the complete batch; no per-trajectory timer is used.
    """
    walker = MixedWeightedWalker(net, pr)
    sink = open(os.devnull, "w")
    t0 = time.perf_counter()
    try:
        for run in range(1, n + 1):
            PRG_SEED(seed + run)
            walker.init(state=start)
            for _ in range(k):
                sink.write(format_state(net, walker.state) + "\n")
                walker.step()
    finally:
        sink.close()
    return time.perf_counter() - t0


# ---------------------------------------------------------------------------
# MaBoSS trajectory harness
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


def _maboss_width(n_nodes: int) -> int:
    """The MaBoSS static-bitset width used by the official CLI."""
    if n_nodes <= 64:
        return 64
    if n_nodes <= 128:
        return 128
    if n_nodes <= 256:
        return 256
    if n_nodes <= 512:
        return 512
    return 1024


def _cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "hoax-cmsb26"


def _download_maboss_lib(cache: Path) -> Path:
    lib_dir = cache / f"libMaBoSS-{MABOSS_LIB_VERSION}"
    if (lib_dir / "MaBoSS" / "engine" / "include" / "Network.h").is_file():
        return lib_dir
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / f"libMaBoSS-{MABOSS_LIB_VERSION}.tar.gz"
    if not archive.is_file():
        print(f"downloading {MABOSS_LIB_URL}", file=sys.stderr)
        urllib.request.urlretrieve(MABOSS_LIB_URL, archive)
    with tarfile.open(archive) as tar:
        tar.extractall(lib_dir)
    return lib_dir


def maboss_traj_binary(n_nodes: int) -> Path:
    """Build and return the native trajectory harness for this width."""
    override = os.environ.get("MABOSS_TRAJ")
    if override:
        path = Path(override)
        if not path.is_file():
            raise RuntimeError(f"MABOSS_TRAJ is not a file: {path}")
        return path

    width = _maboss_width(n_nodes)
    cache = _cache_dir()
    binary = cache / f"maboss_traj_{width}"
    if binary.is_file() and binary.stat().st_mtime >= MABOSS_TRAJ_SRC.stat().st_mtime:
        return binary
    if shutil.which("g++") is None:
        raise RuntimeError("g++ is required to build the MaBoSS trajectory harness")
    lib_root = _download_maboss_lib(cache)
    engine = lib_root / "MaBoSS" / "engine"
    lib_name = "MaBoSS" if width == 64 else f"MaBoSS_{width}n"
    cmd = [
        "g++", "-std=c++11", "-O2", f"-DMAXNODES={width}",
        f"-I{engine / 'include'}",
        f"-I{engine / 'src'}",
        f"-I{engine / 'src' / 'engines'}",
        str(MABOSS_TRAJ_SRC),
        f"-L{engine / 'lib'}", f"-l{lib_name}",
        f"-Wl,-rpath,{engine / 'lib'}",
        "-o", str(binary),
    ]
    subprocess.run(cmd, check=True)
    return binary


def write_maboss_inputs(net_name: str, net, order, start,
                        seed: int) -> tuple[Path, Path, Path | None]:
    """Write MaBoSS ``.bnd``/``.cfg`` files for a fixed-start batch."""
    bnet = _patched_bnet(net_name, net)
    fd_bnd, bnd_name = tempfile.mkstemp(prefix="maboss-", suffix=".bnd")
    fd_cfg, cfg_name = tempfile.mkstemp(prefix="maboss-", suffix=".cfg")
    os.close(fd_bnd)
    os.close(fd_cfg)
    bnd = Path(bnd_name)
    cfg = Path(cfg_name)
    maboss.bnet_to_bnd_and_cfg(str(bnet), str(bnd), str(cfg))

    values = {
        "time_tick": repr(BENCH_T),
        "max_time": repr(BENCH_T),
        "sample_count": str(N_TRAJECTORIES),
        "thread_count": "1",
        "seed_pseudorandom": str(seed),
        "display_traj": "1",
    }
    kept: list[str] = []
    seen: set[str] = set()
    for line in cfg.read_text().splitlines():
        key = line.split("=", 1)[0].strip() if "=" in line else None
        if key in values:
            kept.append(f"{key} = {values[key]};")
            seen.add(key)
        elif key is not None and key.endswith(".istate"):
            continue
        else:
            kept.append(line)
    for key, value in values.items():
        if key not in seen:
            kept.append(f"{key} = {value};")
    bits = state_pattern(net, order, start)
    for name, bit in zip(order, bits):
        kept.append(f"{name}.istate = {bit};")
    cfg.write_text("\n".join(kept) + "\n")

    patched = None if bnet == MODEL_PATHS[net_name] else bnet
    return bnd, cfg, patched


def maboss_batch(net_name: str, net, order, start, seed: int) -> float:
    """Generate one MaBoSS trajectory batch and return its timed seconds."""
    bnd, cfg, patched = write_maboss_inputs(net_name, net, order, start, seed)
    try:
        exe = maboss_traj_binary(net.n)
        proc = subprocess.run(
            [str(exe), str(bnd), str(cfg)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=600,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"MaBoSS trajectory harness failed: {proc.stderr.strip()[-2000:]}")
        return float(proc.stdout.strip().splitlines()[-1])
    finally:
        bnd.unlink(missing_ok=True)
        cfg.unlink(missing_ok=True)
        if patched is not None:
            patched.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# ASSA-PBN batch harness
# ---------------------------------------------------------------------------

def _assa_available() -> bool:
    return (shutil.which("java") is not None
            and shutil.which("javac") is not None
            and bool(ASSA_JARS))


def assa_batch_classes() -> Path:
    """Compile the ASSA batch harness into the user cache."""
    cache = _cache_dir() / "assa-batch"
    class_file = cache / "AssaBatch.class"
    if (class_file.is_file()
            and class_file.stat().st_mtime >= ASSA_BATCH_SRC.stat().st_mtime):
        return cache
    cache.mkdir(parents=True, exist_ok=True)
    classpath = os.pathsep.join(str(jar) for jar in ASSA_JARS)
    subprocess.run(
        ["javac", "-cp", classpath, "-d", str(cache), str(ASSA_BATCH_SRC)],
        check=True,
    )
    return cache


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
    """Write the weighted (stuttering-law) ``.pbn`` for ASSA-PBN."""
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


def assa_batch(pbn: Path, initial: str, n: int, bound: int) -> float:
    """Generate one ASSA batch with the Java harness."""
    classes = assa_batch_classes()
    classpath = os.pathsep.join(
        [str(classes), *(str(jar) for jar in ASSA_JARS)])
    cmd = [
        "java", "-cp", classpath, "AssaBatch",
        str(pbn), initial, str(bound), str(n),
    ]
    proc = subprocess.run(
        cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        text=True, timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"ASSA batch harness failed: {proc.stderr.strip()[-2000:]}")
    return float(proc.stderr.strip().splitlines()[-1])


# ---------------------------------------------------------------------------
# CSV output
# ---------------------------------------------------------------------------

def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def aggregate_rows(raw_rows: list[dict]) -> list[dict]:
    """Aggregate batch observations into one row per (network, tool)."""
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
        })
        acc["N"] += int(row["n_trajectories"])
        acc["total_s"] += float(row["total_s"])

    summary = []
    for acc in groups.values():
        summary.append({
            **acc,
            "per_trajectory_s": (
                acc["total_s"] / acc["N"] if acc["N"] else float("nan")),
            "status": "ok",
        })
    return summary


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        description="3-tool trajectory-generation benchmark.")
    parser.add_argument(
        "--networks", nargs="+", choices=BENCH_NETWORKS,
        default=BENCH_NETWORKS, help="Networks to benchmark.")
    parser.add_argument(
        "--out-raw", type=Path, default=OUT_RAW,
        help="Per-batch CSV.")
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

    nets = benchmark_networks()
    assa = _assa_available()
    if not assa:
        print("ASSA-PBN unavailable (java/javac or jars missing); "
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
                elapsed = assa_batch(
                    pbn, state_pattern(net, order, start),
                    N_TRAJECTORIES, BENCH_K)
                raw_rows.append({
                    "network": name,
                    "tool": "assa",
                    "run": 1,
                    "seed_first": "",
                    "seed_last": "",
                    "n_trajectories": N_TRAJECTORIES,
                    "start_s0": start,
                    "total_s": elapsed,
                    "per_trajectory_s": elapsed / N_TRAJECTORIES,
                    "status": "ok",
                })
            except Exception as exc:
                print(f"ASSA skipped [{name}]: {exc}", file=sys.stderr)
            finally:
                if pbn is not None:
                    pbn.unlink(missing_ok=True)

        try:
            elapsed = mixed_weighted_batch(
                net, pr, start, BENCH_K, N_TRAJECTORIES, SEED_BASE)
            raw_rows.append({
                "network": name,
                "tool": "mixed-weighted",
                "run": 1,
                "seed_first": SEED_BASE + 1,
                "seed_last": SEED_BASE + N_TRAJECTORIES,
                "n_trajectories": N_TRAJECTORIES,
                "start_s0": start,
                "total_s": elapsed,
                "per_trajectory_s": elapsed / N_TRAJECTORIES,
                "status": "ok",
            })
        except Exception as exc:
            print(f"mixed-weighted skipped [{name}]: {exc}", file=sys.stderr)

        try:
            elapsed = maboss_batch(name, net, order, start, SEED_BASE)
            raw_rows.append({
                "network": name,
                "tool": "maboss",
                "run": 1,
                "seed_first": SEED_BASE,
                "seed_last": SEED_BASE,
                "n_trajectories": N_TRAJECTORIES,
                "start_s0": start,
                "total_s": elapsed,
                "per_trajectory_s": elapsed / N_TRAJECTORIES,
                "status": "ok",
            })
        except Exception as exc:
            print(f"MaBoSS skipped [{name}]: {exc}", file=sys.stderr)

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
            f"per_traj={row['per_trajectory_s']:.3e}s",
            file=sys.stderr)


if __name__ == "__main__":
    main()

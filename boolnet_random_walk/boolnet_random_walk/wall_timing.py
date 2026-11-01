"""Externally timed Boolean-network walk benchmarks.

The normal ``run-experiments.sh`` workflow trusts the timers printed by each
walker.  Those timers exclude interpreter/JVM startup and, for BioLQM, used to
exclude a second JVM used only to discover the state length.  This module
measures the whole child process instead:

* every run is a fresh process, launched through the tool's entry point;
* stdout is discarded and stderr is captured only to read the walker summary;
* a paired ``bound=1`` run supplies the fixed startup/model-loading cost;
* only traces that reach the requested bound are used for the long-run
  statistics (fixed-cost controls may stop earlier).
"""

from __future__ import annotations

import argparse
import csv
import glob
import os
import re
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

SUMMARY_RE = re.compile(
    r"^(?P<tool>[^,]+),(?P<model>[^,]+),(?P<steps>\d+),(?P<elapsed>.+)$")

TOOL_ALIASES = {
    "pbn": "pbn",
    "pbn-async": "pbn-async",
    "rbn": "rbn",
    "boolnet": "rbn",
}

RAW_FIELDS = [
    "requested_tool",
    "reported_tool",
    "model",
    "path",
    "bound",
    "run",
    "seed",
    "fixed_steps",
    "total_steps",
    "total_s",
    "fixed_s",
    "adjusted_s",
    "per_step_s",
    "hit_bound",
    "status",
]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_benchmarks() -> list[Path]:
    return sorted((repo_root() / "benchmarks").rglob("*.bnet"))


def default_venv() -> Path:
    """Return the harness venv, including when the module is run by path."""
    prefix = Path(sys.prefix)
    if (prefix / "bin" / "aeon").is_file():
        return prefix
    candidate = repo_root() / "boolnet_random_walk" / ".venv"
    if (candidate / "bin" / "aeon").is_file():
        return candidate
    return prefix


def parse_summary(stderr: str) -> dict[str, str] | None:
    """Return the last walker summary in ``stderr``, if any."""
    for line in reversed(stderr.splitlines()):
        match = SUMMARY_RE.match(line.strip())
        if match:
            return match.groupdict()
    return None


def weight_args(weights: list[str]) -> list[str]:
    args: list[str] = []
    for weight in weights:
        args += ["--weight", weight]
    return args


def tool_args(tool: str, bnet: Path, bound: int,
              weights: list[str]) -> list[str]:
    wargs = weight_args(weights)
    if tool == "hoaxbn":
        return [str(bnet), str(bound), *wargs]
    if tool == "hoaxbn-stutter":
        return [str(bnet), str(bound), "--stutter", *wargs]
    if tool == "hoaxbn-async":
        return [str(bnet), str(bound), "--async"]
    if tool == "hoaxbn-async-weighted":
        return [str(bnet), str(bound), "--async-weighted", *wargs]
    return [str(bnet), str(bound)]


def command_for(tool: str, venv: Path, bnet: Path, bound: int,
                weights: list[str], launcher: str) -> list[str]:
    tool = TOOL_ALIASES.get(tool, tool)
    args = tool_args(tool, bnet.resolve(), bound, weights)
    executable = "hoaxbn" if tool.startswith("hoaxbn") else tool
    if launcher == "uv":
        return ["uv", "run", "--no-sync", executable, *args]
    return [str(venv / "bin" / executable), *args]


def run_command(command: list[str], seed: int, timeout: float,
                extra_env: dict[str, str],
                cwd: Path | None = None) -> dict[str, object]:
    env = os.environ.copy()
    env.update(extra_env)
    env["WALK_SEED"] = str(seed)
    env["HOAX_SEED"] = str(seed)

    started = time.perf_counter()
    try:
        process = subprocess.run(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            env=env,
            cwd=cwd,
            timeout=timeout or None,
            check=False,
        )
        elapsed = time.perf_counter() - started
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - started
        return {
            "ok": False,
            "elapsed": elapsed,
            "summary": None,
            "stderr": str(exc),
        }
    except OSError as exc:
        elapsed = time.perf_counter() - started
        return {
            "ok": False,
            "elapsed": elapsed,
            "summary": None,
            "stderr": str(exc),
        }

    summary = parse_summary(process.stderr)
    return {
        "ok": process.returncode == 0,
        "elapsed": elapsed,
        "summary": summary,
        "stderr": process.stderr,
        "returncode": process.returncode,
    }


def model_name(summary: dict[str, str] | None, path: Path) -> str:
    if summary is not None:
        return summary["model"]
    name = path.stem
    if name == "model":
        name = path.parent.name.split("__")[-1]
        name = name.lower().replace("[", "").replace("]", "")
    return name


def measured_row(tool: str, bnet: Path, bound: int, run: int, seed: int,
                 fixed: dict[str, object], total: dict[str, object],
                 fixed_steps: int | None, total_steps: int | None) -> dict:
    fixed_ok = bool(fixed["ok"] and fixed["summary"])
    total_ok = bool(total["ok"] and total["summary"])
    total_summary = total["summary"] if total_ok else None
    fixed_summary = fixed["summary"] if fixed_ok else None
    report_tool = (total_summary or fixed_summary or {}).get("tool", tool)
    report_model = model_name(total_summary or fixed_summary, bnet)

    fixed_s = float(fixed["elapsed"]) if fixed_ok else None
    total_s = float(total["elapsed"]) if total_ok else None
    adjusted_s = None
    per_step_s = None
    if fixed_s is not None and total_s is not None:
        adjusted_s = total_s - fixed_s
        if bound > 1:
            per_step_s = adjusted_s / (bound - 1)

    if not total_ok:
        status = "error"
    elif total_steps is None:
        status = "no-summary"
    elif total_steps != bound:
        status = "short"
    elif not fixed_ok:
        status = "no-fixed"
    else:
        status = "ok"

    return {
        "requested_tool": tool,
        "reported_tool": report_tool,
        "model": report_model,
        "path": str(bnet),
        "bound": bound,
        "run": run,
        "seed": seed,
        "fixed_steps": fixed_steps if fixed_steps is not None else "",
        "total_steps": total_steps if total_steps is not None else "",
        "total_s": f"{total_s:.9f}" if total_s is not None else "",
        "fixed_s": f"{fixed_s:.9f}" if fixed_s is not None else "",
        "adjusted_s": f"{adjusted_s:.9f}" if adjusted_s is not None else "",
        "per_step_s": f"{per_step_s:.12f}" if per_step_s is not None else "",
        "hit_bound": total_steps == bound,
        "status": status,
    }


def write_summary(rows: list[dict], out: Path, bound: int) -> None:
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["model"]), str(row["reported_tool"]))].append(row)

    fields = [
        "model",
        "tool",
        "bound",
        "n_attempts",
        "n_long",
        "long_fraction",
        "fixed_median_s",
        "total_median_s",
        "adjusted_median_s",
        "per_step_median_s",
        "total_per_step_median_s",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for (model, tool), group in sorted(grouped.items()):
            long_rows = [
                row for row in group
                if row["status"] == "ok" and row["hit_bound"]
            ]
            fixed_values = [
                float(row["fixed_s"]) for row in group
                if row["fixed_s"] not in ("", None)
            ]
            total_values = [float(row["total_s"]) for row in long_rows]
            adjusted_values = [float(row["adjusted_s"]) for row in long_rows]
            per_step_values = [
                float(row["per_step_s"]) for row in long_rows
                if row["per_step_s"] not in ("", None)
            ]
            total_per_step_values = [
                float(row["total_s"]) / bound for row in long_rows
            ]
            writer.writerow({
                "model": model,
                "tool": tool,
                "bound": bound,
                "n_attempts": len(group),
                "n_long": len(long_rows),
                "long_fraction": (
                    len(long_rows) / len(group) if group else 0.0),
                "fixed_median_s": (
                    f"{statistics.median(fixed_values):.9f}"
                    if fixed_values else ""),
                "total_median_s": (
                    f"{statistics.median(total_values):.9f}"
                    if total_values else ""),
                "adjusted_median_s": (
                    f"{statistics.median(adjusted_values):.9f}"
                    if adjusted_values else ""),
                "per_step_median_s": (
                    f"{statistics.median(per_step_values):.12f}"
                    if per_step_values else ""),
                "total_per_step_median_s": (
                    f"{statistics.median(total_per_step_values):.12f}"
                    if total_per_step_values else ""),
            })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure complete process wall time for Boolean-network "
                    "walkers.")
    parser.add_argument(
        "benchmarks", nargs="*", type=Path,
        help="Benchmark paths or globs (default: benchmarks/**/*.bnet).")
    parser.add_argument(
        "--tools", nargs="+", default=["aeon", "biolqm", "pbn-async",
                                        "hoaxbn-async"],
        help="Tool names to run (default: the full-async set).")
    parser.add_argument(
        "--runs", type=int, default=3,
        help="Maximum attempts per model and tool; with --target-long, "
             "sampling stops earlier once the target is reached.")
    parser.add_argument(
        "--target-long", type=int, default=None,
        help="Keep sampling each model/tool pair until this many "
             "bound-hitting runs have been collected.")
    parser.add_argument(
        "--bound", type=int, default=10000,
        help="Long-run step bound (fixed-cost runs always use 1).")
    parser.add_argument(
        "--seed-base", type=int, default=100000,
        help="Seed = seed_base + run index.")
    parser.add_argument(
        "--exclude", default="",
        help="Regular expression matched against the benchmark path; "
             "empty disables exclusion (default: empty).")
    parser.add_argument(
        "--venv", type=Path, default=default_venv(),
        help="Virtual environment containing the tool entry points.")
    parser.add_argument(
        "--launcher", choices=["direct", "uv"], default="direct",
        help="Launch tools directly or through 'uv run --no-sync'.")
    parser.add_argument(
        "--weight", action="append", default=[], metavar="KEY=VALUE",
        help="Weight override passed to hoaxbn weighted modes.")
    parser.add_argument(
        "--hoax-pythonpath", type=Path, default=None,
        help="Prepend this local hoax checkout to PYTHONPATH.")
    parser.add_argument(
        "--timeout", type=float, default=0.0,
        help="Per-command timeout in seconds; 0 disables it.")
    parser.add_argument(
        "--out", type=Path, default=repo_root() / "results" / "timing.raw.csv",
        help="Raw per-process timing CSV.")
    parser.add_argument(
        "--summary", type=Path,
        default=repo_root() / "results" / "timing-summary.csv",
        help="Aggregated timing summary CSV.")
    args = parser.parse_args(argv)

    if args.bound < 1:
        parser.error("--bound must be at least 1")
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    if args.target_long is not None and args.target_long < 1:
        parser.error("--target-long must be at least 1")

    paths: list[Path] = []
    if args.benchmarks:
        for pattern in args.benchmarks:
            text = str(pattern)
            if pattern.is_dir():
                paths.extend(sorted(pattern.rglob("*.bnet")))
            elif pattern.is_file():
                paths.append(pattern)
            elif any(char in text for char in "*?["):
                paths.extend(Path(path) for path in sorted(glob.glob(text)))
            else:
                paths.append(pattern)
    else:
        paths = default_benchmarks()

    if args.exclude:
        paths = [path for path in paths
                 if not re.search(args.exclude, str(path))]
    paths = sorted(dict.fromkeys(paths))
    if not paths:
        parser.error("no benchmarks matched")

    if args.hoax_pythonpath is not None:
        pythonpath = str(args.hoax_pythonpath.expanduser().resolve())
        old = os.environ.get("PYTHONPATH")
        if old:
            pythonpath += os.pathsep + old
        os.environ["PYTHONPATH"] = pythonpath

    extra_env = {}
    child_cwd = (repo_root() / "boolnet_random_walk"
                 if args.launcher == "uv" else None)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    print(f"Timing {len(paths)} benchmarks, {len(args.tools)} tools, "
          f"{args.runs} runs, bound {args.bound}", file=sys.stderr)
    print(f"Raw: {args.out}", file=sys.stderr)
    print(f"Summary: {args.summary}", file=sys.stderr)

    with args.out.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RAW_FIELDS)
        writer.writeheader()

        def measure(bnet: Path, run: int, tool: str) -> dict:
            seed = args.seed_base + run
            fixed_cmd = command_for(
                tool, args.venv, bnet, 1, args.weight, args.launcher)
            long_cmd = command_for(
                tool, args.venv, bnet, args.bound, args.weight,
                args.launcher)
            print(f"[{run}/{args.runs}] {tool} {bnet}", file=sys.stderr)
            fixed = run_command(
                fixed_cmd, seed, args.timeout, extra_env, child_cwd)
            fixed_summary = fixed["summary"]
            fixed_steps = (
                int(fixed_summary["steps"])
                if fixed_summary is not None else None)
            if args.bound == 1:
                total = fixed
            else:
                total = run_command(
                    long_cmd, seed, args.timeout, extra_env, child_cwd)
            total_summary = total["summary"]
            total_steps = (
                int(total_summary["steps"])
                if total_summary is not None else None)
            row = measured_row(
                tool, bnet, args.bound, run, seed,
                fixed, total, fixed_steps, total_steps)
            rows.append(row)
            writer.writerow(row)
            handle.flush()
            if not total["ok"]:
                stderr = str(total.get("stderr", "")).strip()
                print(f"  failed: {stderr[-500:]}", file=sys.stderr)
            elif row["status"] == "short":
                print(f"  short trace: {total_steps}/{args.bound}",
                      file=sys.stderr)
            return row

        if args.target_long is None:
            for bnet in paths:
                for run in range(1, args.runs + 1):
                    for tool in args.tools:
                        measure(bnet, run, tool)
        else:
            counts = {
                (str(bnet), tool): 0
                for bnet in paths for tool in args.tools
            }
            for run in range(1, args.runs + 1):
                if all(count >= args.target_long for count in counts.values()):
                    break
                for bnet in paths:
                    for tool in args.tools:
                        key = (str(bnet), tool)
                        if counts[key] >= args.target_long:
                            continue
                        row = measure(bnet, run, tool)
                        if row["status"] == "ok" and row["hit_bound"]:
                            counts[key] += 1
            incomplete = [
                key for key, count in counts.items()
                if count < args.target_long
            ]
            if incomplete:
                print(
                    f"warning: {len(incomplete)} model/tool pair(s) did not "
                    f"reach {args.target_long} long runs in {args.runs} "
                    f"attempts", file=sys.stderr)

    write_summary(rows, args.summary, args.bound)
    print(f"Wrote {len(rows)} raw rows and "
          f"{len(set((r['model'], r['reported_tool']) for r in rows))} "
          f"summary rows", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

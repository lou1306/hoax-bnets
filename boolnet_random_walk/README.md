# boolnet_random_walk

Random-walk drivers for Boolean networks. Each step walker takes
`<network.bnet> <bound>`, prints one state per line to stdout, and a
`<tool>,<network>,<steps>,<elapsed>` summary to stderr. `model.bnet`
benchmarks are reported under their directory name.

## Comparators

### Step walkers

| command | simulator | update rule |
| --- | --- | --- |
| `hoaxbn` | hoax, pinned `bnets` checkout | stutter-free mixed weighted (independent coin per changeable variable, conditioned on at least one change) |
| `hoaxbn --async` | hoax, pinned `bnets` checkout | asynchronous (one uniformly chosen changeable variable per step) |
| `aeon` | AEON | asynchronous (one changeable variable per step; `.bnet` inputs frozen as self-loops) |
| `biolqm` | BioLQM | asynchronous (one changeable variable per step) |
| `pyboolnet` | PyBoolNet | mixed (arbitrary non-empty subset of changeable variables; transition distribution not documented) |
| `pyboolnet-async` | PyBoolNet | asynchronous (one changeable variable per step) |

### Other comparators

These are used by the 3-tool CTMC validation scripts; they do not implement the
per-step walker protocol above.

| comparator | semantics | used by |
| --- | --- | --- |
| ASSA-PBN | synchronous stuttering mixed weighted: each gene fires its update with probability `p_v` and keeps its value with probability `1 - p_v` | `validation/bench_maboss.py` |
| MaBoSS | continuous-time Markov chain: one variable flips per event, with exponential waiting times from the per-node `rt_up`/`rt_down` rates | `validation/bench_maboss.py` |

The 3-tool CTMC scripts build the stuttering mixed weighted kernel directly from
`hoax.bnet_runner` (`SamplingMode.STUTTERING`, with per-gene
`p_v = 1 - exp(-lambda_v h)`); they do not go through the `hoaxbn` CLI.  The
CLI exposes only the two walk-benchmark modes above.

The bundled BioLQM is release 0.8.1 as a thin jar plus its runtime
dependencies in `jars/biolqm/lib/`.

PyBoolNet's mixed walker uses `random_successor_mixed`.  Its documentation
defines that this will produce stutter-free mixed trajectories, but does
not specify how updates are sampled.
In contrast, `hoaxbn` is stutter-free mixed with \(p=0.5\), which is uniform
over all non-empty subsets of unstable variables.

Set `BIOLQM_JAR` to run a different BioLQM jar without replacing the bundled
one. A thin jar needs its runtime dependencies in the `lib/` directory named
by its manifest; a standalone jar needs nothing else.

States are bit strings in simulator-specific order, so compare
permutation-invariant quantities rather than raw strings.

AEON's `.bnet` loader otherwise treats variables that occur only on the
right-hand side as free inputs; `post()` then quantifies over all input
assignments, which can make the successor set huge. The walker gives those
variables identity updates (matching `hoaxbn`), finds the unstable variables
with `var_can_post`, chooses one uniformly, and computes only that variable's
successor with `var_post` (sampling it with `sample_items`). This avoids
materialising the whole `post` set, which is the dominant cost on large
networks. AEON's asynchronous post only contains changes, so a fixed point has
no unstable variable and is reported as a steady state rather than a deadlock.

BioLQM's `.bnet` importer likewise requires every right-hand-side identifier
to have a left-hand-side rule, and it does not recognise the header when it is
written as `targets,factors`. The `biolqm` walker writes a temporary normalized
copy with `targets, factors` and identity rules for those inputs before
computing the state width and launching Java. The original benchmark file is
not modified.

## Reproducibility

`WALK_SEED` seeds `aeon` (including its successor sampler), `biolqm`,
`pyboolnet` and `pyboolnet-async`; `hoaxbn` uses `HOAX_SEED` (default: a
random per-process seed). `wall-timing` sets both `WALK_SEED` and `HOAX_SEED`
to its per-run seed for every child process.

## Wall-clock timing

`wall-timing` measures complete child-process wall time rather than the
self-reported timers printed by the walkers. Every measurement starts a fresh
process, sends the state stream to `/dev/null`, and reads only the summary from
stderr. The launch path is the virtual environment's entry point directly
(`.venv/bin/<tool>`).

For each seed the harness runs two processes:

* a startup-control run at `bound=1`, which includes interpreter/JVM startup,
  model parsing, and one emitted state; and
* the long run at `--bound N`.

Only long runs whose reported `steps` equal `N` enter the long-run statistics.
Startup-control runs may stop earlier. The reported quantities are the external
total `T_total(N)`, the startup cost `T_startup = T_total(1)`, and the
startup-adjusted per-step time `(T_total(N) - T_startup) / (N - 1)`. The
subtraction removes the fixed emission (and, for most walkers, the first
update computation), so the per-step number is a decomposition of the measured
wall time, not a regression estimate.

Run the timing comparison from the repository root:

```sh
./run-wall-timing.sh --tools aeon biolqm pyboolnet pyboolnet-async hoaxbn-async hoaxbn \
  --runs 400 --target-long 100 --bound 10000 --seed-base 200000 \
  --hoax-pythonpath /path/to/hoax \
  --out results/timing-all.raw.csv \
  --summary submitted/eager-timing-summary.csv
```

Omit `--hoax-pythonpath` after installing the local checkout editable into the
harness environment. `hoaxbn` and `pyboolnet` are the mixed comparators; the
other four walkers are asynchronous.

`--target-long 100` keeps sampling each network/tool pair until it has 100
bound-hitting runs; `--runs` acts as the maximum attempt cap. This avoids
spending the same number of attempts on pairs that almost always reach the
bound.

The raw CSV has one row per network/tool/run with the compact schema

```text
network,tool,bound,run,seed,total_s,startup_s,adjusted_s,per_step_s,status
```

`path`, the startup/long step counts, and the redundant `hit_bound` flag are
not written; `status=ok` implies that the long run reached `bound`. The summary
CSV contains, per network and tool, the number of bound-hitting traces, the
median startup cost, total wall time, adjusted time, and per-step time. Short
traces remain in the raw file with a non-`ok` status but are excluded from the
long-run medians. The bound-hitting subset is kept in
`submitted/eager-timing-all.csv`, the aggregate in
`submitted/eager-timing-summary.csv`, and the figures in
`submitted/fig/` as `eager-*.pdf`.

To normalise an older raw CSV produced before this schema change:

```sh
boolnet_random_walk/.venv/bin/python -m boolnet_random_walk.process_eager_timing \
  submitted/eager-timing-all.csv
```

Plot the timing data:

```sh
boolnet_random_walk/.venv/bin/plot_data \
  --out-dir submitted/fig results/timing-all.raw.csv
```

This writes `eager-per-step-small.pdf` and `eager-per-step-big.pdf`
(single-column stacks sharing the same log x-axis) and `eager-startup.pdf`.
The box plots show the median and interquartile range with 1.5 IQR whiskers;
outliers are suppressed to keep the panels readable at paper size.

## Local hoax checkout

`hoaxbn` needs the `bnets` branch of hoax. To run against a local checkout
without touching `pyproject.toml`:

```sh
uv pip install --python .venv/bin/python --no-deps -e /path/to/hoax
```

A later `uv sync` restores the pinned revision. While using the local
checkout, prefix other `uv run` commands with `UV_NO_SYNC=1` so they do not
restore it.

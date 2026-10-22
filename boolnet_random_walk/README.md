# boolnet_random_walk

Random-walk drivers for Boolean networks. Each command takes
`<network.bnet> <bound>`, prints one state per line to stdout, and a
`<tool>,<network>,<steps>,<elapsed>` summary to stderr. `model.bnet`
benchmarks are reported under their directory name.

## Comparison walkers

| command | simulator | update rule | reported tool |
| --- | --- | --- | --- |
| `hoaxbn` | hoax, local `bnets` checkout | stutter-free PrGA (independent coin per changeable variable, conditioned on at least one change) | `hoaxbn` |
| `hoaxbn --stutter` | hoax, local `bnets` checkout | stuttering PrGA (independent coin per changeable variable, no-change steps allowed) | `hoaxbn-stutter` |
| `hoaxbn --async` | hoax, local `bnets` checkout | asynchronous (one uniformly chosen changeable variable per step) | `hoaxbn-async` |
| `hoaxbn --async-weighted` | hoax, local `bnets` checkout | weighted asynchronous (one changeable variable per step, probability proportional to its weight) | `hoaxbn-async-weighted` |
| `aeon` | AEON | asynchronous (one changeable variable per step; `.bnet` inputs frozen as self-loops) | `aeon` |
| `biolqm` | BioLQM | asynchronous (one changeable variable per step) | `biolqm` |
| `pbn` | PyBoolNet | mixed (arbitrary non-empty subset of changeable variables; transition distribution not documented) | `pyboolnet` |
| `pbn-async` | PyBoolNet | asynchronous (one changeable variable per step) | `pyboolnet-async` |

The bundled BioLQM is release 0.8.1 as a thin jar plus its runtime
dependencies in `jars/biolqm/lib/`.

`--weight KEY=VALUE` (or `-wKEY=VALUE`) may be repeated and overrides the
effective firing weight of the named variables.  Unspecified variables keep
the flip driver's bias, or 0.5 without a driver bias.  `--async` rejects
weights because it is uniform by definition.  `--async-weighted` with no
non-uniform effective weights falls back to `--async` and prints a warning;
the reported tool then reflects the actual uniform mode.

PyBoolNet's mixed walker uses `random_successor_mixed`.  Its documentation
defines the support (at least one unstable variable changes) but not the
distribution over non-empty subsets; we therefore treat `pbn` as a baseline
rather than a matched transition law.  In contrast, `hoaxbn` without weights
is stutter-free PrGA with \(p=0.5\), which is uniform over all non-empty
subsets of unstable variables, and `--weight` gives an explicit
parameterization of the same support.

The remaining commands (`rbn`, `assa`, `hoax`, `hoax-old`, `hoax_cache`,
`pymaboss`) are the replication-package drivers; see the root README.

Set `BIOLQM_JAR` to run a different BioLQM jar without replacing the bundled
one. A thin jar needs its runtime dependencies in the `lib/` directory named
by its manifest; a standalone jar needs nothing else.

States are bit strings in simulator-specific order, so compare
permutation-invariant quantities rather than raw strings.

AEON's `.bnet` loader otherwise treats variables that occur only on the
right-hand side as free inputs; `post()` then quantifies over all input
assignments, which can make the successor set huge. The walker gives those
variables identity updates (matching `hoaxbn`) and samples successors with
`sample_items` instead of materialising the whole post subspace. AEON's
`post()` only contains changes, so a fixed point has an empty post and is
reported as a steady state rather than a deadlock.

BioLQM's `.bnet` importer likewise requires every right-hand-side identifier
to have a left-hand-side rule, and it does not recognise the header when it is
written as `targets,factors`. The `biolqm` walker writes a temporary normalized
copy with `targets, factors` and identity rules for those inputs before
computing the state width and launching Java. The original benchmark file is
not modified.

## Reproducibility

`WALK_SEED` seeds `aeon` (including its successor sampler), `biolqm`, `pbn`
and `pbn-async`; `hoaxbn` uses
`HOAX_SEED` (default: a random per-process seed, like the hoax CLI). For
`biolqm`, `WALK_SEED` also seeds the Java random walk through its `-s` option.
`wall-timing` sets both `WALK_SEED` and `HOAX_SEED` to its per-run seed for
every child process.

## Wall-clock timing

`wall-timing` measures complete child-process wall time rather than the
self-reported timers printed by the walkers. Every measurement starts a fresh
process, sends the state stream to `/dev/null`, and reads only the summary from
stderr. The primary launch path is the virtual environment's entry point
directly (`.venv/bin/<tool>`); `--launcher uv` measures the additional `uv`
wrapper overhead separately and should not be mixed with the direct
measurements.

For each seed the harness runs two processes:

* a fixed-cost control at `bound=1`, which includes interpreter/JVM startup,
  model parsing, and one emitted state; and
* the long run at `--bound N`.

Only long runs whose reported `steps` equal `N` enter the long-run statistics.
Fixed-cost controls may stop earlier. The reported quantities are the external
total `T_total(N)`, the fixed cost `T_fixed = T_total(1)`, and the
startup-adjusted per-step time `(T_total(N) - T_fixed) / (N - 1)`. The
subtraction removes the fixed emission (and, for most walkers, the first
update computation), so the per-step number is a decomposition of the measured
wall time, not a regression estimate.

Run the full-async comparison from the repository root:

```sh
./run-wall-timing.sh --tools aeon biolqm pbn-async hoaxbn-async \
  --runs 200 --bound 10000 \
  --hoax-pythonpath /path/to/hoax \
  --out results/timing-full-async.raw.csv \
  --summary submitted/timing-full-async-summary.csv
```

Omit `--hoax-pythonpath` after installing the local checkout editable into the
harness environment. `TCA` is excluded from the default cross-tool table
because PyBoolNet's `BNetToPrime` preprocessing is impractical for its
high-fan-in functions; use `--exclude ''` to include it when the selected tools
can handle it.

For models with short traces, add `--target-long 100` to keep sampling each
model/tool pair until it has 100 bound-hitting runs; `--runs` then acts as the
maximum attempt cap. This avoids spending the same number of attempts on pairs
that almost always reach the bound.

The raw CSV has one row per model/tool/run with `total_s`, `fixed_s`,
`adjusted_s`, `per_step_s`, the reported step counts, and a status. The
summary CSV contains, per model and reported tool, the number of bound-hitting
traces, the median fixed cost, total wall time, adjusted time, and per-step
time. Short traces remain in the raw file but are excluded from the long-run
medians. For the full-async run the bound-hitting subset is kept in
`submitted/data-timing-full-async.csv` and the aggregate in
`submitted/timing-full-async-summary.csv`.

A second full-async run sampled each model/tool pair until it had 100
bound-hitting traces, using fresh seeds starting at `200000`. It skips
`OXIDATIVE-STRESS-PATHWAY`, which had no long traces in the first run, and
keeps `TCA` out of the cross-tool table for the PyBoolNet reason above. Its
long-run subset is `submitted/data-timing-full-async-100.csv`, its aggregate is
`submitted/timing-full-async-100-summary.csv`, and its figures are in
`submitted/fig/timing-100/`.

TCA cannot enter the bound-hitting comparison: the dependency graph among its
updated variables is acyclic, so every trajectory reaches a fixed point. With
PyBoolNet skipped, 100 attempts per tool all stopped after 10--31 steps. The
short-trace timings are kept separately in
`submitted/data-timing-tca-short.csv` and
`submitted/timing-tca-short-summary.csv`; they are absorption measurements,
not long-run per-step measurements.

Plot externally timed data with the normal plotting entry point:

```sh
boolnet_random_walk/.venv/bin/plot_data --timing \
  --out-dir submitted/fig/timing results/timing-full-async.raw.csv
```

This writes `*-timing-total.pdf`, `*-timing-per-step.pdf`, and
`timing-startup.pdf`. Existing self-timed artefacts are left unchanged.

## Local hoax checkout

`hoaxbn` needs the `bnets` branch of hoax (`hoax.bnet`); the pinned `sympy`
revision used by the rest of the package does not have it. To run against a
local checkout without touching `pyproject.toml`:

```sh
uv pip install --python .venv/bin/python --no-deps -e /path/to/hoax
```

A later `uv sync` restores the pinned revision. While using the local
checkout, prefix other `uv run` commands with `UV_NO_SYNC=1` so they do not
restore it, e.g. `UV_NO_SYNC=1 uv run plot_data ../results/*.csv`. Pass
`--drop-short` to keep only traces that hit the step bound, and `--out-dir`
to choose a figure directory:

```sh
UV_NO_SYNC=1 uv run plot_data --drop-short \
  --out-dir ../submitted/fig/full-async ../results/data-full-async.csv
```

To include the new walker in the batch script:

```sh
HOAX_BN=1 TOOLS='aeon biolqm pbn rbn hoaxbn-async' ./run-experiments.sh 1 2> results/data.csv
```

`HOAX_BN=1` adds `hoaxbn` automatically when `TOOLS` does not already contain
a `hoaxbn` variant.  To run a weighted variant, add
`hoaxbn-async-weighted` to `TOOLS` and pass explicit overrides, for example:

```sh
HOAX_BN=1 TOOLS='aeon biolqm pbn rbn hoaxbn-async hoaxbn-async-weighted' \
  HOAXBN_WEIGHTS='-wCycD=0.1 -wCycE=0.2' \
  ./run-experiments.sh 1 2> results/data.csv
```

For a full-async-only run, skip ASSA and TCA and seed each run index:

```sh
BNETS=$(find benchmarks -name '*.bnet' ! -path '*TCA*') \
SKIP_ASSA=1 SEED_BASE=1000 HOAX_BN=1 \
TOOLS='aeon biolqm pbn-async hoaxbn-async' \
./run-experiments.sh 1000 2> results/data-full-async.raw
```

The summary lines can then be filtered from `data-full-async.raw` before
plotting.  Traces with fewer than 10,000 steps should be dropped for the
full-async comparison; the remaining traces all hit the bound.  These
self-timed artefacts are `submitted/data-full-async.csv` (bound-hitting rows
only), `submitted/full-async-summary.csv` (counts and walker-reported times),
and figures in `submitted/fig/full-async/`.  Use `wall-timing` and the
`--timing` plot mode above for wall-clock performance claims.

Without `HOAX_BN`, the script runs only the tools available with the pinned
revision. With `HOAX_BN`, it skips `uv sync`, the AllSAT hoax shell scripts and
`hoax_cache` (which need the pinned `sympy` revision), so the local editable
checkout is kept. Add `pbn-async` to `TOOLS` to include the asynchronous
PyBoolNet walker as well.

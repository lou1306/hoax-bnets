# boolnet_random_walk

Random-walk drivers for Boolean networks. Each walker takes
`<network.bnet> <bound>`, prints one state per line to stdout, and a
`<tool>,<network>,<steps>,<elapsed>` summary to stderr. `model.bnet`
benchmarks are reported under their directory name.

## Comparators

| command | simulator | update rule |
| --- | --- | --- |
| `hoaxbn` | HOAX | stutter-free mixed weighted: each changeable variable fires independently with `p=0.5`, conditioned on at least one change |
| `hoaxbn --async` | HOAX | asynchronous: one uniformly chosen changeable variable per step |
| `aeon` | AEON | asynchronous |
| `biolqm` | BioLQM | asynchronous |
| `pyboolnet` | PyBoolNet | mixed; transition distribution is not documented |
| `pyboolnet-async` | PyBoolNet | asynchronous |

ASSA-PBN and MaBoSS are validation-only comparators and are documented in
`validation/README.md`.

States are bit strings in simulator-specific order. Compare
permutation-invariant quantities rather than raw strings.

The bundled BioLQM is release 0.8.1. Set `BIOLQM_JAR` to use a different jar;
a thin jar needs its runtime dependencies in the sibling `lib/` directory.

## Reproducibility

`WALK_SEED` seeds AEON, BioLQM, PyBoolNet, and PyBoolNet-async. `hoaxbn` uses
`HOAX_SEED`. `wall-timing` sets both variables to the per-run seed.

## Wall-clock timing

`wall-timing` measures complete child-process wall time. Each measurement
starts a fresh process, sends the state stream to `/dev/null`, and reads the
walker summary from stderr.

For each seed it runs:

- a startup-control run at `bound=1`, and
- the long run at `--bound N`.

Only long runs whose reported step count equals `N` enter the long-run
statistics. The reported quantities are total time `T_total(N)`, startup cost
`T_startup = T_total(1)`, and startup-adjusted per-step time
`(T_total(N) - T_startup) / (N - 1)`.

Run an example timing comparison from the repository root. The committed CSVs
use separate seed bases per tool group; use their recorded seeds for exact
reproduction.

```bash
./run-wall-timing.sh \
  --tools aeon biolqm pyboolnet pyboolnet-async hoaxbn-async hoaxbn \
  --runs 400 --target-long 100 --bound 10000 --seed-base 200000 \
  --out results/timing-all.raw.csv \
  --summary submitted/eager-timing-summary.csv
```

`--target-long 100` stops sampling a network/tool pair after 100 bound-hitting
runs; `--runs` is the attempt cap.

The raw CSV has one row per network/tool/run:

```text
network,tool,bound,run,seed,total_s,startup_s,adjusted_s,per_step_s,status
```

`status=ok` means the long run reached `bound`. The summary contains the
median startup, total, adjusted, and per-step times per network and tool.
Bound-hitting data are in `submitted/eager-timing-all.csv`, the aggregate in
`submitted/eager-timing-summary.csv`, and the figures in `submitted/fig/`.

Plot the timing data:

```bash
boolnet_random_walk/.venv/bin/plot_data \
  --out-dir submitted/fig results/timing-all.raw.csv
```

This writes `eager-per-step-small.pdf`, `eager-per-step-big.pdf`, and
`eager-startup.pdf`.

## Local HOAX checkout

`hoaxbn` uses a pinned `bnets` checkout of HOAX. To test a local checkout:

```bash
uv pip install --python .venv/bin/python --no-deps -e /path/to/hoax
```

Prefix later `uv run` commands with `UV_NO_SYNC=1`; `uv sync` restores the
pinned revision.

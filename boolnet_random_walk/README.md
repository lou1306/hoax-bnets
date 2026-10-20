# boolnet_random_walk

Random-walk drivers for Boolean networks. Each command takes
`<network.bnet> <bound>`, prints one state per line to stdout, and a
`<tool>,<network>,<steps>,<elapsed>` summary to stderr. `model.bnet`
benchmarks are reported under their directory name.

## Comparison walkers

| command | simulator | update rule | reported tool |
| --- | --- | --- | --- |
| `hoaxbn` | hoax, local `bnets` checkout | generalized asynchronous (independent coin per changeable variable, stuttering allowed) | `hoaxbn` |
| `aeon` | AEON | asynchronous (one changeable variable per step; `.bnet` inputs frozen as self-loops) | `aeon` |
| `biolqm` | BioLQM | asynchronous (one changeable variable per step) | `biolqm` |
| `pbn` | PyBoolNet | mixed (uniformly random non-empty subset of changeable variables) | `pyboolnet` |
| `pbn-async` | PyBoolNet | asynchronous (one changeable variable per step) | `pyboolnet-async` |

The remaining commands (`rbn`, `assa`, `hoax`, `hoax-old`, `hoax_cache`,
`pymaboss`) are the replication-package drivers; see the root README.

States are bit strings in simulator-specific order, so compare
permutation-invariant quantities rather than raw strings.

AEON's `.bnet` loader otherwise treats variables that occur only on the
right-hand side as free inputs; `post()` then quantifies over all input
assignments, which can make the successor set huge. The walker gives those
variables identity updates (matching `hoaxbn`) and samples successors with
`sample_items` instead of materialising the whole post subspace. AEON's
`post()` only contains changes, so a fixed point has an empty post and is
reported as a steady state rather than a deadlock.

## Reproducibility

`WALK_SEED` seeds `aeon` (including its successor sampler), `biolqm`, `pbn`
and `pbn-async`; `hoaxbn` uses
`HOAX_SEED` (default: a random per-process seed, like the hoax CLI). BioLQM's
Java random walk itself is unseeded, so only its initial state is reproducible.

## Local hoax checkout

`hoaxbn` needs the `bnets` branch of hoax (`hoax.bnet`); the pinned `sympy`
revision used by the rest of the package does not have it. To run against a
local checkout without touching `pyproject.toml`:

```sh
uv pip install --python .venv/bin/python --no-deps -e /path/to/hoax
```

A later `uv sync` restores the pinned revision. While using the local
checkout, prefix other `uv run` commands with `UV_NO_SYNC=1` so they do not
restore it, e.g. `UV_NO_SYNC=1 uv run plot_data ../results/*.csv`. To include
the new walker in the batch script:

```sh
HOAX_BN=1 TOOLS='aeon biolqm pbn rbn hoaxbn' ./run-experiments.sh 1 2> results/data.csv
```

Without `HOAX_BN`, the script runs only the tools available with the pinned
revision. With `HOAX_BN`, it skips `uv sync`, the AllSAT hoax shell scripts and
`hoax_cache` (which need the pinned `sympy` revision), so the local editable
checkout is kept. Add `pbn-async` to `TOOLS` to include the asynchronous
PyBoolNet walker as well.

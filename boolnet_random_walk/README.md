# boolnet_random_walk

Random-walk drivers for Boolean networks, used to compare hoax against other
simulators on the same `.bnet` inputs.

## Walkers

| command | simulator | update rule |
| --- | --- | --- |
| `hoaxbn` | hoax (`hoax.bnet`) | generalized asynchronous (independent coin per changeable variable, stuttering allowed) |
| `aeon` | AEON | asynchronous (one changeable variable per step) |
| `biolqm` | BioLQM | asynchronous (one changeable variable per step) |
| `pbn` | PyBoolNet | mixed (uniformly random non-empty subset of changeable variables) |
| `pbn-async` | PyBoolNet | asynchronous (one changeable variable per step) |
| `pymaboss` | MaBoSS | not a walk-style driver |

All walkers take `<network.bnet> <bound>` and print one state per line to
stdout, plus a `<tool>,<network>,<steps>,<elapsed>` summary to stderr. States
are bit strings; the bit order is simulator-specific, so compare
permutation-invariant quantities (flip counts, reached attractor type, ...)
rather than raw strings.

## Reproducibility

`aeon`, `biolqm`, `pbn` and `pbn-async` honour `WALK_SEED`; hoax uses
`HOAX_SEED` (default `333444`). BioLQM's Java random walk itself is unseeded,
so only its initial state is reproducible.

## Local hoax checkout

The dependency is pinned to a git revision. To run against a local checkout
instead (without touching `pyproject.toml`):

```sh
uv pip install --python .venv/bin/python --no-deps -e /path/to/hoax
```

Note that a later `uv sync` restores the pinned revision.

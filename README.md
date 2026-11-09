# Replication package for "AllSAT-based probabilistic trace sampling" etc.

This repository contains code to replicate the experiments described in the
manuscript "AllSAT-based probabilistic trace sampling for symbolic automata,
with an application to Boolean networks".

## Structure

* `benchmarks`: Boolean networks used in the experimental evaluation
* `boolnet_random_walk`: Python package with the comparison walkers and the
  wall-clock harness
* `validation`: V3 CTMC, Inf/Fin monitor, and 3-tool performance scripts
* `submitted`: figures and data used in the manuscript
* `run-wall-timing.sh`: wall-clock timing harness
* `README.md`: this file

## Dependencies

* `BNetToPrime` (https://github.com/xstreck1/BNetToPrime/releases/tag/v1.0.0)
  on `PATH` (for PyBoolNet)
* Java 11 or newer (for BioLQM and ASSA-PBN)
* `g++` (for the native MaBoSS trajectory harness)
* `uv` (for managed Python environments and all other tools)

## Setup

From the root folder of the repository, run:

```bash
cd boolnet_random_walk
uv sync
```

## Generating tables and figures

### Data for Table 1

```bash
cd boolnet_random_walk
uv run bnet_stats ../benchmarks/**/*.bnet > ../submitted/benchmarks.csv

# Or, if the shell does not support **:
find ../benchmarks -iname "*.bnet" | xargs uv run bnet_stats \
  > ../submitted/benchmarks.csv
```

The `variables` column counts all variables, including inputs. The `inputs`
column is the subset of variables that are inputs, including free inputs
(right-hand-side-only symbols) and inputs with an explicit constant or
identity update rule. The `provenance` column links to the benchmark
directory in the upstream Biodivine or PyBoolNet repository.

### Wall-clock timings

The timing experiments use `run-wall-timing.sh`, which times complete child
processes and separates fixed startup cost from the per-step cost. From the
repository root:

```bash
./run-wall-timing.sh --tools aeon biolqm pyboolnet pyboolnet-async hoaxbn-async hoaxbn \
  --runs 400 --target-long 100 --bound 10000 --seed-base 200000 \
  --out results/timing-all.raw.csv \
  --summary submitted/eager-timing-summary.csv
```

See `boolnet_random_walk/README.md` for the protocol and output format.

### Plots

```bash
boolnet_random_walk/.venv/bin/plot_data \
  --out-dir submitted/fig results/timing-all.raw.csv
```

### Validation

The V3, Inf/Fin monitor, and 3-tool trajectory-generation scripts and their
outputs are documented in `validation/README.md`. The MaBoSS trajectory harness
downloads the pinned `libMaBoSS` release on first use and is cached under
`~/.cache/hoax-cmsb26`. From the repository root:

```bash
boolnet_random_walk/.venv/bin/python -m validation.ctmc
boolnet_random_walk/.venv/bin/python -m validation.plot_ctmc
boolnet_random_walk/.venv/bin/python -m validation.inf_monitor
boolnet_random_walk/.venv/bin/python -m validation.plot_inf_monitor
boolnet_random_walk/.venv/bin/python -m validation.bench_maboss
boolnet_random_walk/.venv/bin/python -m validation.plot_bench_maboss
```

V3 outputs are written to the untracked `results/v3/` directory. To regenerate
the other plots exactly as they appear in the manuscript, use the `csv` files
and figures in the `submitted` directory.

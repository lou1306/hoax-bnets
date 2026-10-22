# Replication package for "AllSAT-based probabilistic trace sampling" etc.

This repository contains code to replicate the experiments described in the
manuscript "AllSAT-based probabilistic trace sampling for symbolic automata,
with an application to Boolean networks".

## Structure

* `benchmarks`: Boolean network used in the experimental evaluation
* `boolnet_random_walk`: Python package used to perform most experiments
* `README.md`: This file
* `run-experiments.sh`: Main replication script, see "Running the simulations" below
* `scripts`: Additional scripts and software needed for the experiments
* `submitted`: Figures and data used in the manuscript

## Dependencies

This replication package requires: 

* `BNetToPrime` (https://github.com/xstreck1/BNetToPrime/releases/tag/v1.0.0)
(for `pyboolnet` and `hoax`)
* Java 11 or newer (for `assa-PBN` and `bioLQM`)
* R (for `boolnet`)
* `uv` (for managed Python environments, scripts, and all other tools)

## Setup

From the root folder of the repository, run:

```bash
mkdir results
cd boolnet_random_walk
uv sync --refresh
uv lock
```

## Generating tables and figures

### Data for Table 1

```bash
cd boolnet_random_walk
uv run bnet_stats ../benchmarks/**/*.bnet

# Or, if the shell does not support **:
find ../benchmarks -iname "*.bnet" | xargs uv run bnet_stats
```

### Running the simulations

As a smoke test, from the root folder of the repository, run

```bash
./run-experiments.sh 1 2> results/data.csv
```

This will run 1 simulation of max. 10,000 steps each, with
every tool, and save results in a file `results/data.csv`.

The script runs simulations one by one.
Therefore, obtaining a significant number of simulations this way (e.g., 1,000
as in the manuscript) might be very time-consuming.
If the machine has enough hardware resources, multiple instances of the script
may run side by side, provided that they write to different files.
For instance, to run four batches of 250 simulations (per tool) each:

```bash
./run-experiments.sh 250 2> results/data-1.csv &
./run-experiments.sh 250 2> results/data-2.csv &
./run-experiments.sh 250 2> results/data-3.csv &
./run-experiments.sh 250 2> results/data-4.csv
```

For wall-clock performance measurements use `./run-wall-timing.sh`, which
times complete child processes and separates fixed startup cost from the
per-step cost; see `boolnet_random_walk/README.md` for the protocol and
output format.

### Generating plots

Assuming the data is in `<repository dir>/results`:

```bash
cd boolnet_random_walk
uv run plot_data ../results/*.csv
```

Plots will be generated and placed in `/results/fig`.
To regenerate the plots exactly as they appear in the manuscript, please use
the `csv` files in the `submitted` directory
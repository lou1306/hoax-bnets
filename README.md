# Replication package

Code and data for the manuscript *AllSAT-based probabilistic trace sampling
for symbolic automata, with an application to Boolean networks*.

## Structure

- `benchmarks`: Boolean-network models.
- `boolnet_random_walk`: comparison walkers and wall-clock harness.
- `validation`: CTMC, Inf/Fin monitor, and trajectory-timing experiments.
- `submitted`: manuscript data and figures.
- `run-wall-timing.sh`: eager wall-clock timing wrapper.

## Dependencies

- Java 11 or newer; the ASSA batch harness also needs `javac`.
- `g++` for the native MaBoSS trajectory harness.
- `uv` for Python environments.

## Setup

```bash
cd boolnet_random_walk
uv sync
```

## Reproduce

### Benchmark table

```bash
find benchmarks -iname '*.bnet' -print0 \
  | sort -z \
  | xargs -0 boolnet_random_walk/.venv/bin/bnet_stats \
  > submitted/benchmarks.csv
```

`variables` counts all variables, `inputs` the input subset, and `provenance`
links each model to its upstream source.

### Eager wall-clock timing

This is an example run; the committed `submitted/eager-timing-*.csv` files are
the authoritative data. The submitted run used separate seed bases per tool
group, so use the seeds recorded in the committed CSV for exact reproduction.
From the repository root:

```bash
./run-wall-timing.sh \
  --tools aeon biolqm pyboolnet pyboolnet-async hoaxbn-async hoaxbn \
  --runs 400 --target-long 100 --bound 10000 --seed-base 200000 \
  --out results/timing-all.raw.csv \
  --summary submitted/eager-timing-summary.csv

boolnet_random_walk/.venv/bin/plot_data \
  --out-dir submitted/fig results/timing-all.raw.csv
```

See `boolnet_random_walk/README.md` for the walker protocol and CSV schema.

### Validation

```bash
boolnet_random_walk/.venv/bin/python -m validation.ctmc
boolnet_random_walk/.venv/bin/python -m validation.plot_ctmc
boolnet_random_walk/.venv/bin/python -m validation.inf_monitor
boolnet_random_walk/.venv/bin/python -m validation.plot_inf_monitor
boolnet_random_walk/.venv/bin/python -m validation.plot_inf_monitor_times
boolnet_random_walk/.venv/bin/python -m validation.bench_maboss
boolnet_random_walk/.venv/bin/python -m validation.plot_bench_maboss
```

V3 outputs go to the untracked `results/v3/` directory. The other validation
artifacts are in `submitted/` and `submitted/fig/`. See
`validation/README.md` for protocols and current results.

# Validation experiments

Three checks are included: the V3 CTMC law, the Inf/Fin monitor, and the
three-tool trajectory-generation benchmark.

## V3: pure CTMC

`ctmc.py` compares the raw stuttering mixed-weighted one-step kernel with the
continuous-time law `exp(hQ)` under MaBoSS rates. The mixed weighted side uses

```text
p_i = 1 - exp(-lambda_i h)
```

and the CTMC side uses a changeable-only generator: a variable contributes an
off-diagonal rate only when it is unstable.

```bash
boolnet_random_walk/.venv/bin/python -m validation.ctmc
boolnet_random_walk/.venv/bin/python -m validation.plot_ctmc
```

Outputs:

- `results/v3/data-v3.csv`
- `results/v3/ctmc.pdf`

The data columns are `experiment, network, mode, param, param_value, K, stat,
value`. Only networks with `|B| <= 10` are used, where the dense matrix
exponential is tractable.

The one-step total variation scales as `Theta(h^2)` in all tested networks, so
the log-log slopes are approximately 2. The leading discrepancy comes from the
CTMC re-evaluating update functions at the destination state, while the raw
mixed weighted kernel applies one parallel leap evaluated at the source state.

## Inf/Fin monitor

`inf_monitor.py` evaluates `Inf(subspace)` on the Boolean-network backend.
`Fin` is not run separately: it is the same query with `GOOD` and `BAD`
swapped.

The monitor runs in `SamplingMode.ASYNC_UNIFORM`. For the small networks, AEON
attractors provide ground truth. The large networks have no attractor ground
truth and are used only to measure definitive verdicts and resource limits.

```bash
boolnet_random_walk/.venv/bin/python -m validation.inf_monitor
boolnet_random_walk/.venv/bin/python -m validation.plot_inf_monitor
boolnet_random_walk/.venv/bin/python -m validation.plot_inf_monitor_times
```

Useful options: `--small-only`, `--large-only`, `--networks ...`, `--quick`,
and `--no-cone`. The default groups subspaces by condition cone and reuses one
symbolic engine per group.

Outputs:

- `submitted/inf-monitor-all.csv`
- `submitted/inf-monitor-summary.csv`
- `submitted/fig/inf-monitor.pdf`
- `submitted/fig/inf-monitor-times-{small,large}.pdf`

In `inf-monitor-all.csv`, `start`, `pattern`, and `cone` use sorted-variable-name
order. `cone` is a full-width bitstring: `1` means the variable is in the
condition cone. It is blank for a terminal start state — one with no enabled
changeable variable, so no symbolic engine is built. `full` appears only under
`--no-cone`.

Small networks: `mammalian-cell-cycle`, `budding-yeast-cell-cycle`,
`pancreatic-cancer-reduced`, `merge-hematopoiesis`, and `tournier-apoptosis`.
Large networks: `immune-system`, `epithelial`, `breast-cancer-mdamb231`, and
`breast-cancer-bt549`.

Current results:

- Small networks: 816/816 definitive and all match the attractor verdict;
  expected/actual `GOOD` 165, `BAD` 402, `UGLY` 249.
- Large networks: 141/1262 definitive (`GOOD` 67, `BAD` 74); 1121 hit the BDD
  resource limit, all reported as `bdd-memory`.

Limitations:

- Only `Inf` is run; `Fin` is derived by swapping `GOOD` and `BAD`.
- Small-network cases use attractor representatives, not every state.
- Large-network results measure scalability, not correctness.
- The default symbolic budget is 1,000,000 BDD nodes, 10 s, 100,000 SCCs, and
  1,000,000 iterations. The script exposes `--max-nodes`, `--max-seconds`,
  `--max-sccs`, and `--max-iterations`.

The timing figures charge every case the full cone setup plus its own check:
`(time_ms + setup_ms) / 1000`. They are not cached or amortized timings.

## Three-tool trajectory-generation benchmark

`bench_maboss.py` measures the wall-clock time needed to generate 200
trajectories from the same fixed start state. Every tool writes its state
sequence to `/dev/null`. There is no occupancy or per-event normalization.

```bash
boolnet_random_walk/.venv/bin/python -m validation.bench_maboss
boolnet_random_walk/.venv/bin/python -m validation.bench_maboss --aggregate-only
boolnet_random_walk/.venv/bin/python -m validation.plot_bench_maboss
```

The first run builds two harnesses:

- `AssaBatch.java` loads the `.pbn` once and times the ASSA trajectory loop.
- `maboss_traj.cpp` calls the native MaBoSS engine and writes its event
  trajectory to `/dev/null`. The pinned `libMaBoSS` release is downloaded to
  `~/.cache/hoax-cmsb26`; set `MABOSS_TRAJ` to use an existing binary.

ASSA uses the same synchronous stuttering law as mixed weighted; MaBoSS is an
event-driven CTMC with one-variable events.

Protocol:

- `N = 200` trajectories per network and tool.
- Fixed start state for all tools.
- Simulated interval `T = 60.0`; step-based tools use `h = 0.1`, i.e. 600
  steps per trajectory.
- One timer surrounds the complete batch; `per_trajectory_s = total_s / 200`.
- Model load, JVM startup, and engine construction are excluded from the
  timed region.
- HOAX uses per-trajectory seeds `SEED_BASE + run`; MaBoSS uses one batch
  seed; ASSA is unseeded but starts from the same fixed state.

Outputs:

- `submitted/lazy-timing-all.csv`
- `submitted/lazy-timing-summary.csv`
- `submitted/fig/lazy-timing.pdf`

The raw columns are `network, tool, run, seed_first, seed_last,
n_trajectories, start_s0, total_s, per_trajectory_s, status`.

Current per-trajectory times, in seconds:

| network | mixed weighted | ASSA | MaBoSS |
| --- | ---: | ---: | ---: |
| `breast-cancer-bt549` | 1.36e-02 | 1.78e-01 | 1.18e-03 |
| `breast-cancer-mdamb231` | 1.39e-02 | 1.78e-01 | 1.21e-03 |
| `budding-yeast-cell-cycle` | 3.48e-03 | 8.40e-03 | 4.38e-04 |
| `epithelial` | 3.14e-02 | 4.52e-01 | 6.80e-03 |
| `immune-system` | 1.79e-02 | 3.61e-01 | 1.99e-03 |
| `mammalian-cell-cycle` | 1.81e-03 | 4.02e-03 | 2.14e-04 |
| `merge-hematopoiesis` | 2.22e-03 | 8.23e-03 | 1.39e-04 |
| `pancreatic-cancer-reduced` | 3.05e-03 | 1.08e-02 | 3.73e-04 |
| `tournier-apoptosis` | 2.39e-03 | 5.08e-03 | 2.07e-04 |

MaBoSS is `4.6-16.1x` faster per trajectory than mixed weighted. ASSA is
`2.1-20.2x` slower than mixed weighted and `18.8-181x` slower than MaBoSS.

Caveats:

- MaBoSS emits only actual event records; the two step-based tools also emit
  stutters. The benchmark does not compensate for this difference.
- ASSA is unseeded, so its exact trajectories are not byte-reproducible.
- A fresh checkout needs `javac` for the ASSA harness and `g++` for the MaBoSS
  harness. Both are compiled once and cached.

# Validation experiments

Validation experiments for the mixed weighted/CTMC law, the Inf/Fin monitor, and the
three-tool performance comparison.  The V3 script is exact and sampling-free;
the Inf/Fin benchmark uses AEON attractors as ground truth and HOAX's symbolic
monitor, with a large-network group that has no attractor ground truth.

## V3: pure CTMC (MaBoSS rates)

`ctmc.py` compares the raw (stuttering) mixed weighted kernel against a continuous-time
Markov chain whose per-variable rates are constant.  It sweeps a free small
horizon `h` rather than a firing probability, because the two processes pass
through a shared time scale.

The mixed weighted side is the raw kernel `unconditional_row` from `BNet.trel(..., stutter=True)`
with the exponential map

```
p_i = 1 - exp(-lambda_i h)
```

The CTMC side is the one-step law `exp(h Q)`, where the generator is
changeable-only (the MaBoSS convention with `rt_up = rt_down = lambda_i`, via
`Node.set_rate`: `rate_up = @logic ? rt_up : 0`, `rate_down = @logic ? 0 : rt_down`,
where `@logic` is `f_i(x)`):

```
q(x, x ^ i) = lambda_i   if f_i(x) != x_i
             = 0         otherwise
q(x, x)     = -sum_{i : f_i(x) != x_i} lambda_i
```

So a variable that is already at its target contributes nothing off-diagonal:
it can never fire, and there is no self-loop stutter from an at-target
variable.  This is exactly the structure the raw mixed weighted kernel exposes (its
`models` enumeration only fires changeable variables).

```sh
python -m validation.ctmc        # writes results/v3/data-v3.csv
python -m validation.plot_ctmc   # writes results/v3/ctmc.pdf
```

### What the comparison shows

Over the swept horizon the two laws agree to leading order and disagree at
`Theta(h^2)`, i.e. the log-log slope of the one-step TV against `h` is 2 for
every network in both the uniform and heterogeneous rate modes.  The real
source of the discrepancy is that the CTMC re-evaluates `f_i` between events
(the single-event law out of a state depends on the exit rate at the
*destination* state, `a(x ^ i)`, whereas the raw mixed weighted applies a single parallel
`2**k` leap evaluated once at the source state `x`).

The per-state TV splits by Hamming distance from the source:

```
TV(x) = 1/2 * (stay + single + multi)
```

where `stay` is the `y == x` coincidence, `single` the `|y xor x| == 1` single
flips, and `multi` everything at distance >= 2.  The mean components obey that
identity exactly; the `max_*` columns are per-state worst cases and do not sum
to `max_tv` (max of a sum is not the sum of maxima).

The quadratically-leading off-diagonal term is network-dependent.  For the
self-loop-free networks with more than two variables (`ring6`,
`mammalian-cell-cycle`) the
**multi** component dominates; for `tiny` and `toggle` (two variables, so the
only multi event is the two-flip) the **single** component is the larger or
equal to `multi`.  Whether the **stay** (diagonal) component is co-leading or
subdominant is a structural property of the network's update functions, and it
is exactly the distinction between a variable that is made stable by firing
and one that is not.

For a **self-loop-free** rule (`f_i` does not read `x_i`), firing a changeable
variable always leaves it stable at the destination: `f_i(x ^ i) = f_i(x)`, and
since `x_i` was unstable (`f_i(x) = 1 - x_i`) the new value satisfies
`(x ^ i)_i = f_i(x)`.  There is therefore no immediate two-step return-to-x
path, so `(Q^2)(x, x) = a(x)^2` exactly; for these rules `(Q^3)(x, x) = -a(x)^3`
as well, so `exp(h Q)(x, x) = exp(-a(x) h)` through third order.  The `stay`
discrepancy is therefore at least `Theta(h^4)` — exactly `Theta(h^4)` for
`mammalian-cell-cycle` (the network has four-step return paths but none
shorter), and even higher for
`ring6`, where returning to a state needs a full traversal of the six-ring
(measured `mean_stay ~ 10^-17` at small `h`).  Either way it is strongly
subdominant.

`tiny` is the deliberate counterexample: its rule `a = !a` (and `b = a & !b`)
has a **self-loop**, so firing `a` leaves it unstable again and a two-step
return-to-x path exists.  There `(Q^2)(x, x) > a(x)^2` and `stay` is
co-leading at `Theta(h^2)`.  This is why the diagonal is not *universally*
subdominant: the `stay` order is set by whether a fired variable can
immediately re-fire, which is exactly the self-regulating-variable case.

Taken together, the total one-step TV is `Theta(h^2)` for every network here,
independent of the `stay` order, so the figure's log-log slopes are ~2 for
`tiny`, `toggle`, `ring6` and `mammalian-cell-cycle` in both rate modes.
For the self-loop-free networks (`ring6`, `toggle`, `mammalian-cell-cycle`) the
diagonal is subdominant and
the TV is carried by the off-diagonal `single` and `multi` terms; for `tiny`,
the self-regulating rule makes `stay` co-leading at `Theta(h^2)` alongside
`single`, so there the diagonal discrepancy is a genuine part of the quadratic
TV rather than a higher-order remainder.

The slopes in the figure legends are fit on `h <= 0.01` for the `O(h^2)` curves
(`max`, `multi`, `single`); the subdominant `stay` curve is fit on the
noise-free window `0.005 <= h <= 0.05` instead, because its tiny-h values are
roundoff and would corrupt a `<= 0.01` fit.

`results/v3/data-v3.csv` has columns

| column | meaning |
| --- | --- |
| `experiment` | `ctmc` |
| `network` | benchmark name |
| `mode` | `uniform` (`lambda_i = 1`) or `hetero` (`lambda_i` from `hetero_weights`) |
| `param` | `h` (the horizon) |
| `param_value` | the swept value |
| `K` | `1` (one step / one horizon) |
| `stat` | `max`, `mean`, `max_stay`, `mean_stay`, `max_single`, `mean_single`, `max_multi`, `mean_multi` |
| `value` | the TV distance (all `max`/`mean` and `tv` are in `[0, 1]`) |

### Networks

Only `|B| <= 10` networks are used (`tiny`, `ring6`, `toggle`,
`mammalian-cell-cycle`).  The
CTMC reference needs the dense `exp(h Q)`, which is intractable for the
`2^12` state space of `tournier-apoptosis`; that network is not used in V3.

## Inf/Fin monitor evaluation

`inf_monitor.py` evaluates the three-valued `Inf(subspace)` monitor on the
Boolean-network backend.  `Fin` is the same query with `GOOD` and `BAD`
swapped, so only `Inf` is run; a `Fin` verdict is `GOOD <-> BAD`, with `UGLY`
and `INDETERMINATE` unchanged.

The evaluation uses single-bit asynchronous attractors as ground truth, so the
monitor is run with `SamplingMode.ASYNC_UNIFORM`.  The old occupancy,
convergence, and verdict case study (`maboss.py`) is retired.

The symbolic fallback is HOAX's monolithic projected transition BDD.  By default,
subspaces are grouped by their backward cone mask: one `SymbolicEngine` is
built per distinct cone, and its reachable set and bottom SCCs are cached for
all subspaces with that cone.  `--no-cone` instead builds one full-mask engine
per start.  The cache avoids recomputing reachability and SCCs per subspace;
on the large networks it also reuses the setup resource-limit result.

The variable-wise backend was evaluated and reverted: it did not turn any
large-network resource limit into a verdict and was substantially slower on
the small networks.  The cone grouping is independent of that backend and
uses the monolithic engine.

### Network groups

* **Small networks** -- `mammalian-cell-cycle`, `budding-yeast-cell-cycle`,
  `pancreatic-cancer-reduced`,
  `merge-hematopoiesis`, and `tournier-apoptosis`.  AEON's symbolic
  attractor analysis is cheap for these networks; the monitor is compared
  directly with the attractor classification.
* **Large networks** -- `immune-system`, `epithelial`,
  `breast-cancer-mdamb231`, and `breast-cancer-bt549`.  Attractor ground
  truth is not computed for these networks; these rows report only whether
  the monitor reaches a definitive verdict, and its time/resource-limit
  behaviour.

The benchmark metadata does **not** contain attractors.  AEON is used only to
supply them: free inputs are first materialised as identity rules, the network
is parsed with `BooleanNetwork.from_bnet(..., repair_graph=True)`, and
`Attractors.attractors` supplies the bottom SCCs.  For each start,
`Reachability.reach_fwd` keeps the reachable attractors.

### Ground truth

For one reachable bottom SCC and one subspace:

* disjoint from the subspace -> `BAD`;
* a fixed point inside the subspace -> `GOOD`;
* otherwise, if the SCC contains a cycle entirely outside the subspace ->
  `UGLY` (an infinite path can stop visiting the subspace);
* otherwise -> `GOOD` (every infinite path keeps returning).

Across several reachable SCCs: all `GOOD` -> `GOOD`, all `BAD` -> `BAD`, all
`UGLY` -> `UGLY`, otherwise `INDETERMINATE`.

### Cases

The small networks use two starts: representative states from the largest
attractors, with a deterministic transient state when a network has fewer than
two attractors.  The large networks use one deterministic non-fixed state.
Subspaces are all one-variable patterns and a seeded sample of widths 2/3/5.
Patterns are read in HOAX's sorted-variable-name order.

### Caching

By default, the symbolic engines are built once per distinct condition cone
and **lazily**: an engine is constructed only when a subspace with that cone
first falls back to the symbolic check.  Cone masks are cached by the
condition's required-variable set.  The first variable order tried is
**min-fill**; BFS and reverse BFS are fallbacks.  Each engine's reachable set
and bottom SCCs are reused by all subspaces with that cone; bottom SCCs are
computed lazily on the first verdict that needs them, and deterministic
BDD/SCC-budget failures are cached per engine.  The number of distinct cones is
reported in the summary's `cones` column.  After each cone group the transition
cells are released, so BDD managers do not accumulate across groups.
`--no-cone` falls back to one full-mask engine per start.

`time_ms` is the per-case check time, `setup_ms` is the one-time engine build
for that cone, and the summary reports `cones`, `setup_ms`, `case_ms`, and
`total_ms`.  If setup hits a resource limit, the same non-verdict is reused for
every symbolic case with that cone; cheap-rule and terminal verdicts are still
decided individually.

The small-network ground truth caches subspace BDDs and per-attractor
outside-cycle results.  That is validation setup, not verdict timing.

### Results

The current data contain 816 small-network cases and 1262 large-network
cases.

* **Small networks:** 816/816 definitive, all matching the attractor verdict;
  no resource limits.  Expected/actual: `GOOD` 165, `BAD` 402, `UGLY` 249.
* **Large networks:** 141/1262 definitive (`GOOD` 67, `BAD` 74); 1121 hit a
  resource limit.  In this run every one of them was `bdd-memory`.  The
  definitive rate ranges from 0% (`epithelial`) to 27% (`immune-system`).

The small-network group is the correctness result; the large-network group is
the scalability result, not a correctness comparison.

### Commands

```sh
boolnet_random_walk/.venv/bin/python -m validation.inf_monitor
boolnet_random_walk/.venv/bin/python -m validation.plot_inf_monitor
boolnet_random_walk/.venv/bin/python -m validation.plot_inf_monitor_times
```

Use `--small-only`, `--large-only`, `--networks ...`, or `--quick` for
smaller runs.  `--small-only` selects the small networks and `--large-only`
the large networks.  `--no-cone` disables per-condition cone
grouping and uses one full-mask engine per start.  Outputs are
`submitted/data-inf-monitor.csv`, `submitted/inf-monitor-summary.csv`,
`submitted/fig/inf-monitor.pdf`, and
`submitted/fig/inf-monitor-times-{small,large}.pdf`.

The outcome figure is a row-normalized heatmap: rows are networks, columns are
monitor outcomes (`Good`, `Bad`, `Ugly`, `Resource Limit`, and any
non-verdict reasons present), cell colour is the share of cases, and the text shows the
share and raw count.  Small and large networks are separated by a rule.  The
colormap is Viridis.

The timing figures are box plots of **per-case monitor time as if every case
were computed separately**, in seconds, split into small and large networks.
Each case is charged the full symbolic engine build for its cone (`setup_ms`)
plus its own check (`time_ms`):

```
(time_ms + setup_ms) / 1000
```

This is deliberately not a cached or amortized cost: every case in the same
engine group pays the same full setup.  A case in a terminal group (empty
`cone`) has no engine setup and is timed by its check alone.  The x-axis is
logarithmic and shared within each figure.  All cases are included, including
cases that hit a resource limit: the large-network boxes contain all 1262
cases, of which 141 are decided and 1121 are resource-limited (all `bdd-memory`
in the current data).  Black dots are individual cases outside the 1.5x
interquartile-range whiskers.  Because every case in a group pays the same full
setup, the dominant group creates a point mass and the box can collapse; the
dots are cases from groups with different setup costs, plus small timing
variation within a group.  Cases below the data's 0.001 ms resolution are
clamped to `5e-7` seconds for the logarithmic axis.  Each data row records the
symbolic budget in the `budget` column; `status` is one of `decided`,
`inconclusive`, `indeterminate`, `resource-limit`, or `backend-unavailable`,
and a resource-limit row also records the specific `resource` and `detail`.

### Limitations

* Only `Inf` is run; `Fin` is derived by flipping `GOOD`/`BAD`.
* The small-network group uses attractor representatives, not every state.
* The large networks have no ground truth; their rows report only definitive
  versus resource-limited outcomes.
* The BDD budget is HOAX's default: 1,000,000 BDD nodes, 10 s, 100,000
  SCCs, and 1,000,000 iterations.  The monitor now reports the exact resource:
  `time`, `bdd-nodes`, `bdd-memory`, `sccs`, or `iterations`.  All 1121 current
  large-network limits are `bdd-memory`.  The script exposes `--max-nodes`,
  `--max-seconds`, `--max-sccs`, and `--max-iterations`.  A 10M-node / 1M-SCC
  pilot did not turn the large-network limits into verdicts; it only increased
  the cost of a failed check from about 0.4 s to about 5 s.
* `|B|` is the state width, including free inputs (e.g. 164 for `immune-system`).

## 3-tool CTMC: per-unit cost of mixed weighted vs MaBoSS and ASSA-PBN

`bench_maboss.py` compares the wall-clock cost per unit of work for the
mixed weighted kernel, ASSA-PBN, and MaBoSS on the same stuttering law.  Only
the mixed weighted sampler (`mixed-weighted`) is reported.

```sh
boolnet_random_walk/.venv/bin/python -m validation.bench_maboss
boolnet_random_walk/.venv/bin/python -m validation.bench_maboss --aggregate-only
boolnet_random_walk/.venv/bin/python -m validation.plot_bench_maboss
```

`--aggregate-only` rebuilds `submitted/lazy-timing-summary.csv` from the existing
raw observations without rerunning the benchmark.

The benchmark runs on all nine benchmark networks.  Use `--networks NAME ...`
to select a subset and `--quick` for a fast smoke test.  For networks with
`|B| > 12`, the exact expected-event count is replaced by a Gillespie
Monte-Carlo estimate.  `submitted/lazy-timing-all.csv` contains one row
per timing observation: 200 ASSA pairs and 200 mixed-weighted trajectories per
network, plus one MaBoSS batch row per network.  The raw `seed` column reports
the HOAX per-trajectory seed or MaBoSS batch seed; ASSA is unseeded and leaves it
blank.  `submitted/lazy-timing-summary.csv` is aggregated from those
observations to one row per (network, tool) with `mixed-weighted`, `assa`, and
`maboss`.

All three samplers realise the same stuttering law (rates `lambda_i = 1`,
horizon `h = 0.1`, time `t = 60.0`, so `k = 600` mixed weighted steps) from the same start
state.  They differ in what one update event does:

* **mixed weighted** -- `BnetRunner` with `SamplingMode.STUTTERING` and
  `p_i = 1 - exp(-lambda_i h)`.  A *step* is one parallel leap over the
  horizon: it fires any subset of the currently unstable variables, or none.
  The no-event branch tests the stutter mass `exp(-a(x)h)` first and only runs
  the conditioned inverse-CDF descent on the event branch.

* **MaBoSS** -- the native continuous-time simulator realises the same CTMC as
  a genuine single-event process: each *event* flips one variable and advances
  time by an exponential amount.  MaBoSS batches `sample_count` trajectories
  and returns their occupancy at time `t`; the Python API does not expose a
  per-trajectory event count, so the number of events used to normalise its
  wall-clock is the exact CTMC expected number of jumps,
  `E[#events] = int_0^t E[exit_rate(X_s)] ds`, computed here from the same
  `exp(s Q)` object used by :mod:`validation.ctmc`.  For networks with
  `|B| > 12`, the dense `exp(s Q)` object is intractable and the event count is
  estimated by a Gillespie Monte Carlo instead.

* **ASSA-PBN** -- a native Java probabilistic-Boolean-network simulator.  The
  benchmark writes the weighted `.pbn` on the fly with the *same* stuttering
  law: each gene `v` gets predictor functions `p_v : f_v` (selection
  probability `p_v = 1 - exp(-lambda_v h)`) and `1 - p_v : v` (hold its current
  value), under `type=synchronous` updates.  ASSA's `-sim` mode exports one
  trajectory.  Each timed run is paired with a zero-step run on the same
  `.pbn`; the zero-step time is subtracted as JVM/model-load startup.

**No monitoring in the timed region.**  The mixed weighted sampler never checks the
monitored subspace while its timer is running: final states are recorded
during the run and the membership test is applied after the timer stops.  The
per-unit calibration disables monitoring entirely.  MaBoSS's occupancy
post-processing is likewise outside its timed `sim.run()`/output region.

**Shared write protocol.**  The wall-timing harness discards every walker's
stdout, so each tool emits one state per step with no consumer.  The benchmark
mirrors that: `mixed_weighted_runs` writes `format_state` per step to `/dev/null`
exactly as `hoaxbn` does, ASSA's `-sim` trajectory is sunk to `/dev/null`, and
MaBoSS writes its per-tick `probtraj`/`fp`/`run` output tables to `/dev/null`.
The two trajectory exporters therefore pay a per-event export; MaBoSS pays a
coarser per-tick export (its in-process C-extension exposes no per-event
trajectory -- `display_traj` is a no-op there), which is a genuine ~20% add-on
to a run.

**Shared start.**  ASSA's `-sim` CLI always starts from a *random* state and
cannot be told which state to start from.  The benchmark therefore runs ASSA
first, reads the sampled initial state `s0` from its trajectory, and hands `s0`
to the mixed weighted and MaBoSS, so every tool starts from the same state.  `s0`
is recorded in the output (`start_s0`).  Because ASSA is unseeded, `s0` changes
from run to run; the per-unit-cost ratios are robust to this, but the exact
occupancy values are not byte-reproducible.  ASSA's CLI cannot produce `N`
trajectories from a fixed start, so it is a per-unit-cost and law-parity
comparator only.

### What the comparison shows

Every pair uses exactly **N = 200 trajectories**.  Hbs and MaBoSS run those
200 trajectories in one in-process batch.  ASSA runs 200 pairs of
invocations: one zero-step invocation and one 600-step invocation per pair.
The zero-step times are summed and subtracted from the 600-step total; the
result is divided by the number of variable flips across the 200 trajectories.
The per-observation `startup_s`, `adjusted_s`, `events`, and `per_event_s`
are in `submitted/lazy-timing-all.csv`; the aggregate file is recomputed
from it.

| network | mixed weighted (s/event) | ASSA (s/event) | MaBoSS (s/event) |
| --- | ---: | ---: | ---: |
| `breast-cancer-bt549` | 6.24e-05 | 1.20e-03 | 9.62e-06 |
| `breast-cancer-mdamb231` | 7.95e-05 | 2.03e-03 | 9.38e-06 |
| `budding-yeast-cell-cycle` | 1.77e-05 | 2.36e-04 | 5.33e-06 |
| `epithelial` | 5.11e-05 | 1.21e-03 | 2.33e-05 |
| `immune-system` | 1.39e-04 | 2.40e-03 | 2.23e-05 |
| `mammalian-cell-cycle` | 1.03e-04 | 5.12e-04 | 9.82e-06 |
| `merge-hematopoiesis` | 3.40e-05 | 6.01e-04 | 2.78e-06 |
| `pancreatic-cancer-reduced` | 1.88e-05 | 2.95e-04 | 3.61e-06 |
| `tournier-apoptosis` | 1.78e-04 | 4.11e-04 | 1.15e-05 |

MaBoSS is `2.2-16x` cheaper per event than mixed weighted.  ASSA is
`2-26x` more expensive than mixed weighted per event; its estimate remains
startup-dominated because even a 600-step ASSA trajectory is short compared
with the JVM/model-load cost.  The paired zero-step subtraction removes the
startup, but the remaining adjusted time is still small.

A mixed weighted *step* is a parallel leap and is a different unit from one
event; `per_step_s` is not part of this table.

### Caveats

* **Python vs native.**  The mixed weighted sampler is the reference Python
  implementation; MaBoSS is an optimised native library.  The benchmark
  quantifies prototype overhead, not an optimised mixed weighted
  implementation.
* **No-event branch is law-exact and benchmark-local.**  The `mixed-weighted`
  sampler lives in this directory and is validated against the exact raw
  stuttering one-step law: the one-step total-variation between the mixed
  weighted kernel and the exact row `unconditional_row` is below the
  200,000-sample Monte-Carlo noise (`~0.001-0.002`) on both networks.  It
  reuses the runner's cached changeable set so the sampler does not re-scan the
  network each step.
* **`step` vs `event`.**  A mixed weighted step and a MaBoSS event are not the same unit
  of work (one is a time quantum, the other a single jump), so the per-step /
  per-event columns are reported side by side and the per-event and
  per-simulated-time aggregates are the honest comparisons.
* **Event-count normalisation.**  MaBoSS does not report a per-trajectory
  event count, so its per-event cost is wall-clock divided by the *exact* CTMC
  expected jump count, not a measured average.
* **Time alignment.**  MaBoSS records occupancy at the last tick before
  `max_time`, so the benchmark sets `max_time = t + h` to put a tick exactly
  at `t`; the extra `h` fraction of simulated time is a small, constant
  overhead on the MaBoSS side.
* **`CycD` dichotomy / free inputs.**  The cell-cycle free input `v_CycD` is
  materialised as the self-loop `v_CycD, v_CycD` (a constant node) for the
  MaBoSS bnet, matching hoax's parser.
* **ASSA shared start / reproducibility.**  ASSA's `-sim` samples a fresh
  random initial state and cannot be told a start, so the benchmark adopts that
  state as the shared start for every tool (recorded as `start_s0` in the data
  files).  Because ASSA is unseeded, the start -- and hence the exact occupancy
  values -- changes run to run; the per-unit-cost ratios are stable.  A
  fixed-point sample (no unstable variable) is rejected and resampled.
* **Per-step export dominates the two CLI tools.**  ASSA's `-sim` writes the
  complete per-step state vector to stdout and the output file; `mixed_weighted_batch`
  writes `format_state` per step to `/dev/null`, matching `hoaxbn` under the
  wall-timing harness.  Redirecting to `/dev/null` removes the destination but
  not the formatting/write inside the process, so it stays in the timed region
  and dominates.  MaBoSS pays a coarser per-tick export (its `probtraj` table,
  `~20%` of a run); its in-process C-extension exposes no per-event trajectory
  (`display_traj` is a no-op there), so there is no per-event stream to charge.

## Conventions

* A fixed point is absorbing in the stutter-free chain; it is excluded from
  the per-state TV statistics (its conditional kernel is undefined).
* The stutter-free chain conditions on at least one variable firing, so the
  `p -> 0` limit is the asynchronous kernel with weights `p_i / sum(p)`.
* The raw (stuttering) kernel is the relevant object for the CTMC / MaBoSS
  comparison in V3.
* V3 always reports `max` and `mean` as total-variation distances in `[0, 1]`;
  it does not report a `leading_*` coefficient, since the leading term of the
  V3 TV is the `Theta(h^2)` multi-event coefficient (a number, not a signed
  TV-like quantity) and the straight `max`/`mean` columns already capture the
  `[0, 1]`-bounded distance.

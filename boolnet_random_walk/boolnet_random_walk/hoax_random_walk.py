"""Random walk over a Boolean network using hoax's BN backend.

Same CLI/output shape as the other ``*_random_walk.py`` walkers in this
package: ``python -m boolnet_random_walk.hoax_random_walk <network.bnet>
<bound>``. States are printed as bit strings in sorted-variable order and a
``hoaxbn,<network>,<steps>,<elapsed>`` summary is printed to stderr.

The default walk is stutter-free PrGA.  ``--stutter`` selects the stuttering
PrGA kernel, ``--async`` selects one uniformly chosen unstable variable per
step, and ``--async-weighted`` selects one unstable variable with probability
proportional to the effective firing weights.  The summary label reflects the
actual mode after any fallback (for example, ``--async-weighted`` without
non-default weights falls back to ``hoaxbn-async``).

``--weight KEY=VALUE`` (``-wKEY=VALUE``) overrides the firing weight of a
variable and may be repeated.  Weight overrides are applied on top of the
flip driver's bias; unspecified variables keep the driver value (0.5 by
default).  With ``--async`` the weights are unused and rejected.

Environment variables:
  HOAX_SEED    PRNG seed (default: a random per-process seed, like hoax)

Requires the ``bnets`` branch of hoax (``hoax.bnet``), not the pinned
``sympy`` revision used by the rest of the replication package.
"""
import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from hoax.bnet import parse_bnet_file
from hoax.bnet_runner import (BnetRunner, SamplingMode, format_state,
                              parse_weight_specs)
from hoax.drivers import RandomDriver
from hoax.util import PRG_DEFAULT_SEED, PRG_SEED

from .util import printout

MODE_LABELS = {
    SamplingMode.STUTTER_FREE: "hoaxbn",
    SamplingMode.STUTTERING: "hoaxbn-stutter",
    SamplingMode.ASYNC_UNIFORM: "hoaxbn-async",
    SamplingMode.ASYNC_WEIGHTED: "hoaxbn-async-weighted",
}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Random walk over a Boolean network using hoax's BN backend.")
    parser.add_argument("bnet", type=Path, help="Boolean network (.bnet).")
    parser.add_argument("bound", type=int, help="Maximum number of steps.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--mode", choices=[mode.value for mode in SamplingMode],
        help="Sampling mode (default: stutter-free).")
    modes.add_argument(
        "--stutter", dest="mode", action="store_const",
        const=SamplingMode.STUTTERING.value,
        help="Allow steps in which no variable updates (stuttering PrGA).")
    modes.add_argument(
        "--async", dest="mode", action="store_const",
        const=SamplingMode.ASYNC_UNIFORM.value,
        help="Flip one uniformly chosen unstable variable per step.")
    modes.add_argument(
        "--async-weighted", dest="mode", action="store_const",
        const=SamplingMode.ASYNC_WEIGHTED.value,
        help="Flip one unstable variable with probability proportional "
             "to its effective weight.")
    parser.add_argument(
        "-w", "--weight", action="append", default=[], metavar="KEY=VALUE",
        help="Override a firing weight (repeatable; default: driver bias, "
             "or 0.5). Example: -wCycD=0.1 --weight CycE=0.2")
    parser.set_defaults(mode=SamplingMode.STUTTER_FREE.value)
    args = parser.parse_args(argv)

    fname, bound = args.bnet, args.bound
    if bound < 1:
        parser.error("bound must be at least 1")
    mode = SamplingMode(args.mode)
    seed = int(os.environ.get("HOAX_SEED", PRG_DEFAULT_SEED))
    PRG_SEED(seed)

    tic = datetime.now()
    net = parse_bnet_file(fname)
    try:
        weights = parse_weight_specs(args.weight, net.names)
    except ValueError as e:
        parser.error(str(e))
    if mode is SamplingMode.ASYNC_UNIFORM and weights:
        parser.error("--weight is not used by --async (uniform)")

    try:
        runner = BnetRunner(
            net, RandomDriver(list(net.names)), mode=mode, weights=weights)
    except ValueError as e:
        parser.error(str(e))
    runner.init()

    x = 0
    for x in range(1, bound + 1):
        sys.stdout.write(format_state(net, runner.state) + "\n")
        if runner.is_steady(runner.state):
            print("Reached a steady state.")
            break
        runner.step()
    else:
        print("Bound reached.")
    toc = datetime.now()
    printout(MODE_LABELS[runner.mode], Path(fname), x, toc - tic)


if __name__ == "__main__":
    main()

"""Random walk over a Boolean network using hoax's BN backend.

Same CLI/output shape as the other ``*_random_walk.py`` walkers in this
package: ``python -m boolnet_random_walk.hoax_random_walk <network.bnet>
<bound>``. States are printed as bit strings in sorted-variable order and a
``hoaxbn,<network>,<steps>,<elapsed>`` summary is printed to stderr.

The default walk is stutter-free mixed weighted.  ``--async`` selects one
uniformly chosen unstable variable per step.  The summary label reflects the
selected mode.

Environment variables:
  HOAX_SEED    PRNG seed (default: a random per-process seed, like hoax)

Requires the ``bnets`` branch of hoax (``hoax.bnet``).
"""
import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from hoax.bnet import parse_bnet_file
from hoax.bnet_runner import BnetRunner, SamplingMode, format_state
from hoax.drivers import RandomDriver
from hoax.util import PRG_DEFAULT_SEED, PRG_SEED

from .util import printout

MODE_LABELS = {
    SamplingMode.STUTTER_FREE: "hoaxbn",
    SamplingMode.ASYNC_UNIFORM: "hoaxbn-async",
}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Random walk over a Boolean network using hoax's BN backend.")
    parser.add_argument("bnet", type=Path, help="Boolean network (.bnet).")
    parser.add_argument("bound", type=int, help="Maximum number of steps.")
    parser.add_argument(
        "--async", dest="mode", action="store_const",
        const=SamplingMode.ASYNC_UNIFORM.value,
        help="Flip one uniformly chosen unstable variable per step.")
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
    runner = BnetRunner(net, RandomDriver(list(net.names)), mode=mode)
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

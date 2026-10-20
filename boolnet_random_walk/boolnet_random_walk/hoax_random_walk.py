"""Random walk over a Boolean network using hoax's BN backend.

Same CLI/output shape as the other ``*_random_walk.py`` walkers in this
package: ``python -m boolnet_random_walk.hoax_random_walk <network.bnet>
<bound>``. States are printed as bit strings in sorted-variable order and a
``hoaxbn,<network>,<steps>,<elapsed>`` summary is printed to stderr.

Environment variables:
  HOAX_SEED    PRNG seed (default: a random per-process seed, like hoax)

Requires the ``bnets`` branch of hoax (``hoax.bnet``), not the pinned
``sympy`` revision used by the rest of the replication package.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

from hoax.bnet import parse_bnet_file
from hoax.bnet_runner import BnetRunner, format_state
from hoax.drivers import RandomDriver
from hoax.util import PRG_DEFAULT_SEED, PRG_SEED

from .util import parse_args, printout


def main():
    fname, bound = parse_args()
    seed = int(os.environ.get("HOAX_SEED", PRG_DEFAULT_SEED))
    PRG_SEED(seed)

    tic = datetime.now()
    net = parse_bnet_file(fname)
    runner = BnetRunner(net, RandomDriver(list(net.names)))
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
    printout("hoaxbn", Path(fname), x, toc - tic)


if __name__ == "__main__":
    main()

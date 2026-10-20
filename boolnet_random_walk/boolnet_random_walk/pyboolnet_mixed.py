import sys
from datetime import datetime
from pathlib import Path

from pyboolnet.file_exchange import bnet2primes
from pyboolnet.state_space import random_state
from pyboolnet.state_transition_graphs import (random_successor_mixed,
                                               successor_synchronous)

from .util import parse_args, printout, seed_from_env


def main():
    fname, bound = parse_args()
    seed_from_env()

    tic = datetime.now()
    primes = bnet2primes(fname)
    s = random_state(primes)
    for x in range(1, bound+1):
        for v in s.values():
            sys.stdout.write(str(v))
        sys.stdout.write("\n")
        if successor_synchronous(primes, s) == s:
            print("Reached a steady state.")
            break
        s = random_successor_mixed(primes, s)
    else:
        print("Bound reached.")
    toc = datetime.now()
    printout("pyboolnet", Path(fname), x, toc - tic)


if __name__ == "__main__":
    main()

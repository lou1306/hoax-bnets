import sys
from datetime import datetime
from pathlib import Path

import fastrand
from pyboolnet.file_exchange import bnet2primes
from pyboolnet.state_space import random_state
from pyboolnet.state_transition_graphs import (successor_synchronous,
                                               random_successor_mixed, successors_asynchronous)

from .util import parse_args, seed_from_env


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
            print("Reached a steady state.", file=sys.stderr)
            break
        s = random_successor_mixed(primes, s)
    else:
        print("Bound reached.", file=sys.stderr)
    toc = datetime.now()
    print(f"boolnet,{Path(fname).stem},{x},{toc - tic}", file=sys.stderr)

if __name__ == "__main__":
    main()

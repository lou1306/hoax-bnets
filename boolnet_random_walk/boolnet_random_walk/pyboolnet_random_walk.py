from datetime import datetime
from pathlib import Path
import sys

import fastrand
from pyboolnet.file_exchange import bnet2primes
from pyboolnet.state_space import random_state
from pyboolnet.state_transition_graphs import successors_asynchronous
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
        successors = successors_asynchronous(primes, s)
        if not successors:
            print("Reached a deadlock state.")
            break
        elif len(successors) == 1 and successors[0] == s:
            print("Reached a steady state.")
            break
        s = successors[fastrand.pcg32bounded(len(successors))]
    else:
        print("Bound reached.")
    toc = datetime.now()
    printout("pyboolnet-async", Path(fname), x, toc - tic)

if __name__ == "__main__":
    main()

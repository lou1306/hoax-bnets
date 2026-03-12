import sys

import fastrand
from pyboolnet.file_exchange import bnet2primes
from pyboolnet.state_space import random_state
from pyboolnet.state_transition_graphs import successors_asynchronous
from .util import parse_args


def main():
    fname, bound = parse_args()

    primes = bnet2primes(fname)
    s = random_state(primes)
    for x in range(bound):
        for v in s.values():
            sys.stdout.write(str(v))
        sys.stdout.write("\n")
        successors = successors_asynchronous(primes, s)
        if not successors:
            print(f"Reached a deadlock state.\n(count={x})", file=sys.stderr)
            break
        elif len(successors) == 1 and successors[0] == s:
            print(f"Reached a steady state.\n(count={x})", file=sys.stderr)
            break
        s = successors[fastrand.pcg32bounded(len(successors))]
    else:
        print(f"Bound reached.\n(count={bound})", file=sys.stderr)


if __name__ == "__main__":
    main()

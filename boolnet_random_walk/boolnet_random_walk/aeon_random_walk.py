from datetime import datetime
from pathlib import Path
from random import choice
import sys
from biodivine_aeon import BooleanNetwork, AsynchronousGraph

from .util import parse_args, printout, seed_from_env


def main():
    fname, bound = parse_args()
    seed_from_env()

    tic = datetime.now()
    bn = BooleanNetwork.from_file(fname)
    sorted_names = sorted(bn.variable_names())

    s = {name: choice([True, False]) for name in sorted_names}
    graph = AsynchronousGraph(bn)
    space = graph.mk_subspace(s)
    for x in range(1, bound+1):
        sys.stdout.write("".join("1" if s[x] else "0" for x in sorted_names))
        sys.stdout.write("\n")
        space = graph.post(space)

        if space.is_empty():
            print("Reached a deadlock state.")
            break

        prova = list(space.items())
        new_state = choice(prova)[1].to_named_dict()

        # new_state: dict = next(space.sample_items(retained_variables=sorted_names))[1].to_named_dict()
        if space.is_singleton() and new_state == s:
            print("Reached a steady state.")
            break
        s = new_state
        space = graph.mk_subspace(s)
    else:
        print("Bound reached.")
    toc = datetime.now()
    printout("aeon", Path(fname), x, toc - tic)


if __name__ == "__main__":
    main()

from datetime import datetime
from pathlib import Path
from random import choice
import sys
from biodivine_aeon import BooleanNetwork, AsynchronousGraph

from .util import parse_args, seed_from_env


def main():
    fname, bound = parse_args()
    seed_from_env()

    tic = datetime.now()
    bn = BooleanNetwork.from_file(fname)
    sorted_names = sorted(bn.variable_names())

    s = {name: choice([True, False]) for name in sorted_names}
    graph = AsynchronousGraph(bn)
    for x in range(1, bound+1):
        sys.stdout.write("".join("1" if s[x] else "0" for x in sorted_names))
        sys.stdout.write("\n")
        space = graph.post(graph.mk_subspace(s))
        if space.is_empty():
            print("Reached a deadlock state.", file=sys.stderr)
            break

        new_state: dict = next(space.sample_items())[1].to_named_dict()
        if space.is_singleton() and new_state == s:
            print("Reached a steady state.", file=sys.stderr)
            break
        s = new_state
    else:
        print("Bound reached.", file=sys.stderr)
    toc = datetime.now()
    print(f"aeon,{Path(fname).stem},{x},{toc - tic}", file=sys.stderr)


if __name__ == "__main__":
    main()

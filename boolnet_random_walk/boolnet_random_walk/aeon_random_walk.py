from random import choice
import sys
from biodivine_aeon import BooleanNetwork, AsynchronousGraph

from .util import parse_args


def main():
    fname, bound = parse_args()

    bn = BooleanNetwork.from_file(fname)
    sorted_names = sorted(bn.variable_names())

    s = {name: choice([True, False]) for name in sorted_names}
    graph = AsynchronousGraph(bn)
    space = graph.mk_subspace(s)
    for x in range(bound):
        sys.stdout.write("".join("1" if s[x] else "0" for x in sorted_names))
        sys.stdout.write("\n")
        space = graph.post(space)
        if space.is_empty():
            print(f"Reached a deadlock state.\n(count={x})", file=sys.stderr)
            break

        new_state: dict = next(space.sample_items())[1].to_named_dict()
        # print(new_state, s, sep="\n")
        input
        if space.is_singleton() and new_state == s:
            print(f"Reached a steady state.\n(count={x})", file=sys.stderr)
            break
        s = new_state
    else:
        print(f"Bound reached.\n(count={bound})", file=sys.stderr)


if __name__ == "__main__":
    main()

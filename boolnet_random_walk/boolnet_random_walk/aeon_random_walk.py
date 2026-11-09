"""Asynchronous random walk using AEON's ``AsynchronousGraph``.

Each step finds the unstable variables with ``var_can_post``, chooses one
uniformly, and computes only that variable's successor with ``var_post``.
This preserves the asynchronous law while avoiding the full ``post`` set,
which dominates the cost on large networks.
"""
import sys
from datetime import datetime
from pathlib import Path

import fastrand
from biodivine_aeon import BooleanNetwork, AsynchronousGraph

from .util import parse_args, printout, seed_from_env, stdout_is_devnull


def load_network(fname: str, repair_graph: bool = False) -> BooleanNetwork:
    """Load a network, freezing unregulated .bnet inputs as self-loops.

    AEON treats variables that occur only on the right-hand side of a .bnet
    file as free inputs.  A free input makes every post() subspace quantify
    over all of its assignments, which can make the successor set enormous.
    hoax's .bnet parser instead keeps such variables at their current value;
    do the same here so the two walkers are comparable.

    ``repair_graph`` asks AEON to infer a consistent regulatory graph from
    the update functions.  This is needed for .bnet models whose source
    annotations mark regulations as non-essential: .bnet cannot store that
    information, and AEON otherwise rejects the inferred graph.
    """
    path = Path(fname)
    if path.suffix.lower() != ".bnet":
        return BooleanNetwork.from_file(fname)

    text = path.read_text()
    bn = BooleanNetwork.from_bnet(text, repair_graph=repair_graph)
    inputs = [bn.get_variable_name(v) for v in bn.inputs()]
    if not inputs:
        return bn

    defined = {
        line.split(",", 1)[0].strip()
        for line in text.splitlines()
        if "," in line
    }
    to_freeze = [name for name in inputs if name not in defined]
    if not to_freeze:
        return bn

    # An explicit identity update keeps the input fixed while still letting
    # AEON classify it as an input (identity inputs are inputs by definition).
    text = (
        text.rstrip()
        + "\n"
        + "\n".join(f"{name},{name}" for name in to_freeze)
        + "\n"
    )
    return BooleanNetwork.from_bnet(text, repair_graph=repair_graph)


def main():
    fname, bound = parse_args()
    seed_from_env()

    tic = datetime.now()
    bn = load_network(fname)
    try:
        graph = AsynchronousGraph(bn)
    except RuntimeError as exc:
        # .bnet cannot represent non-essential regulations.  If AEON rejects
        # the graph inferred from the update functions, infer a valid graph
        # from the functions instead of losing the benchmark.
        if (Path(fname).suffix.lower() != ".bnet"
                or "No update functions satisfy given constraints" not in str(exc)):
            raise
        bn = load_network(fname, repair_graph=True)
        graph = AsynchronousGraph(bn)

    sorted_names = sorted(bn.variable_names())
    variables = list(graph.network_variables())
    s = {name: bool(fastrand.pcg32bounded(2)) for name in sorted_names}
    space = graph.mk_subspace(s)

    def advance(state, subspace):
        # AEON has no single "unstable variables" call, but `var_can_post`
        # gives the subset of states where one variable has a successor.
        # On a singleton state this is exactly the unstable-variable set.
        unstable = [var for var in variables
                    if not graph.var_can_post(var, subspace).is_empty()]
        if not unstable:
            return None

        # One uniformly chosen unstable variable: this is the asynchronous
        # law, but only that variable's post is computed instead of the full
        # `graph.post(space)` set.
        var = unstable[fastrand.pcg32bounded(len(unstable))]
        successors = graph.var_post(var, subspace)
        if successors.is_empty():
            return None

        seed = fastrand.pcg32() | (fastrand.pcg32() << 32)
        sample = next(
            successors.sample_items(
                retained_variables=sorted_names,
                seed=seed,
            )
        )
        next_state = sample[1].to_named_dict()
        return next_state, graph.mk_subspace(next_state)

    if stdout_is_devnull():
        for x in range(1, bound+1):
            advanced = advance(s, space)
            if advanced is None:
                break
            s, space = advanced
    else:
        for x in range(1, bound+1):
            sys.stdout.write(
                "".join("1" if s[name] else "0" for name in sorted_names))
            sys.stdout.write("\n")
            advanced = advance(s, space)
            if advanced is None:
                # AEON's asynchronous post only contains updates that change
                # the state, so a fixed point has no outgoing edge.  In a
                # total .bnet model this is a steady state, not a deadlock.
                print("Reached a steady state.")
                break
            s, space = advanced
        else:
            print("Bound reached.")
    toc = datetime.now()
    printout("aeon", Path(fname), x, toc - tic)


if __name__ == "__main__":
    main()

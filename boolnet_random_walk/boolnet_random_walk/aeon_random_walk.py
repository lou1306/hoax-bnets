import sys
from datetime import datetime
from pathlib import Path
from random import choice, getrandbits

from biodivine_aeon import BooleanNetwork, AsynchronousGraph

from .util import parse_args, printout, seed_from_env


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
    s = {name: choice([True, False]) for name in sorted_names}
    space = graph.mk_subspace(s)
    for x in range(1, bound+1):
        sys.stdout.write("".join("1" if s[x] else "0" for x in sorted_names))
        sys.stdout.write("\n")
        space = graph.post(space)

        if space.is_empty():
            # AEON's asynchronous post only contains updates that change the
            # state, so a fixed point has no outgoing edge.  In a total .bnet
            # model this is a steady state, not a deadlock.
            print("Reached a steady state.")
            break

        # Sample instead of materialising the whole post subspace: models with
        # inputs can have billions of successors.  Seed the sampler from the
        # walk RNG so WALK_SEED still makes runs reproducible.
        sample = next(
            space.sample_items(
                retained_variables=sorted_names,
                seed=getrandbits(64),
            )
        )
        new_state = sample[1].to_named_dict()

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

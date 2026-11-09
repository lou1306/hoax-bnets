import sys
from pathlib import Path
from urllib.parse import quote

# from pyboolnet.file_exchange import bnet2primes
from bnet2hoa.bnet import bnet2sympy
from networkit import Graph
from networkit.centrality import Betweenness
import sympy

from .names import canonical_from_path

BIODIVINE_BASE = (
    "https://github.com/sybila/biodivine-boolean-models/tree/main/models")
PYBOOLNET_TOURNIER = (
    "https://github.com/hklarner/pyboolnet/tree/master/"
    "pyboolnet/repository/tournier_apoptosis")


def name_of(file: str) -> str:
    return canonical_from_path(file)


def provenance_of(file: str) -> str:
    """Return the upstream benchmark directory for a ``.bnet`` file."""
    directory = Path(file).parent.name
    if directory == "tournier_apoptosis":
        return PYBOOLNET_TOURNIER
    if directory.startswith("[id-"):
        return f"{BIODIVINE_BASE}/{quote(directory, safe='')}"
    return ""


def main():
    if len(sys.argv) < 2:
        print("Usage: bnet_stats <file1.bnet> [<file2.bnet> ...]")
        sys.exit(1)

    files = sorted(sys.argv[1:], key=name_of)
    print("name,variables,inputs,avg_degree,max_degree,avg_betweenness,"
          "max_betweenness,provenance")

    for file in files:
        functions, symbols = bnet2sympy(file)
        # Inputs are either free symbols (right-hand side only, no update
        # function) or symbols with an explicit constant/identity update.
        free_inputs = [s for s in symbols if s not in functions]
        explicit_inputs = [
            s for s in functions
            if functions[s] in (sympy.true, sympy.false, s)]
        inputs = set(free_inputs) | set(explicit_inputs)
        variables = len(symbols)
        g = Graph()
        sym2int = {}
        for s in symbols:
            sym2int[s] = g.addNode()

        for target, function in functions.items():
            for s in function.atoms():
                if s != sympy.true and s != sympy.false:
                    g.addEdge(sym2int[target], sym2int[s])
        degrees = [g.degree(n) for n in g.iterNodes()]
        avg_degree = sum(degrees) / len(degrees)
        btw = Betweenness(g, normalized=True).run().scores()

        print(f"{name_of(file)},{variables},{len(inputs)},"
              f"{avg_degree:.2f},{max(degrees)},{sum(btw)/len(btw):.2f},"
              f"{max(btw):.2f},{provenance_of(file)}")

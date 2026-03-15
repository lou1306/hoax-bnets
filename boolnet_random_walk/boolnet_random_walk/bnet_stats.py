from pathlib import Path
import sys

# from pyboolnet.file_exchange import bnet2primes
from bnet2hoa.bnet import bnet2sympy
from networkit import Graph
from networkit.centrality import Betweenness
import sympy


def name_of(file: str) -> str:
    name = Path(file).stem
    if name == "model":
        name = Path(file).parent.name.split("__")[-1]
        name = name.lower().replace("[", "").replace("]", "")
    return name


def main():
    if len(sys.argv) < 2:
        print("Usage: bnet_stats <file1.bnet> [<file2.bnet> ...]")
        sys.exit(1)

    files = sorted(sys.argv[1:], key=name_of)
    print("name,variables,inputs,avg_degree,max_degree,avg_betweenness")

    for file in files:
        functions, symbols = bnet2sympy(file)
        inputs = [
            s for s in symbols
            if functions.get(s) in [sympy.true, sympy.false, s]]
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

        print(f"{name_of(file)},{len(functions)},{len(inputs)},"
              f"{avg_degree:.2f},{max(degrees)},{sum(btw)/len(btw):.2f},"
              f"{max(btw):.2f}")

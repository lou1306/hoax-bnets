import sys
from sympy import symbols, And, Or, Not, Symbol
from pathlib import Path

from bnet2hoa.bnet import bnet2sympy
import sympy


def printer(function):
    if type(function) is Symbol:
        return f"({function.name})"
    elif type(function) is Not:
        return f"(!{printer(function.args[0])})"
    elif type(function) is And:
        result = "&".join(printer(arg) for arg in function.args)
        return f"({result})"
    elif type(function) is Or:
        result = "|".join(printer(arg) for arg in function.args)
        return f"({result})"
    elif function is sympy.true:
        return "TRUE"
    elif function is sympy.false:
        return "FALSE"
    raise ValueError(f"Unsupported function type: {type(function)}")


def main():
    if len(sys.argv) != 2:
        print(f"Usage: bnet2pbn <file.bnet>")
        sys.exit(1)
    fname = Path(sys.argv[1])
    functions, symbols = bnet2sympy(fname)

    print(f"type=synchronous\nn={len(symbols)}\nperturbation=0")
    print(f"nodeNames\n{'\n'.join(s.name for s in symbols)}\nendNodeNames")
    i = 0
    for symbol, function in functions.items():
        # fmt_fn = str(function).replace('~', '!').replace('True', "TRUE").replace('False', "FALSE")
        # for s in symbols:
        #     fmt_fn = fmt_fn.replace(s.name, f"({s.name})")
        #     fmt_fn = fmt_fn.replace(f"!({s.name})", f"(!{s.name})")
        #     fmt_fn = fmt_fn.replace(" ", "")
        fmt_fn = printer(function)

        print(f"node {symbol.name}")
        print(f"0.5 :    {fmt_fn}")
        print(f"0.5 :   {symbol.name}")
        print("endNode")
        i+=1
    print(f"npNode\n{'\n'.join(s.name for s in symbols)}\nendNpNode")

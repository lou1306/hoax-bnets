import sys

def usage(code: int = 0):
    print("Usage: pythdon main.py <bnet> <bound>")
    sys.exit(code)


def parse_args():
    if "--help" in sys.argv or "-h" in sys.argv:
        usage()
    if len(sys.argv) != 3:
        usage(1)
    try:
        bound = int(sys.argv[2])
    except ValueError:
        print("Error: bound must be an integer.")
        usage(1)
    return sys.argv[1], bound

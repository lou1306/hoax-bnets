import datetime
import os
import random
import sys
from pathlib import Path

import fastrand


def usage(code: int = 0):
    print(f"Usage: {Path(sys.argv[0]).stem} <bnet> <bound>")
    sys.exit(code)


def seed_from_env() -> None:
    """Seed the RNGs used by the simulator walkers, when requested."""
    seed = os.environ.get("WALK_SEED")
    if seed is not None:
        random.seed(int(seed))
        fastrand.pcg32_seed(int(seed))


def printout(tool: str, fname: Path, steps: int, time: datetime.timedelta):
    name = fname.stem
    if fname.stem == "model":
        name = fname.parent.name.split("__")[-1]
        name = name.lower().replace("[", "").replace("]", "")
    print(f"{tool},{name},{steps},{time}", file=sys.stderr)


def parse_args():
    if "--help" in sys.argv or "-h" in sys.argv:
        usage()
    if len(sys.argv) < 3:
        usage(1)
    try:
        bound = int(sys.argv[2])
    except ValueError:
        print("Error: bound must be an integer.")
        usage(1)
    if bound < 1:
        print("Error: bound must be at least 1.")
        usage(1)
    return sys.argv[1], bound

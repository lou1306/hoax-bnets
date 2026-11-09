import datetime
import os
import random
import stat
import sys
from pathlib import Path

import fastrand

from .names import canonical_from_path


def usage(code: int = 0):
    print(f"Usage: {Path(sys.argv[0]).stem} <bnet> <bound>")
    sys.exit(code)


def seed_from_env() -> None:
    """Seed the RNGs used by the simulator walkers, when requested."""
    seed = os.environ.get("WALK_SEED")
    if seed is not None:
        random.seed(int(seed))
        fastrand.pcg32_seed(int(seed))


def stdout_is_devnull() -> bool:
    """Whether the walker's stdout is the null device."""
    try:
        stdout_stat = os.fstat(sys.stdout.fileno())
        null_stat = os.stat(os.devnull)
    except (AttributeError, OSError, ValueError):
        return False
    return (
        stat.S_ISCHR(stdout_stat.st_mode)
        and stdout_stat.st_rdev == null_stat.st_rdev
    )


def printout(tool: str, fname: Path, steps: int, time: datetime.timedelta):
    print(f"{tool},{canonical_from_path(fname)},{steps},{time}",
          file=sys.stderr)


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

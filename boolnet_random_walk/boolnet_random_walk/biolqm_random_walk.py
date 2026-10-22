import os
import sys
from datetime import datetime
from importlib import resources
from pathlib import Path
from random import choice
from subprocess import PIPE, Popen

from .util import parse_args, printout, seed_from_env


DEFAULT_JAR = "bioLQM-0.8.1.jar"


def find_jar() -> str:
    """Use BIOLQM_JAR when set, otherwise the bundled 0.8.1 jar."""
    override = os.environ.get("BIOLQM_JAR")
    if override:
        jar = Path(override).expanduser()
        if not jar.is_file():
            print(f"BIOLQM_JAR does not exist: {jar}", file=sys.stderr)
            sys.exit(1)
        return str(jar)

    jar = resources.files("boolnet_random_walk").joinpath(
        "jars", "biolqm", DEFAULT_JAR)
    if not jar.is_file():
        print(f"bundled BioLQM jar not found: {jar}", file=sys.stderr)
        sys.exit(1)
    return str(jar)


def bnet_state_size(fname: str) -> int:
    """Return the number of components in a .bnet file.

    BioLQM's state size is the number of rule lines.  Counting it here avoids
    a second JVM solely to discover the output width.  Inputs that occur only
    on the right-hand side are not separate rules in these benchmarks; the
    .bnet format used here defines one rule per component.
    """
    path = Path(fname)
    if path.suffix.lower() != ".bnet":
        raise SystemExit("BioLQM walker only supports .bnet inputs")

    size = 0
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "," in stripped:
            target, rest = stripped.split(",", 1)
        else:
            target, rest = stripped, ""
        if target.strip().lower() == "targets" and \
                rest.split("#", 1)[0].strip().lower() == "factors":
            continue
        size += 1
    if size == 0:
        raise SystemExit(f"no components found in {path}")
    return size


def main():
    fname, bound = parse_args()
    seed_from_env()
    seed = os.environ.get("WALK_SEED")
    seed = int(seed) if seed is not None else None

    jar = find_jar()

    def command(steps: int, initial: str | None = None) -> list[str]:
        cmd = ["java", "-jar", jar, fname, "-r", "random", "-m", str(steps)]
        if seed is not None:
            cmd += ["-s", str(seed)]
        if initial is not None:
            cmd += ["-i", initial]
        return cmd

    s0 = "".join(choice("01") for _ in range(bnet_state_size(fname)))

    tic = datetime.now()
    biolqm = Popen(command(bound - 1, s0), stdout=PIPE, text=True)
    lines = 0
    assert biolqm.stdout is not None
    for line in biolqm.stdout:
        sys.stdout.write(line)
        lines += 1
    returncode = biolqm.wait()
    toc = datetime.now()
    if returncode != 0:
        sys.exit(returncode)
    printout("biolqm", Path(fname), lines, toc - tic)


if __name__ == "__main__":
    main()

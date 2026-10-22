import os
import sys
from datetime import datetime
from importlib import resources
from pathlib import Path
from random import choice
from subprocess import PIPE, Popen, check_output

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

    # Hack to find size of state vector
    out = check_output(command(0)).decode().splitlines()[-1]
    s0 = "".join(choice("01") for _ in range(len(out.strip())))

    tic = datetime.now()
    biolqm = Popen(command(bound - 1, s0), stdout=PIPE)
    tee = Popen(["tee", "/dev/stderr"], stdin=biolqm.stdout, stdout=sys.stdout, stderr=PIPE)  # noqa: E501
    wc = check_output(["wc", "-l"], stdin=tee.stderr).decode().strip()
    biolqm.wait()
    tee.wait()
    toc = datetime.now()
    printout("biolqm", Path(fname), int(wc), toc - tic)


if __name__ == "__main__":
    main()

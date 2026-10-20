import sys
from datetime import datetime
from importlib import resources
from pathlib import Path
from random import choice
from subprocess import PIPE, Popen, check_output

from .util import parse_args, printout, seed_from_env

DIR = Path(__file__).parent.parent.parent


def main():
    fname, bound = parse_args()
    seed_from_env()

    jars = resources.files("boolnet_random_walk").joinpath("jars", "biolqm").glob("*.jar")  # noqa: E501
    jar = next(str(j) for j in jars)
    base_cmd = [
        "java", "-jar", jar, fname,
        "-r", "random", "-m"]
    # Hack to find size of state vector
    out = check_output([*base_cmd, "0"]).decode().splitlines()[-1]
    s0 = "".join(choice("01") for _ in range(len(out.strip())))

    tic = datetime.now()
    biolqm = Popen([*base_cmd, str(bound-1), "-i", s0], stdout=PIPE)
    tee = Popen(["tee", "/dev/stderr"], stdin=biolqm.stdout, stdout=sys.stdout, stderr=PIPE)  # noqa: E501
    wc = check_output(["wc", "-l"], stdin=tee.stderr).decode().strip()
    toc = datetime.now()
    printout("biolqm", Path(fname), int(wc), toc - tic)


if __name__ == "__main__":
    main()

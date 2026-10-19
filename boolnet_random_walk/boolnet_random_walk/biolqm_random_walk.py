import os
import sys
from random import choice
from datetime import datetime
from pathlib import Path
from subprocess import Popen, check_output, PIPE

from .util import parse_args, seed_from_env


def main():
    fname, bound = parse_args()
    seed_from_env()
    base_cmd = [
        "java", "-jar", "../scripts/bioLQM-0.6.1.jar", fname,
        "-r", "random", "-m"]
    # Hack to find size of state vector
    out = check_output([*base_cmd, "0"]).decode()
    s0 = "".join(choice("01") for _ in range(len(out.strip())))

    tic = datetime.now()
    biolqm = Popen([*base_cmd, str(bound-1), "-i", s0], stdout=PIPE)
    tee = Popen(["tee", "/dev/stderr"], stdin=biolqm.stdout, stdout=sys.stdout, stderr=PIPE)
    wc = check_output(["wc", "-l"], stdin=tee.stderr).decode().strip()
    toc = datetime.now()

    print(f"biolqm,{Path(fname).stem},{wc},{toc - tic}", file=sys.stderr)


if __name__ == "__main__":
    main()

import os
from datetime import datetime
from importlib import resources
from pathlib import Path
from subprocess import check_output

from .util import parse_args, printout

DIR = Path(__file__).parent.parent.parent


def main():
    fname, bound = parse_args()
    jars = resources.files("boolnet_random_walk").joinpath("jars", "assa").glob("*.jar")  # noqa: E501
    cmd = [
        "java", "-classpath", ":".join(str(j) for j in jars),
        "userInterface/Assa", "-sim", fname,  str(os.devnull), str(bound)]
    tic = datetime.now()
    print(check_output(cmd).decode())
    toc = datetime.now()
    printout("assa", Path(fname), int(bound), toc - tic)


if __name__ == "__main__":
    main()

from contextlib import redirect_stderr
import os
from datetime import datetime
from pathlib import Path
from subprocess import Popen, PIPE

from .util import parse_args, printout

DIR = Path(__file__).parent.parent.parent


def main():
    fname, bound = parse_args()
    r = Popen(
        ["R", "--no-save"],
        stdin=PIPE, stdout=PIPE, stderr=PIPE, encoding="utf8")
    r.stdin.write(
        f"""library(BoolNet)
        net <- loadNetwork("{fname}")
        ts <- generateTimeSeries(net, 1, 1)
        s0 <- t(as.data.frame(ts)[1])
        for (i in 1:{bound}) {{
            cat(unname(s0), sep="", end='\n')
            sync <- stateTransition(net, s0, "synchronous")
            if (identical(s0, sync)) {{
                cat("Reached a steady state.\\n")
                break
            }}
            s1 <- stateTransition(net, s0, "asynchronous")
            if (is.null(s1)) {{
                cat("Reached a deadlock state.\\n")
                break
            }}
            s0 <- s1
        }}
        """)

    tic = datetime.now()
    out, _ = r.communicate()
    toc = datetime.now()

    count = 0
    for line in out.splitlines():
        if line.startswith("Reached"):
            print(line)
        elif line.startswith("0") or line.startswith("1"):
            print(line)
            count += 1
    printout("boolnet", Path(fname), count, toc - tic)


if __name__ == "__main__":
    main()

from datetime import datetime
from importlib import resources
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from hoax.hoa import LazyAutomaton
from hoax.config.config import Configuration

from .util import parse_args, printout


def main():
    fname, bound = parse_args()
    template = resources.read_text("boolnet_random_walk", "hoax-random.toml")
    with NamedTemporaryFile("w", suffix=".toml") as conf_file:
        conf_file.write(template.replace("bound = 1", f"bound = {bound}"))
        conf_file.flush()
        automaton = LazyAutomaton.from_bnet(fname)
        conf = Configuration.factory(Path(conf_file.name), [automaton])
        run = conf.runner
    for i in range(1_000):
        print(f">>Simulation #{i}")
        tic = datetime.now()
        try:
            run.init()
            while True:
                tr = run.step()
                for i, (old_state, _, lbl, new_state) in enumerate(tr):
                    sys.stdout.write(f"{i}: {old_state} -- {lbl} --> {new_state}\n")  # noqa: E501
        except Exception as e:
            sys.stdout.write(f"Stopping due to {repr(e)}\n")
        toc = datetime.now()
        elapsed = toc - tic
        printout("hoax_cache", Path(fname), run.count-1, elapsed)

import maboss
import pandas as pd

from .util import parse_args


TICK = 0.1


def main():
    fname, bound = parse_args()

    sim = maboss.load(fname)
    sim.update_parameters(time_tick=0.5, max_time=bound//2)
    result = sim.run()
    with pd.option_context('display.max_rows', None, 'display.max_columns', None):  # noqa: E501
        print(result.get_states_probtraj())


if __name__ == "__main__":
    main()

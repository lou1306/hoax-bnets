import sys
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from matplotlib import rc
from matplotlib.ticker import ScalarFormatter

sns.set_theme("paper", rc={"lines.linewidth": 0.5, "axes.facecolor": "0.95"})
sns.set_palette('colorblind')
rc("text", usetex=True)
rc("font", family="serif", size=24)

AXIS_LABEL_SIZE = 12
TICK_LABEL_SIZE = 10

DIR = Path(__file__).parent.parent.parent / "results" / "fig"
if not DIR.exists():
    DIR.mkdir(parents=True, exist_ok=True)


def parse_timedelta(s: str) -> float:
    try:
        t = datetime.strptime(s, "%H:%M:%S.%f")
        # print(parsed.microsecond)
        dt = timedelta(hours=t.hour, minutes=t.minute, seconds=t.second)
        return dt.total_seconds() + t.microsecond / 1e6
    except TypeError:
        return float("nan")


PRETTY_TOOL_NAMES = {
    "aeon": "Aeon.Py",
    "assa": "ASSA-PBN",
    "biolqm": "BioLQM",
    "boolnet": "BoolNet",
    "hoax-old": r"$\textsc{Hoax}_\textsc{old}$",
    "hoax": r"$\textsc{Hoax}_\textsc{AllSAT}$",
    "hoax_cache": r"$\textsc{Hoax}_\textsc{AllSAT}^\textit{cache}$",
    "hoaxbn": r"$\textsc{Hoax}_\textsc{BN}$",
    "pyboolnet": "PyBoolNet",
    "pyboolnet-async": r"PyBoolNet$_\textsc{async}$",
}


SHORT_TOOL_NAMES = {
    PRETTY_TOOL_NAMES["aeon"]: r"$\mathsf{Ae}$",
    PRETTY_TOOL_NAMES["assa"]: r"$\mathsf{As}$",
    PRETTY_TOOL_NAMES["biolqm"]: r"$\mathsf{Bl}$",
    PRETTY_TOOL_NAMES["boolnet"]: r"$\mathsf{Bn}$",
    PRETTY_TOOL_NAMES["hoax-old"]: r"$\mathsf{Ho}$",
    PRETTY_TOOL_NAMES["hoax"]: r"$\mathsf{Hx}$",
    PRETTY_TOOL_NAMES["hoax_cache"]: r"$\mathsf{Hc}$",
    PRETTY_TOOL_NAMES["hoaxbn"]: r"$\mathsf{Hb}$",
    PRETTY_TOOL_NAMES["pyboolnet"]: r"$\mathsf{Pb}$",
    PRETTY_TOOL_NAMES["pyboolnet-async"]: r"$\mathsf{Pa}$",
}


def set_size(width, fraction=1, ratio=None):
    """Set figure dimensions to avoid scaling in LaTeX.

    Use \textwidth in LaTeX to get the right value for width.
    LNCS: 347.12354pt

    Source: https://jwalton.info/Embed-Publication-Matplotlib-Latex/

    Parameters
    ----------
    width: float
            Document textwidth or columnwidth in pts
    fraction: float, optional
            Fraction of the width which you wish the figure to occupy

    Returns
    -------
    fig_dim: tuple
            Dimensions of figure in inches
    """
    # Width of figure (in pts)
    fig_width_pt = width * fraction

    # Convert from pt to inches
    inches_per_pt = 1 / 72.27

    # Golden ratio to set aesthetic figure height
    # https://disq.us/p/2940ij3
    golden_ratio = (5**.5 - 1) / 2
    ratio = ratio or golden_ratio

    # Figure width in inches
    fig_width_in = fig_width_pt * inches_per_pt
    # Figure height in inches
    fig_height_in = fig_width_in * ratio

    fig_dim = (fig_width_in, fig_height_in)

    return fig_dim


def main():
    if len(sys.argv) < 2:
        print("Usage: plot_data <file1.csv> [<file2.csv> ...]")
        sys.exit(1)

    dtypes = {"tool": str, "model": str, "steps": int, "time": float}
    df = pd.DataFrame(columns=dtypes.keys())
    for file in sys.argv[1:]:
        try:
            df_file = pd.read_csv(file, header=None, names=dtypes.keys())
            df_file["time"] = df_file["time"].apply(parse_timedelta)
        except Exception:
            print(f"Warning: could not parse time in {file}. Quitting.")
            sys.exit(1)
        df_file = df_file[~df_file["time"].isna() & ~df_file["steps"].isna()]
        df_file = df_file.astype(dtypes)
        df = pd.concat([df, df_file])
    models = sorted(set(df["model"].values.tolist()))
    models = [m for m in models
              if any(x in m for x in [
                  "apoptosis", "cellcycle", "pancreatic", "yeast",
                  "hematopoiesis", "oxidative"])]

    df = df[df["model"].isin(models)]

    max_steps = int(df["steps"].max())
    str_max_steps = f"{max_steps:.1e}"
    base, exp = str_max_steps.split("e")
    if base == "1.0":
        str_max_steps = f"10^{{{int(exp)}}}"
    else:
        str_max_steps = f"{base} \\times 10^{{{int(exp)}}}"

    short, long = f"$< {str_max_steps}$", f"${str_max_steps}$"

    df["Trace Length"] = df["steps"].apply(
        lambda x: short if x < max_steps else long)

    tools_sorted = list(PRETTY_TOOL_NAMES.keys())
    tools = sorted(set(df["tool"].values.tolist()))
    if any(t not in PRETTY_TOOL_NAMES for t in tools):
        print("Warning: some tools do not have pretty names defined:")
        print([t for t in tools if t not in PRETTY_TOOL_NAMES])
    tools_sorted = [PRETTY_TOOL_NAMES.get(t, t) for t in tools_sorted]
    df["tool"] = df["tool"].apply(lambda t: PRETTY_TOOL_NAMES.get(t, t))

    for model in models:
        df_model = df[df["model"] == model]
        tools_found = set(df_model["tool"].values.tolist())
        order = [SHORT_TOOL_NAMES.get(t, t) for t in tools_sorted if t in tools_found]  # noqa: E501

        for t in tools_found:
            if t not in tools_sorted:
                print(model, t, 0)
            num_traces = len(df_model[df_model["tool"] == t])
            if num_traces < 1000:
                print(model, t, num_traces)

        df_model["tool"] = df_model["tool"].apply(lambda t: SHORT_TOOL_NAMES.get(t, t))  # noqa: E501
        plt.figure(figsize=set_size(347.12354, fraction=0.5, ratio=1))
        ax = sns.violinplot(
            data=df_model, x="tool", y="time", hue="Trace Length",
            palette="colorblind",
            log_scale=True,
            fill=False,
            linewidth=0.4,
            split=True, inner="quartile",
            density_norm='width',
            order=order, hue_order=[short, long])

        [ax.axvline(x + .5, color='w', linewidth=0.8) for x in ax.get_xticks()]
        ax.set_xlabel(None)
        ax.set_ylabel(None)
        ax.tick_params(axis='both', labelsize=TICK_LABEL_SIZE)
        ax.get_legend().remove()
        ymin, ymax = ax.get_ylim()
        ymin = 1e-1 if "yeast" in model.lower() else ymin
        ymin = 1e-6 if "faure" in model.lower() else ymin
        ymin = 2e-5 if "merge" in model.lower() else ymin
        ymin = 1e-6 if "tournier" in model.lower() else ymin
        ymax = 10 if "tournier" in model.lower() else ymax
        ymax = 30 if "merge" in model.lower() else ymax

        ax.set_ylim(ymin, ymax)
        plt.savefig(DIR / f"{model}.pdf", bbox_inches="tight")

        plt.figure(figsize=set_size(347.12354, fraction=0.5, ratio=2))
        ax = sns.violinplot(
            data=df_model, x="tool", y="time", hue="Trace Length",
            palette="colorblind",
            log_scale=True,
            fill=False,
            linewidth=0.7,
            split=True, inner="quartile",
            density_norm='width',
            order=order, hue_order=[short, long])

        # [ax.axvline(x + .5, color='w', linewidth=0.8) for x in ax.get_xticks()]
        ax.set_xlabel("Tool")
        ax.set_ylabel("Time (s)")
        ax.tick_params(axis='both', labelsize=TICK_LABEL_SIZE)
        # ymin, ymax = ax.get_ylim()
        # ymin = 1e-1 if "yeast" in model.lower() else ymin
        # ymin = 1e-6 if "faure" in model.lower() else ymin
        # ymin = 2e-5 if "merge" in model.lower() else ymin
        # ymin = 1e-6 if "tournier" in model.lower() else ymin
        # ymax = 10 if "tournier" in model.lower() else ymax
        # ymax = 30 if "merge" in model.lower() else ymax

        # ax.set_ylim(ymin, ymax)
        plt.savefig(DIR / f"{model}-apx.pdf", bbox_inches="tight")

    steady_traces = len(df[df["steps"] < max_steps])
    max_length = df[df["steps"] < max_steps]["steps"].max()
    print(f"Total traces: {len(df)}, steady traces: {steady_traces} "
          f"({steady_traces/len(df)*100:.1f}%)")
    print(max_length)

    plt.figure(figsize=set_size(347.12354, fraction=0.9, ratio=0.5))
    df_short_traces = df[df["steps"] < max_steps]
    tools_sorted = sorted(set(df_short_traces["tool"].values.tolist()))

    ax = sns.histplot(data=df_short_traces, y="steps",
                      hue="tool",
                      hue_order=tools_sorted, multiple="stack",
                      bins=15, log_scale=True)
    plt.legend(title="Tool", loc="upper right",
               labels=[SHORT_TOOL_NAMES.get(tool, tool) for tool in tools_sorted],  # noqa: E501
               ncol=2)

    ax.set_ylabel("Trace Length", fontsize=AXIS_LABEL_SIZE-2)
    ax.set_xlabel("Count", fontsize=AXIS_LABEL_SIZE-2)
    ax.set_yticks(ax.get_yticks())
    ax.set_yticklabels(ax.get_yticklabels(), fontsize=TICK_LABEL_SIZE-2)

    ax.set_xticks([x for x in ax.get_xticks() if x % 500 == 0])
    fmt = ScalarFormatter()
    fmt.set_scientific(True)
    fmt.set_powerlimits((0, 0))
    ax.xaxis.set_major_formatter(fmt)
    ax.set_ylim(1, 1_700)
    plt.savefig(DIR / "trace-hist.pdf", bbox_inches="tight")

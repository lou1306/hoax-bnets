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
    "hoaxbn-stutter": r"$\textsc{Hoax}_\textsc{BN}^\textit{stutter}$",
    "hoaxbn-async": r"$\textsc{Hoax}_\textsc{BN}^\textit{async}$",
    "hoaxbn-async-weighted":
        r"$\textsc{Hoax}_\textsc{BN}^\textit{async-weighted}$",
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
    PRETTY_TOOL_NAMES["hoaxbn-stutter"]: r"$\mathsf{Hb}_\textsc{s}$",
    PRETTY_TOOL_NAMES["hoaxbn-async"]: r"$\mathsf{Hb}_\textsc{a}$",
    PRETTY_TOOL_NAMES["hoaxbn-async-weighted"]: r"$\mathsf{Hb}_\textsc{aw}$",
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


def read_timing_files(files: list[str]) -> pd.DataFrame:
    """Read raw CSV files produced by ``wall-timing``."""
    frames = []
    for file in files:
        frame = pd.read_csv(file)
        frames.append(frame)
    if not frames:
        raise ValueError("no timing data")
    return pd.concat(frames, ignore_index=True)


def plot_timing(files: list[str], out_dir: Path) -> None:
    """Plot externally measured total and startup-adjusted per-step times."""
    df = read_timing_files(files)
    if "tool" not in df.columns and "reported_tool" in df.columns:
        df["tool"] = df["reported_tool"]
    required = {
        "tool", "model", "bound", "fixed_s", "total_s", "per_step_s",
        "hit_bound", "status",
    }
    missing = required - set(df.columns)
    if missing:
        print(f"missing timing columns: {sorted(missing)}")
        sys.exit(1)

    raw_tools = set(df["tool"].values.tolist())
    pretty_order = [PRETTY_TOOL_NAMES[t] for t in PRETTY_TOOL_NAMES
                    if t in raw_tools]
    pretty_order += sorted(raw_tools - set(PRETTY_TOOL_NAMES))
    df["tool"] = df["tool"].apply(lambda t: PRETTY_TOOL_NAMES.get(t, t))
    all_df = df.copy()
    df = df[(df["status"] == "ok") & (df["hit_bound"] == True)].copy()  # noqa: E712,E501
    if df.empty:
        print("No bound-hitting timing rows to plot.")
        return
    models = sorted(set(df["model"].values.tolist()))

    out_dir.mkdir(parents=True, exist_ok=True)
    for model in models:
        model_df = df[df["model"] == model]
        if model_df.empty:
            continue
        tools_found = set(model_df["tool"].values.tolist())
        order = [SHORT_TOOL_NAMES.get(t, t) for t in pretty_order
                 if t in tools_found]
        model_df = model_df.copy()
        model_df["tool"] = model_df["tool"].apply(
            lambda t: SHORT_TOOL_NAMES.get(t, t))

        for metric, ylabel, suffix, log_scale in [
            ("total_s", "Total wall time (s)", "timing-total", True),
            ("per_step_s", "Startup-adjusted time per step (s)",
             "timing-per-step", True),
        ]:
            values = pd.to_numeric(model_df[metric], errors="coerce")
            plot_df = model_df[values > 0].copy()
            plot_df[metric] = values[values > 0]
            if plot_df.empty:
                continue
            plt.figure(figsize=set_size(347.12354, fraction=0.5, ratio=1))
            ax = sns.violinplot(
                data=plot_df, x="tool", y=metric, hue="tool",
                palette="colorblind", legend=False,
                log_scale=log_scale, fill=False, linewidth=0.5,
                inner="quartile", density_norm="width", order=order)
            ax.set_xlabel(None)
            ax.set_ylabel(ylabel)
            ax.tick_params(axis="both", labelsize=TICK_LABEL_SIZE)
            plt.savefig(out_dir / f"{model}-{suffix}.pdf",
                        bbox_inches="tight")
            plt.close()

    startup = all_df.copy()
    startup["fixed_s"] = pd.to_numeric(startup["fixed_s"], errors="coerce")
    startup = startup[startup["fixed_s"] > 0]
    if not startup.empty:
        tools_found = set(startup["tool"].values.tolist())
        order = [SHORT_TOOL_NAMES.get(t, t) for t in pretty_order
                 if t in tools_found]
        startup["tool"] = startup["tool"].apply(
            lambda t: SHORT_TOOL_NAMES.get(t, t))
        plt.figure(figsize=set_size(347.12354, fraction=0.5, ratio=1))
        ax = sns.violinplot(
            data=startup, x="tool", y="fixed_s", hue="tool",
            palette="colorblind", legend=False, log_scale=True,
            fill=False, linewidth=0.5, inner="quartile",
            density_norm="width", order=order)
        ax.set_xlabel(None)
        ax.set_ylabel("Fixed cost (s)")
        ax.tick_params(axis="both", labelsize=TICK_LABEL_SIZE)
        plt.savefig(out_dir / "timing-startup.pdf", bbox_inches="tight")
        plt.close()

    print(f"Wrote timing figures to {out_dir}")


def main():
    args = sys.argv[1:]
    drop_short = "--drop-short" in args
    timing = "--timing" in args
    out_dir = None
    files = []
    i = 0
    while i < len(args):
        if args[i] == "--out-dir":
            i += 1
            if i == len(args):
                print("--out-dir needs a directory")
                sys.exit(1)
            out_dir = Path(args[i])
        elif not args[i].startswith("--"):
            files.append(args[i])
        i += 1
    if not files:
        print("Usage: plot_data [--drop-short] [--timing] [--out-dir DIR] "
              "<file1.csv> [<file2.csv> ...]")
        sys.exit(1)
    if timing:
        if out_dir is None:
            out_dir = DIR / "timing"
        plot_timing(files, out_dir)
        return

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
    else:
        out_dir = DIR

    dtypes = {"tool": str, "model": str, "steps": int, "time": float}
    df = pd.DataFrame(columns=dtypes.keys())
    for file in files:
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
    if drop_short:
        total_traces = len(df)
        df = df[df["steps"] == max_steps].copy()
        print(f"Dropped {total_traces - len(df)} short traces; "
              f"kept {len(df)} bound-hitting traces.")
        if df.empty:
            print("No bound-hitting traces to plot.")
            sys.exit(0)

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
        if df_model.empty:
            print(f"Skipping {model}: no bound-hitting traces")
            continue
        tools_found = set(df_model["tool"].values.tolist())
        order = [SHORT_TOOL_NAMES.get(t, t) for t in tools_sorted if t in tools_found]  # noqa: E501

        for t in tools_found:
            if t not in tools_sorted:
                print(model, t, 0)
            num_traces = len(df_model[df_model["tool"] == t])
            if num_traces < 100:
                print(model, t, num_traces)

        df_model["tool"] = df_model["tool"].apply(lambda t: SHORT_TOOL_NAMES.get(t, t))  # noqa: E501
        plt.figure(figsize=set_size(347.12354, fraction=0.5, ratio=1))
        if drop_short:
            ax = sns.violinplot(
                data=df_model, x="tool", y="time", hue="tool",
                palette="colorblind", legend=False,
                log_scale=True,
                fill=False,
                linewidth=0.4,
                inner="quartile",
                density_norm='width',
                order=order)
        else:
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
        legend = ax.get_legend()
        if legend is not None:
            legend.remove()
        if not drop_short:
            ymin, ymax = ax.get_ylim()
            ymin = 1e-1 if "yeast" in model.lower() else ymin
            ymin = 1e-6 if "faure" in model.lower() else ymin
            ymin = 2e-5 if "merge" in model.lower() else ymin
            ymin = 1e-6 if "tournier" in model.lower() else ymin
            ymax = 10 if "tournier" in model.lower() else ymax
            ymax = 30 if "merge" in model.lower() else ymax

            ax.set_ylim(ymin, ymax)
        plt.savefig(out_dir / f"{model}.pdf", bbox_inches="tight")

        plt.figure(figsize=set_size(347.12354, fraction=0.5, ratio=2))
        if drop_short:
            ax = sns.violinplot(
                data=df_model, x="tool", y="time", hue="tool",
                palette="colorblind", legend=False,
                log_scale=True,
                fill=False,
                linewidth=0.7,
                inner="quartile",
                density_norm='width',
                order=order)
        else:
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
        plt.savefig(out_dir / f"{model}-apx.pdf", bbox_inches="tight")

    if drop_short:
        print(f"Total traces: {len(df)}")
        print("Skipping trace-hist: short traces were dropped.")
        return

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
    plt.savefig(out_dir / "trace-hist.pdf", bbox_inches="tight")

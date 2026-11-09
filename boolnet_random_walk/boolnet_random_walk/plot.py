import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from matplotlib import rc

sns.set_theme("paper", rc={"lines.linewidth": 0.5, "axes.facecolor": "0.95"})
sns.set_palette('colorblind')
rc("text", usetex=True)
rc("font", family="serif", size=24)

TICK_LABEL_SIZE = 7
TITLE_SIZE = 8

# Slightly larger text for the per-step panels, which are read at a smaller
# effective size in the paper than the startup figure.
STEP_TICK_LABEL_SIZE = 8
STEP_TITLE_SIZE = 9

DIR = Path(__file__).parent.parent.parent / "results" / "fig"
if not DIR.exists():
    DIR.mkdir(parents=True, exist_ok=True)


PRETTY_TOOL_NAMES = {
    "aeon": "Aeon.Py",
    "biolqm": "BioLQM",
    "hoaxbn": r"$\textsc{Hoax}_\textsc{BN}$",
    "hoaxbn-async": r"$\textsc{Hoax}_\textsc{BN}^\textit{async}$",
    "pyboolnet": "PyBoolNet",
    "pyboolnet-async": r"PyBoolNet$_\textsc{async}$",
}


SHORT_TOOL_NAMES = {
    PRETTY_TOOL_NAMES["aeon"]: r"$\mathsf{Ae}$",
    PRETTY_TOOL_NAMES["biolqm"]: r"$\mathsf{Bl}$",
    PRETTY_TOOL_NAMES["hoaxbn"]: r"$\mathsf{Hxm}$",
    PRETTY_TOOL_NAMES["hoaxbn-async"]: r"$\mathsf{Hx}$",
    PRETTY_TOOL_NAMES["pyboolnet"]: r"$\mathsf{Pbm}$",
    PRETTY_TOOL_NAMES["pyboolnet-async"]: r"$\mathsf{Pb}$",
}


MODEL_LABELS = {
    "budding-yeast-cell-cycle": "budding-yeast-cell-cycle",
    "breast-cancer-bt549": "breast-cancer-bt549",
    "breast-cancer-mdamb231": "breast-cancer-mdamb231",
    "epithelial": "epithelial",
    "immune-system": "immune-system",
    "mammalian-cell-cycle": "mammalian-cell-cycle",
    "merge-hematopoiesis": "merge-hematopoiesis",
    "pancreatic-cancer-reduced": "pancreatic-cancer-reduced",
    "tournier-apoptosis": "tournier-apoptosis",
}

# Main five-model study first, then the four large-model extras.
MODEL_ORDER = [
    "mammalian-cell-cycle",
    "budding-yeast-cell-cycle",
    "pancreatic-cancer-reduced",
    "merge-hematopoiesis",
    "tournier-apoptosis",
    "immune-system",
    "epithelial",
    "breast-cancer-mdamb231",
    "breast-cancer-bt549",
]
SMALL_MODELS = MODEL_ORDER[:5]
BIG_MODELS = MODEL_ORDER[5:]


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


def tool_colors(tools: list[str]) -> dict[str, tuple]:
    """Stable colour per tool, keyed by the short x-axis label."""
    palette = sns.color_palette("colorblind", len(tools))
    return {SHORT_TOOL_NAMES.get(tool, tool): color
            for tool, color in zip(tools, palette)}


def plot_step_panels(df, models, pretty_order, colors, out_path, xlim=None):
    """Stack one short, full-width box panel per network."""
    nrows = len(models)
    tool_counts = [len(set(df[df["network"] == model]["tool"]))
                   for model in models]
    fig, axes = plt.subplots(
        nrows, 1, squeeze=False,
        figsize=set_size(347.12354, fraction=1.0,
                         ratio=0.03 * sum(tool_counts) + 0.2),
        sharex=True,
        gridspec_kw={"height_ratios": tool_counts})

    for idx, (ax, model) in enumerate(zip(axes.flat, models)):
        model_df = df[df["network"] == model].copy()
        values = pd.to_numeric(model_df["per_step_s"], errors="coerce")
        model_df = model_df[values > 0].copy()
        if model_df.empty:
            ax.set_visible(False)
            continue
        model_df["per_step_s"] = values[values > 0]
        tools_found = set(model_df["tool"].values.tolist())
        order = [SHORT_TOOL_NAMES.get(t, t) for t in pretty_order
                 if t in tools_found]
        model_df["tool"] = model_df["tool"].apply(
            lambda t: SHORT_TOOL_NAMES.get(t, t))
        sns.boxplot(
            data=model_df, x="per_step_s", y="tool", hue="tool",
            palette=colors, legend=False, log_scale=True,
            showfliers=False, linewidth=0.7, width=0.8,
            order=order, hue_order=order, ax=ax)
        if xlim is not None:
            ax.set_xlim(xlim)
        ax.set_title(MODEL_LABELS.get(model, model),
                     fontsize=STEP_TITLE_SIZE,
                     loc="left", pad=1, fontfamily="monospace")
        ax.set_xlabel(
            "Startup-adjusted time per step (s)"
            if idx == nrows - 1 else None,
            fontsize=STEP_TITLE_SIZE)
        ax.set_ylabel(None)
        ax.tick_params(axis="both", labelsize=STEP_TICK_LABEL_SIZE, length=2,
                       pad=1)
        ax.tick_params(axis="x", labelbottom=(idx == nrows - 1))
        ax.grid(axis="x", which="major", linewidth=0.3, alpha=0.35)
        ax.set_axisbelow(True)

    fig.subplots_adjust(left=0.10, right=0.995, top=0.985, bottom=0.09,
                        hspace=0.32)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_timing(files: list[str], out_dir: Path) -> None:
    """Plot startup-adjusted per-step times as small-multiple box plots."""
    df = read_timing_files(files)
    required = {
        "tool", "network", "bound", "startup_s", "per_step_s", "status",
    }
    missing = required - set(df.columns)
    if missing:
        print(f"missing timing columns: {sorted(missing)}")
        sys.exit(1)

    raw_tools = set(df["tool"].values.tolist())
    pretty_order = [PRETTY_TOOL_NAMES[t] for t in PRETTY_TOOL_NAMES
                    if t in raw_tools]
    pretty_order += sorted(raw_tools - set(PRETTY_TOOL_NAMES))
    colors = tool_colors(pretty_order)
    df["tool"] = df["tool"].apply(lambda t: PRETTY_TOOL_NAMES.get(t, t))
    all_df = df.copy()
    df = df[df["status"] == "ok"].copy()
    if df.empty:
        print("No successful bound-hitting timing rows to plot.")
        return
    present = set(df["network"].values.tolist())
    models = [model for model in MODEL_ORDER if model in present]
    models += sorted(present - set(MODEL_ORDER))

    out_dir.mkdir(parents=True, exist_ok=True)

    small = sorted(model for model in models if model in SMALL_MODELS)
    big = sorted(model for model in models if model in BIG_MODELS)
    big += sorted(model for model in models
                  if model not in SMALL_MODELS and model not in BIG_MODELS)

    def group_xlim(group: list[str]):
        values = pd.to_numeric(
            df[df["network"].isin(group)]["per_step_s"], errors="coerce")
        values = values[values > 0]
        if values.empty:
            return None
        return values.min() * 0.75, values.max() * 1.25

    if small:
        plot_step_panels(df, small, pretty_order, colors,
                         out_dir / "eager-per-step-small.pdf",
                         xlim=group_xlim(small))
    if big:
        plot_step_panels(df, big, pretty_order, colors,
                         out_dir / "eager-per-step-big.pdf",
                         xlim=group_xlim(big))

    # Startup cost, box plot by tool (all models pooled).
    startup = all_df.copy()
    startup["startup_s"] = pd.to_numeric(
        startup["startup_s"], errors="coerce")
    startup = startup[startup["startup_s"] > 0]
    if not startup.empty:
        tools_found = set(startup["tool"].values.tolist())
        order = [SHORT_TOOL_NAMES.get(t, t) for t in pretty_order
                 if t in tools_found]
        startup["tool"] = startup["tool"].apply(
            lambda t: SHORT_TOOL_NAMES.get(t, t))
        fig, ax = plt.subplots(
            figsize=set_size(347.12354, fraction=1.0, ratio=0.55))
        sns.boxplot(
            data=startup, x="startup_s", y="tool", hue="tool",
            palette=colors, legend=False, log_scale=True,
            showfliers=False, linewidth=0.7, width=0.8,
            order=order, hue_order=order, ax=ax)
        ax.set_xlabel("Startup cost (s)", fontsize=TITLE_SIZE)
        ax.set_ylabel(None)
        ax.tick_params(axis="both", labelsize=TICK_LABEL_SIZE, length=2,
                       pad=1)
        ax.grid(axis="x", which="major", linewidth=0.3, alpha=0.35)
        ax.set_axisbelow(True)
        fig.subplots_adjust(left=0.075, right=0.995, top=0.97, bottom=0.14)
        fig.savefig(out_dir / "eager-startup.pdf", bbox_inches="tight")
        plt.close(fig)

    print(f"Wrote timing box plots to {out_dir}")


def main():
    args = sys.argv[1:]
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
        elif args[i].startswith("--"):
            print(f"unknown option: {args[i]}")
            sys.exit(1)
        else:
            files.append(args[i])
        i += 1
    if not files:
        print("Usage: plot_data [--out-dir DIR] <file1.csv> [<file2.csv> ...]")
        sys.exit(1)
    if out_dir is None:
        out_dir = DIR / "timing"
    plot_timing(files, out_dir)

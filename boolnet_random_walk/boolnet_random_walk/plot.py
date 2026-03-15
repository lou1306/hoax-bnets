from datetime import datetime, timedelta
import sys
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

sns.set_theme("paper")


def parse_timedelta(s: str) -> float:
    t = datetime.strptime(s, "%H:%M:%S.%f")
    # print(parsed.microsecond)
    dt = timedelta(hours=t.hour, minutes=t.minute, seconds=t.second)
    return dt.total_seconds() + round(t.microsecond / 1e6, 2)


def main():
    if len(sys.argv) < 2:
        print("Usage: plot_data <file1.csv> [<file2.csv> ...]")
        sys.exit(1)

    dtypes = {"tool": str, "model": str, "steps": int, "time": float}
    df = pd.DataFrame(columns=dtypes.keys())
    for file in sys.argv[1:]:
        df_file = pd.read_csv(file, header=None, names=dtypes.keys())
        try:
            df_file["time"] = df_file["time"].apply(parse_timedelta)
        except Exception:
            print(f"Warning: could not parse time in {file}. Quitting.")
            sys.exit(1)
        df = df.astype(dtypes)
        df = pd.concat([df, df_file])
    models = sorted(set(df["model"].values.tolist()))
    # tools = sorted(set(df["tool"].values.tolist()))
    # markers = ["o", "s", "x", "^", "v", "<", ">", "P", "X"]
    max_steps = int(df["steps"].max().astype(int))
    df["type"] = df["steps"].apply(
        lambda x: "short" if x <= max_steps / 2 else "long")

    for model in models:
        df_model = df[df["model"] == model]
        tools_sorted = sorted(set(df_model["tool"].values.tolist()))

        ax = sns.boxplot(
            data=df_model, y="tool", x="time", hue="type", log_scale=True,
            fill=False, width=0.6, showfliers=True, fliersize=1,
            order=tools_sorted, hue_order=["short", "long"])
        ax.set_title(model)
        plt.show()
        # print(df_model)
        # df_model_tool = df_model[df_model["tool"] == tool]
        # if len(df_model_tool) == 0:
        #     continue
        # ax = sns.scatterplot(
        #     data=df_model_tool, x="steps", y="time", **kwargs)
        # kwargs["ax"] = ax
        # ax = sns.regplot(
        #     data=df_model_tool, x="steps", y="time", **kwargs)

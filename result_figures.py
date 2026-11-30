"""Results figure and table from results_v2.csv.
Run: python results_figures.py  ->  figures/fig3_crowd_level.pdf/.png and table2.csv"""

import os

import matplotlib.pyplot as plt
import pandas as pd

CAP = 900  # s: trips that did not arrive are counted at the cap
COL = {"S1": "#7F7F7F", "S2": "#0072B2", "S3": "#D55E00", "S4": "#CC79A7"}
MARK = {"S1": "s", "S2": "o", "S3": "D", "S4": "^"}
NAME = {
    "S1": "S1 quiet",
    "S2": "S2 class change",
    "S3": "S3 lunch",
    "S4": "S4 build-up",
}


def per_seed(df):
    """One row per (k, scenario, seed): A, B, C times, the informed robot's time and the benchmark."""
    df = df.copy()
    df["t"] = df["time"].fillna(CAP)
    w = df.pivot_table(
        index=["scale", "scenario", "seed"], columns="run", values="t"
    ).reset_index()
    choice = df.groupby(["scale", "scenario", "seed"])["choice"].first().reset_index()
    w = w.merge(choice, on=["scale", "scenario", "seed"])
    w["informed"] = [row[row["choice"]] for _, row in w.iterrows()]
    w["benchmark"] = w[["A", "B", "C"]].min(axis=1)
    w["B_not_fastest"] = w[["A", "B", "C"]].idxmin(axis=1) != "B"
    return w


def summary(w):
    g = w.groupby(["scale", "scenario"])
    return pd.DataFrame(
        {
            "seeds": g.size(),
            "blind_median": g["B"].median(),
            "blind_p90": g["B"].quantile(0.9),
            "informed_median": g["informed"].median(),
            "informed_p90": g["informed"].quantile(0.9),
            "benchmark_median": g["benchmark"].median(),
            "blind_not_arrived_pct": g["B"].apply(lambda x: 100 * (x >= CAP).mean()),
            "informed_not_arrived_pct": g["informed"].apply(
                lambda x: 100 * (x >= CAP).mean()
            ),
            "B_not_fastest_pct": g["B_not_fastest"].mean() * 100,
        }
    ).reset_index()


def figure(s, path):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 3.8), sharex=True)
    for ax in (ax1, ax2):
        ax.axvspan(0.15, 0.25, color="#EEEEEE", zorder=0)
        ax.text(
            0.27,
            0.97,
            "observed level",
            transform=ax.get_xaxis_transform(),
            ha="left",
            va="top",
            fontsize=7,
            color="#555555",
        )
    for sc in ["S1", "S4", "S3", "S2"]:
        d = s[s["scenario"] == sc]
        d = d.sort_values("scale")
        ls = (
            ":" if sc == "S4" else "-"
        )  # S4 lies on top of S1; dotted so both stay visible
        ax1.plot(
            d["scale"],
            d["B_not_fastest_pct"],
            marker=MARK[sc],
            ms=5,
            ls=ls,
            color=COL[sc],
            label=NAME[sc],
        )
        ax2.plot(
            d["scale"],
            d["blind_not_arrived_pct"],
            marker=MARK[sc],
            ms=5,
            ls=ls,
            color=COL[sc],
            label=f"{NAME[sc]}, blind",
        )
        if sc in ("S2", "S3"):
            ax2.plot(
                d["scale"],
                d["informed_not_arrived_pct"],
                marker=MARK[sc],
                ms=5,
                ls="--",
                mfc="white",
                color=COL[sc],
                label=f"{NAME[sc]}, informed",
            )
    ax1.set_title(
        "(a) Seeds in which Route B was not the fastest", fontsize=10, loc="left"
    )
    ax2.set_title("(b) Trips that did not arrive within 900 s", fontsize=10, loc="left")
    for ax in (ax1, ax2):
        ax.set_xlabel("Crowd level k")
        ax.set_ylabel("%")
        ax.set_ylim(-2, 45)
        ax.spines[["top", "right"]].set_visible(False)
    for ax in (ax1, ax2):
        h, l = ax.get_legend_handles_labels()
        order = sorted(range(len(l)), key=lambda i: l[i])
        ax.legend(
            [h[i] for i in order],
            [l[i] for i in order],
            fontsize=7,
            frameon=False,
            loc="upper left",
            bbox_to_anchor=(0.55, 1.0),
        )
    fig.tight_layout()
    fig.savefig(path + ".pdf", bbox_inches="tight")
    fig.savefig(path + ".png", dpi=300, bbox_inches="tight")


if __name__ == "__main__":
    os.makedirs("figures", exist_ok=True)
    w = per_seed(pd.read_csv("results_v2.csv"))
    s = summary(w)
    figure(s, "figures/fig3_crowd_level")
    s.round(1).to_csv("table2.csv", index=False)
    print(s.round(1).to_string(index=False))

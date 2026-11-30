"""Figures for the paper. Run: python paper_figures.py  ->  figures/fig1_layout.pdf and .png"""

import math
import os

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch, Polygon, Rectangle

from layout_data import (
    BEND_FILLS,
    DOOR,
    LAB_FRONT,
    OBSTACLES,
    ROUTE_A_ONLY,
    ROUTE_B_ONLY,
    ROUTE_C_ONLY,
    SHARED_BC,
    START_AREA,
)

# Okabe-Ito colours: readable for colour-blind readers and in greyscale print
COL = {
    "A": "#009E73",
    "B": "#E69F00",
    "C": "#0072B2",
    "BC": "#9E9E9E",
    "ALL": "#4D4D4D",
}
DECISION = "#D81B60"  # bright magenta-red for the decision points


def strip(start, end, width):
    """Corner points of a segment drawn as a rectangle of the given width."""
    (x0, y0), (x1, y1) = start, end
    L = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / L * width / 2, (x1 - x0) / L * width / 2
    return [
        (x0 + nx, y0 + ny),
        (x1 + nx, y1 + ny),
        (x1 - nx, y1 - ny),
        (x0 - nx, y0 - ny),
    ]


def seg(segs, name):
    return next(s for s in segs if s[0] == name)


def mid(segs, name):
    _, (x0, y0), (x1, y1), _ = seg(segs, name)
    return ((x0 + x1) / 2, (y0 + y1) / 2)


def plot_paper_layout(ax=None):
    if ax is None:
        _, ax = plt.subplots(figsize=(8, 7))
    groups = [
        (ROUTE_A_ONLY, "A"),
        (ROUTE_B_ONLY, "B"),
        (ROUTE_C_ONLY, "C"),
        (SHARED_BC, "BC"),
        (LAB_FRONT, "ALL"),
    ]
    for segs, g in groups:
        for _, s, e, w in segs:
            ax.add_patch(Polygon(strip(s, e, w), closed=True, color=COL[g], lw=0))
    for c, r, where in BEND_FILLS:
        ax.add_patch(Circle(c, r, color=COL[where[0]], lw=0))
    x0, y0, x1, y1 = START_AREA
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, color=COL["ALL"], lw=0))
    for bx0, by0, bx1, by1 in OBSTACLES:
        ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, color="black", lw=0))

    # route letters
    for text, xy, g in [
        ("A", (-47, -22), "A"),
        ("B", (3, -35), "B"),
        ("C", (52, -18), "C"),
    ]:
        ax.text(
            *xy,
            f"Route {text}",
            color=COL[g],
            fontsize=11,
            fontweight="bold",
            ha="center",
        )

    # landmarks: (text, point, text offset in points)
    marks = [
        ("Start (faculty entrance)", (0.0, 0.0), (12, 10)),
        ("Goal (Cezeri Lab door)", DOOR, (12, -10)),
        ("Stairs", mid(ROUTE_A_ONLY, "STAIRS"), (14, 0)),
        ("Indoor ramps (1.37 m)", mid(ROUTE_B_ONLY, "B3"), (14, 0)),
        ("Cafe door (0.91 m)", mid(ROUTE_B_ONLY, "B7"), (14, 8)),
        ("Terrace aisle (1.22 m)", mid(ROUTE_C_ONLY, "C5a"), (6, -22)),
        ("Front gate (1.52 m)", (23.4, -80.0), (-75, 20)),
    ]
    for text, xy, off in marks:
        ax.annotate(
            text,
            xy,
            xytext=off,
            textcoords="offset points",
            fontsize=8,
            va="center",
            arrowprops=dict(arrowstyle="-", lw=0.6, color="black"),
        )

    # replanning decision points: end of A1, B1, C1
    for segs, name in [
        (ROUTE_A_ONLY, "A1"),
        (ROUTE_B_ONLY, "B1"),
        (ROUTE_C_ONLY, "C1"),
    ]:
        ax.plot(
            *seg(segs, name)[2],
            marker="D",
            markersize=8,
            color=DECISION,
            markeredgecolor="white",
            markeredgewidth=1.2,
            zorder=5,
        )

    handles = [
        Patch(color=COL["A"], label="Route A only"),
        Patch(color=COL["B"], label="Route B only"),
        Patch(color=COL["C"], label="Route C only"),
        Patch(color=COL["BC"], label="Shared by B and C"),
        Patch(color=COL["ALL"], label="Shared by all routes"),
        Line2D(
            [],
            [],
            marker="D",
            ls="",
            color=DECISION,
            markeredgecolor="white",
            markersize=8,
            label="Replanning decision point",
        ),
    ]
    ax.legend(
        handles=handles,
        loc="center",
        bbox_to_anchor=(0.29, 0.42),
        fontsize=8,
        frameon=False,
    )
    ax.set_xlim(-78, 75)
    ax.set_ylim(-92, 12)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    return ax


if __name__ == "__main__":
    os.makedirs("figures", exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 6))
    plot_paper_layout(ax)
    fig.savefig("figures/fig1_layout.pdf", bbox_inches="tight")
    fig.savefig("figures/fig1_layout.png", dpi=300, bbox_inches="tight")

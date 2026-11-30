import sqlite3

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.patches import Patch
from shapely.geometry import LineString, box

from layout_data import *

COLOURS = {
    "A": "#2f8a57",
    "B": "#c97a12",
    "C": "#2b67b1",
    "BC": "#9a9a9a",  # shared by B and C
    "ALL": "#5b6770",
}  # shared by all three (start area, lab front)


def _fill(ax, poly, **kw):
    ax.fill(*poly.exterior.xy, **kw)


def plot_layout(area, exit_poly=None, waypoints=(), ax=None):
    if ax is None:
        _, ax = plt.subplots(figsize=(10, 9))

    # 1. the real walkable area as a pale background (includes the bend fills)
    _fill(ax, area, color="#ececec", zorder=0)
    for hole in area.interiors:
        ax.fill(*hole.xy, color="white", zorder=0)

    # 2. each part in its colour
    parts = [
        (ROUTE_A_ONLY, "A"),
        (ROUTE_B_ONLY, "B"),
        (ROUTE_C_ONLY, "C"),
        (SHARED_BC, "BC"),
        (LAB_FRONT, "ALL"),
    ]
    for segments, key in parts:
        for _, start_xy, end_xy, width in segments:
            seg = LineString([start_xy, end_xy]).buffer(width / 2, cap_style="flat")
            _fill(ax, seg, color=COLOURS[key], alpha=0.65, lw=0, zorder=1)
    _fill(ax, box(*START_AREA), color=COLOURS["ALL"], alpha=0.65, lw=0, zorder=1)

    # 3. gate posts and exit
    for obstacle in OBSTACLES:
        _fill(ax, box(*obstacle), color="black", zorder=3)
    if exit_poly is not None:
        _fill(ax, exit_poly, color="red", zorder=3)

    # 4. labelled points and waypoints
    for (x, y), label in [((0, 0), "START"), (M, "M"), (J, "J"), (DOOR, "DOOR")]:
        ax.plot(x, y, "ko", ms=4, zorder=4)
        ax.annotate(
            label,
            (x, y),
            xytext=(6, 6),
            textcoords="offset points",
            fontsize=9,
            fontweight="bold",
        )
    for x, y in waypoints:
        ax.plot(x, y, marker="x", color="red", ms=9, mew=2, zorder=4)

    ax.legend(
        handles=[
            Patch(color=COLOURS["A"], label="Route A only"),
            Patch(color=COLOURS["B"], label="Route B only"),
            Patch(color=COLOURS["C"], label="Route C only"),
            Patch(color=COLOURS["BC"], label="Shared by B and C"),
            Patch(color=COLOURS["ALL"], label="Shared by all"),
            Patch(color="red", label="Exit"),
            Patch(color="black", label="Gate posts"),
        ],
        loc="upper right",
        fontsize=8,
    )
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    return ax


def animate(traj_file, area, robot_id, out_gif):
    con = sqlite3.connect(traj_file)
    df = pd.read_sql_query("SELECT frame, id, pos_x, pos_y FROM trajectory_data", con)
    con.close()

    robot_frames = df.loc[df.id == robot_id, "frame"]
    df = df[df.frame.between(robot_frames.min(), robot_frames.max())]
    by_frame = dict(tuple(df.groupby("frame")))

    fig, ax = plt.subplots(figsize=(10, 9))
    plot_layout(area, ax=ax)
    crowd = ax.scatter([], [], s=4, c="0.3")
    robot = ax.scatter([], [], s=50, c="red", zorder=5)

    def draw(f):
        g = by_frame[f]
        crowd.set_offsets(g.loc[g.id != robot_id, ["pos_x", "pos_y"]].to_numpy())
        robot.set_offsets(g.loc[g.id == robot_id, ["pos_x", "pos_y"]].to_numpy())
        ax.set_title(f"frame {f}")
        return crowd, robot

    anim = FuncAnimation(fig, draw, frames=sorted(by_frame), interval=100)
    anim.save(out_gif, writer=PillowWriter(fps=10))
    plt.close(fig)


def animate_robot(traj_file, area, robot_id, every=2):
    con = sqlite3.connect(traj_file)
    df = pd.read_sql_query("SELECT frame, id, pos_x, pos_y FROM trajectory_data", con)
    con.close()

    # only the robot's trip, and every 2nd recorded frame to keep it light
    rf = df.loc[df.id == robot_id, "frame"]
    df = df[df.frame.between(rf.min(), rf.max())]
    keep = sorted(df.frame.unique())[::every]
    df = df[df.frame.isin(keep)].copy()

    df["who"] = np.where(df.id == robot_id, "robot", "crowd")
    df["size"] = np.where(df.id == robot_id, 8, 3)

    fig = px.scatter(
        df,
        x="pos_x",
        y="pos_y",
        animation_frame="frame",
        animation_group="id",
        color="who",
        size="size",
        size_max=8,
        color_discrete_map={"crowd": "grey", "robot": "red"},
        category_orders={"who": ["crowd", "robot"]},
    )

    # draw the walkable area outline (and holes, e.g. the gate posts) behind the dots
    rings = [area.exterior] + list(area.interiors)
    for ring in rings:
        x, y = ring.xy
        fig.add_trace(
            go.Scatter(
                x=list(x),
                y=list(y),
                mode="lines",
                line={"color": "black", "width": 1},
                showlegend=False,
                hoverinfo="skip",
            )
        )

    fig.update_yaxes(scaleanchor="x", scaleratio=1)  # 1 m looks the same both ways
    fig.update_layout(width=950, height=850)

    play = fig.layout.updatemenus[0].buttons[0].args[1]
    play["transition"]["duration"] = 0  # no gliding between frames
    play["frame"]["duration"] = 190  # 250 ms per frame

    return fig

"""Watch one crowd path at a time, to check the paths are what we meant.

For one path of one trip (trips_data.TRIPS), a few walkers go place 1 -> place 2;
when they have all arrived, a few walk back place 2 -> place 1. Nobody else is on
the campus. Saves an animation, and prints which segments the walkers walked
through (crossed the middle of), in the order walked, using the sheet's segment
names. Compare that list with "Segments, one by one" in the Trips tab.

    python trip_animation.py --list         numbered list of every path
    python trip_animation.py 6              path 6
    python trip_animation.py 6 --people 5   5 walkers each way (default 3)
    python trip_animation.py all            every path, one animation each

Output: figures/trips/<number>_<trip>_<path>.gif and .txt
"""

import argparse
import math
import os
import re
from collections import Counter

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.patches import Circle, Polygon

from layout_data import (
    LAB_FRONT,
    ROUTE_A_ONLY,
    ROUTE_B_ONLY,
    ROUTE_C_ONLY,
    SHARED_BC,
)

DT = 0.05  # s, same as the experiments
GAP = 4.0  # s between two walkers setting off
CAP = 600.0  # s: safety stop for one direction
TRACK_EVERY = 0.1  # s: positions kept for the segment check
FRAME_EVERY = 1.0  # s of walking per animation frame
FPS = 10  # animation frames per second, so the film runs 10x real time
PAUSE_FRAMES = 15  # still frames between the two directions

SEGMENTS = [
    s
    for lst in (ROUTE_A_ONLY, ROUTE_B_ONLY, ROUTE_C_ONLY, SHARED_BC, LAB_FRONT)
    for s in lst
]
# model name -> the name used in the sheet
SHEET_NAME = {"STAIRS": "Stairs", "TERRACE_END": "B11", "WALKWAY": "B12"}
DIRECTION_COLOUR = ["tab:blue", "tab:orange"]


def sheet_name(name):
    return SHEET_NAME.get(name, name)


def all_paths():
    """Every (place 1, place 2, path) in trips_data, numbered from 1."""
    from trips_data import TRIPS

    return [(p1, p2, path) for p1, p2, paths in TRIPS for path in paths]


def label(p1, p2, path):
    return f"{p1} <-> {p2}: {path['name']}"


# ------------------------------------------------------------- walking


def spot_number(walker, people, spots):
    """Which (start spot, end spot) pair walker number `walker` uses: the walkers are
    spread evenly over the list, first to last, so 3 walkers to the 9 terrace seats
    use seats 1, 5 and 9 rather than the first three."""
    if people <= 1 or spots <= 1:
        return 0
    if people >= spots:
        return walker % spots
    return round(walker * (spots - 1) / (people - 1))


def walk(area, spawn, target, path, waypoints, people, rng):
    """`people` walkers from place `spawn` to place `target` along one path.

    Returns (frames, arrivals, tracks, still_walking): frames = one {id: (x, y)} per
    FRAME_EVERY seconds; arrivals = [(frame number, (x, y))], where each walker was
    when it reached the destination (JuPedSim removes a walker the moment it steps
    into its destination zone); tracks = {id: [(x, y), ...]} every TRACK_EVERY seconds.
    """
    import jupedsim as jps

    from controller import SpeedController
    from crowds import RADIUS, SPEED_MEAN, make_direction, random_spot
    from models import agent_params, make_model
    from routes import build_stairs
    from trips_data import zones_for

    sim = jps.Simulation(model=make_model(), geometry=area, dt=DT)
    controller = SpeedController(build_stairs())
    pairs = [
        (s, t) for s in zones_for(spawn, path) for t in zones_for(target, path)
    ]  # places with several spots (terrace, cafe inside): walkers spread over them
    directions = [
        make_direction(sim, "", s, t, waypoints, 0, 0, 0, 1) for s, t in pairs
    ]

    frames, arrivals, tracks, last = [], [], {}, {}
    track_every, frame_every = round(TRACK_EVERY / DT), round(FRAME_EVERY / DT)
    added = 0
    while sim.elapsed_time() < CAP:
        if added < people and sim.elapsed_time() >= added * GAP:
            d = directions[spot_number(added, people, len(directions))]
            spot = random_spot(d.spawn_zone, rng)
            if not list(sim.agents_in_range(spot, 2 * RADIUS + 0.05)):
                aid = sim.add_agent(
                    agent_params(d.journey_id, d.first_stage, spot, SPEED_MEAN, RADIUS)
                )
                controller.register(aid, SPEED_MEAN)
                tracks[aid] = [spot]
                added += 1
        if added == people and sim.agent_count() == 0:
            break
        controller.update(sim)
        sim.iterate()
        now = {a.id: tuple(a.position) for a in sim.agents()}
        for aid in last.keys() - now.keys():  # arrived during this step
            arrivals.append((len(frames), last[aid]))
            tracks[aid].append(last[aid])
        last = now
        i = sim.iteration_count()
        if i % track_every == 0:
            for aid, p in now.items():
                tracks[aid].append(p)
        if i % frame_every == 0:
            frames.append(now)
    return frames, arrivals, tracks, sim.agent_count()


# ------------------------------------------------------- segment check


def segments_crossed(track):
    """Segments whose middle line the walker crossed, in the order walked."""
    hits = []
    for name, (x0, y0), (x1, y1), w in SEGMENTS:
        L = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for k in range(len(track) - 1):
            (px, py), (qx, qy) = track[k], track[k + 1]
            a = (px - cx) * ux + (py - cy) * uy  # along the segment, from its middle
            b = (qx - cx) * ux + (qy - cy) * uy
            if (a < 0 <= b) or (b < 0 <= a):
                f = a / (a - b)
                mx, my = px + (qx - px) * f, py + (qy - py) * f
                if abs(-(mx - cx) * uy + (my - cy) * ux) <= w / 2:
                    hits.append((k + f, sheet_name(name)))
                    break
    return [name for _, name in sorted(hits)]


def summary(title, tracks, still_walking):
    """Text: the segments each walker crossed, grouped."""
    lists = Counter(tuple(segments_crossed(t)) for t in tracks.values())
    n = len(tracks)
    lines = [f"{title}  ({n} walkers)"]
    for segs, count in lists.most_common():
        lines.append(f"  {count} of {n}: {','.join(segs)}")
    if still_walking:
        lines.append(f"  !! {still_walking} walker(s) still walking after {CAP:.0f} s")
    return lines


# ----------------------------------------------------------- drawing


def zone_corners(zone):
    (x0, y0), (x1, y1), w = zone
    L = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / L * w / 2, (x1 - x0) / L * w / 2
    return [
        (x0 + nx, y0 + ny),
        (x1 + nx, y1 + ny),
        (x1 - nx, y1 - ny),
        (x0 - nx, y0 - ny),
    ]


def draw_background(ax, area):
    from plotting import plot_layout

    plot_layout(area, ax=ax, places=False)
    if ax.get_legend():
        ax.get_legend().remove()


def make_film(out_gif, title, phases, places, waypoints, background):
    """phases: [(heading, frames, arrivals, colour)]; places: [(name, zones, colour)];
    waypoints: [((x, y), reach)]; background: function(ax) that draws the campus."""
    pts = [p for _, frames, _, _ in phases for fr in frames for p in fr.values()]
    pts += [c for _, zones, _ in places for z in zones for c in zone_corners(z)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    pad = 6.0
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    width_in = 9.0
    height_in = max(4.0, min(9.0, width_in * (y1 - y0) / (x1 - x0) + 1.0))

    fig, ax = plt.subplots(figsize=(width_in, height_in))
    background(ax)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    for name, (sx, sy), (ex, ey), w in SEGMENTS:  # segment names, as in the sheet
        mx, my = (sx + ex) / 2, (sy + ey) / 2
        if x0 < mx < x1 and y0 < my < y1:
            ax.text(
                mx,
                my,
                sheet_name(name),
                fontsize=6,
                color="0.35",
                ha="center",
                va="center",
                zorder=2,
            )
    for name, zones, colour in places:
        for z in zones:
            ax.add_patch(
                Polygon(
                    zone_corners(z), fc=colour, ec="k", lw=0.6, alpha=0.55, zorder=3
                )
            )
        c = zone_corners(zones[0])
        ax.annotate(
            name,
            c[0],
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=8,
            fontweight="bold",
            color=colour,
            zorder=6,
        )
    for (wx, wy), reach in waypoints:
        ax.add_patch(
            Circle((wx, wy), reach, fill=False, ls="--", lw=1.0, ec="crimson", zorder=4)
        )
        ax.annotate(
            "waypoint",
            (wx, wy),
            xytext=(4, -10),
            textcoords="offset points",
            fontsize=7,
            color="crimson",
            zorder=6,
        )

    timeline = []  # (phase number, frame or None for a pause)
    for k, (_, frames, _, _) in enumerate(phases):
        timeline += [(k, f) for f in range(len(frames))]
        if k < len(phases) - 1:
            timeline += [(k, None)] * PAUSE_FRAMES

    dots = ax.scatter([], [], s=28, zorder=7, edgecolors="k", linewidths=0.4)
    # where each walker arrived: a ring that stays (the walker itself disappears)
    rings = ax.scatter([], [], s=90, zorder=8, facecolors="none", linewidths=1.6)
    trails = {}
    head = ax.set_title(title, fontsize=9)

    def update(i):
        k, f = timeline[i]
        heading, frames, arrivals, colour = phases[k]
        walkers = len({aid for fr in frames for aid in fr})
        shown = f if f is not None else len(frames)
        arrived = [p for n, p in arrivals if n <= shown]
        rings.set_offsets(arrived or [[math.nan, math.nan]])
        rings.set_edgecolor(colour)
        count = f"arrived: {len(arrived)} of {walkers}"
        if f is None:
            head.set_text(f"{title}\n{heading}: {count}")
            dots.set_offsets([[math.nan, math.nan]])
            return
        now = frames[f]
        for aid, p in now.items():
            if aid not in trails:
                (trails[aid],) = ax.plot(
                    [], [], color=colour, lw=1.0, alpha=0.6, zorder=5
                )
                trails[aid].pts = []
            trails[aid].pts.append(p)
            trails[aid].set_data(*zip(*trails[aid].pts))
        dots.set_offsets(list(now.values()) or [[math.nan, math.nan]])
        dots.set_color(colour)
        dots.set_edgecolor("k")
        head.set_text(f"{title}\n{heading}   t = {f * FRAME_EVERY:.0f} s   {count}")

    fig.tight_layout()
    anim = FuncAnimation(fig, update, frames=len(timeline))
    anim.save(out_gif, writer=PillowWriter(fps=FPS), dpi=80)
    plt.close(fig)


# -------------------------------------------------------------- main


def run_one(number, area, people, seed):
    import numpy as np

    from trips_data import zones_for

    p1, p2, path = all_paths()[number - 1]
    rng = np.random.default_rng(seed)
    title = f"{number}. {label(p1, p2, path)}"
    phases, lines = [], [title]
    for k, (a, b, wps) in enumerate(
        [(p1, p2, path["via"]), (p2, p1, list(reversed(path["via"])))]
    ):
        frames, arrivals, tracks, still = walk(area, a, b, path, wps, people, rng)
        heading = f"{a} -> {b}"
        phases.append((heading, frames, arrivals, DIRECTION_COLOUR[k]))
        lines += summary(heading, tracks, still)

    places = [
        (p1, zones_for(p1, path), DIRECTION_COLOUR[0]),
        (p2, zones_for(p2, path), DIRECTION_COLOUR[1]),
    ]
    os.makedirs(os.path.join("figures", "trips"), exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", f"{p1}_{p2}_{path['name']}").strip("_")
    base = os.path.join("figures", "trips", f"{number:02d}_{slug}")
    make_film(
        base + ".gif",
        title,
        phases,
        places,
        path["via"],
        lambda ax: draw_background(ax, area),
    )
    with open(base + ".txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("saved", base + ".gif\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("which", nargs="?", help="path number, or 'all'")
    ap.add_argument("--list", action="store_true", help="list the paths and stop")
    ap.add_argument("--people", type=int, default=3, help="walkers each way")
    ap.add_argument("--seed", type=int, default=6)
    a = ap.parse_args()

    paths = all_paths()
    if a.list or not a.which:
        for n, (p1, p2, path) in enumerate(paths, start=1):
            print(f"{n:2d}. {label(p1, p2, path)}  (share {path['share']:.0%})")
        return

    from routes import build_layout

    area, _ = build_layout()
    numbers = range(1, len(paths) + 1) if a.which == "all" else [int(a.which)]
    for n in numbers:
        run_one(n, area, a.people, a.seed)


if __name__ == "__main__":
    main()

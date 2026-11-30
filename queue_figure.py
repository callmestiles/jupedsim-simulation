"""Figure: people near the cafe door over time, for one lunch (S3) and one
class-change (S2) trip in which the blind robot on Route B did not arrive.

Run from the project folder (next to sim.py):
    python queue_figure.py            # runs the two trips, then plots
    python queue_figure.py --plot-only  # re-plot from the saved .sqlite files

Output: figures/fig_queue.pdf and figures/fig_queue.png
"""

import argparse
import os
import sqlite3
import sys

# Settings must be in the environment BEFORE sim/crowd are imported.
os.environ["CROWD_SCALE"] = "1.0"  # the runs where Route B failed
os.environ["CROWD_MODEL"] = "CFSM"
os.environ.setdefault("B7_WIDTH", "0.91")

import matplotlib.pyplot as plt
from shapely.geometry import Point, Polygon

import layout_data as L

TRIPS = [  # (scenario, seed, label)
    ("S3", 9, "Lunch (S3), seed 9: the informed robot took Route C"),
    ("S2", 11, "Class change (S2), seed 11: the informed robot took Route B"),
]
REGION = ["B6", "B7"]  # the approach to the cafe door and the doors themselves
WARMUP = 300


def find_segments():
    """Map segment name -> (start_xy, end_xy, width) from the route lists."""
    segs = {}
    for lst in (
        L.ROUTE_A_ONLY,
        L.ROUTE_B_ONLY,
        L.ROUTE_C_ONLY,
        L.SHARED_BC,
        L.LAB_FRONT,
    ):
        for name, start, end, width in lst:
            segs[name] = (start, end, width)
    if "B6" not in segs or "B7" not in segs:
        sys.exit(f"B6/B7 not found; segments are: {list(segs)}")
    return segs


def rectangle(seg):
    """(start_xy, end_xy, width) -> rectangle polygon around the centre line."""
    (x1, y1), (x2, y2), w = seg[0], seg[1], seg[2]
    dx, dy = x2 - x1, y2 - y1
    n = (dx * dx + dy * dy) ** 0.5
    ox, oy = -dy / n * w / 2, dx / n * w / 2
    return Polygon(
        [(x1 + ox, y1 + oy), (x2 + ox, y2 + oy), (x2 - ox, y2 - oy), (x1 - ox, y1 - oy)]
    )


def run(scenario, seed, path):
    from routes import build_layout  # CHECK: use the same line as run_experiment.py
    from sim import run_trip

    area, _ = build_layout()
    res = run_trip(area, scenario, "B", seed, warmup=WARMUP, traj_file=path)
    print(scenario, seed, "time:", res["time"], "robot id:", res["robot_id"])
    return res["robot_id"]


def counts(path, region, robot_id):
    con = sqlite3.connect(path)
    meta = dict(con.execute("SELECT key, value FROM metadata").fetchall())
    fps = float(meta.get("fps", 20))
    rows = con.execute("SELECT frame, id, pos_x, pos_y FROM trajectory_data").fetchall()
    con.close()
    n_frames = max(r[0] for r in rows) + 1
    per_frame = [0] * n_frames
    robot_first, robot_at_door = None, None
    for frame, aid, x, y in rows:
        inside = region.contains(Point(x, y))
        if aid == robot_id:
            robot_first = frame if robot_first is None else min(robot_first, frame)
            if inside and robot_at_door is None:
                robot_at_door = frame
        elif inside:
            per_frame[frame] += 1
    # one value per second: average over the frames in that second
    step = max(int(round(fps)), 1)
    secs = [
        sum(per_frame[i : i + step]) / len(per_frame[i : i + step])
        for i in range(0, n_frames, step)
    ]
    t0 = robot_first / fps if robot_first is not None else WARMUP
    times = [i - t0 for i in range(len(secs))]
    door = robot_at_door / fps - t0 if robot_at_door is not None else None
    return times, secs, door


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plot-only", action="store_true")
    args = ap.parse_args()

    segs = find_segments()
    region = rectangle(segs[REGION[0]])
    for s in REGION[1:]:
        region = region.union(rectangle(segs[s]))

    os.makedirs("figures", exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(7, 5), sharex=True, sharey=True)
    for ax, (scen, seed, label) in zip(axes, TRIPS):
        path = f"figures/queue_{scen}_seed{seed}.sqlite"
        id_file = path + ".robot"
        if not args.plot_only:
            rid = run(scen, seed, path)
            open(id_file, "w").write(str(rid))
        rid = int(open(id_file).read())
        t, n, door = counts(path, region, rid)
        ax.plot(t, n, color="#0072B2", lw=1.2)
        ax.axvline(0, color="#D81B60", ls="--", lw=1)
        ax.text(
            5,
            ax.get_ylim()[1] * 0.85 if ax.get_ylim()[1] > 0 else 1,
            "robot departs",
            color="#D81B60",
            fontsize=8,
        )
        if door is not None:
            ax.axvline(door, color="#4D4D4D", ls=":", lw=1)
            ax.text(door + 5, 1, "robot reaches the door", color="#4D4D4D", fontsize=8)
        ax.set_title(label, fontsize=9, loc="left")
        ax.set_ylabel("People near\nthe cafe door")
        ax.grid(alpha=0.3)
        print(
            scen,
            seed,
            "people near door at departure:",
            round(n[t.index(min(t, key=abs))], 1),
            "| robot at door (s):",
            door,
        )
    axes[-1].set_xlabel("Time relative to the robot's departure (s)")
    fig.tight_layout()
    fig.savefig("figures/fig_queue.pdf")
    fig.savefig("figures/fig_queue.png", dpi=300)
    print("Saved figures/fig_queue.pdf and .png")


if __name__ == "__main__":
    main()

"""Check 3: is the jam at the cafe door a complete gridlock?

Uses the trajectory files already saved by queue_figure.py (no new runs).
Counts how many people get THROUGH the door (from B6 to B8 or the other way)
in each minute, relative to the robot's departure. Normal flow at k = 1.0 is
roughly 40 people per minute through this door (stream 6, both directions);
a gridlock shows up as this number dropping to about 0 and staying there.

Run from the project folder:  python gridlock_check.py
"""

import glob
import sqlite3

from shapely.geometry import Point, Polygon

import layout_data as L


def segments():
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
    return segs


def rectangle(seg):
    (x1, y1), (x2, y2), w = seg
    dx, dy = x2 - x1, y2 - y1
    n = (dx * dx + dy * dy) ** 0.5
    ox, oy = -dy / n * w / 2, dx / n * w / 2
    return Polygon(
        [(x1 + ox, y1 + oy), (x2 + ox, y2 + oy), (x2 - ox, y2 - oy), (x1 - ox, y1 - oy)]
    )


S = segments()
SIDE = {"B6": rectangle(S["B6"]), "B8": rectangle(S["B8"])}  # the two sides of the door


def check(path):
    robot = int(open(path + ".robot").read())
    con = sqlite3.connect(path)
    fps = float(
        dict(con.execute("SELECT key, value FROM metadata").fetchall()).get("fps", 20)
    )
    rows = con.execute(
        "SELECT frame, id, pos_x, pos_y FROM trajectory_data ORDER BY frame"
    ).fetchall()
    con.close()
    t0 = min(f for f, i, x, y in rows if i == robot) / fps
    last_side, passes = {}, []
    for f, i, x, y in rows:
        if i == robot:
            continue
        p = Point(x, y)
        side = (
            "B6" if SIDE["B6"].contains(p) else "B8" if SIDE["B8"].contains(p) else None
        )
        if side is None:
            continue
        if i in last_side and last_side[i] != side:
            passes.append(f / fps - t0)  # crossed the door
        last_side[i] = side
    print(f"\n{path}  (time 0 = robot departs)")
    for start in range(-300, 900, 60):
        n = sum(start <= t < start + 60 for t in passes)
        print(
            f"  {start:5d} to {start + 60:5d} s: {n:3d} people through the door  "
            + "#" * n
        )


for path in sorted(glob.glob("figures/queue_*.sqlite")):
    check(path)

"""Check 2: what did the informed robot see at departure in the failing seeds?

For the 12 seeds where the blind robot failed at k = 1.0 (6 in S2, 6 in S3),
run each one only up to the robot's departure and print
  - the estimated time on each route (Equation 5), and the choice
  - how many people were on each part of Route B at that moment.

Run from the project folder (next to sim.py):  python departure_check.py
Each run stops 1 s after departure, so it is quick.
"""

import os

os.environ["CROWD_SCALE"] = "1.0"
os.environ["CROWD_MODEL"] = "CFSM"
os.environ.setdefault("B7_WIDTH", "0.91")

from shapely.geometry import Point, Polygon

import layout_data as L
import sim

SEEDS = {"S3": [9, 10, 13, 18, 21, 24], "S2": [7, 10, 11, 22, 23, 25]}
PARTS = {  # parts of Route B to count people on
    "lobby (B0-B1)": ["B0", "B1"],
    "ramps (B2-B4)": ["B2", "B3", "B4"],
    "to door (B5-B6)": ["B5", "B6"],
    "door (B7)": ["B7"],
}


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


SEGS = segments()
REGIONS = {}
for label, names in PARTS.items():
    poly = rectangle(SEGS[names[0]])
    for nm in names[1:]:
        poly = poly.union(rectangle(SEGS[nm]))
    REGIONS[label] = poly

# Wrap the estimate so we can see what it returns at departure.
_original = sim.estimate_route_time
seen = {}


def logged(simulation, segs, *args, **kwargs):
    t = _original(simulation, segs, *args, **kwargs)
    first = segs[0] if isinstance(segs[0], str) else segs[0][0]
    route = first[0]  # 'A', 'B' or 'C'
    if route not in seen:  # only the departure estimate
        seen[route] = t
        if route == "B":
            pos = [a.position for a in simulation.agents()]
            seen["counts"] = {
                lab: sum(poly.contains(Point(p)) for p in pos)
                for lab, poly in REGIONS.items()
            }
    return t


sim.estimate_route_time = logged


def build_area():
    from routes import build_layout  # CHECK: use the same line as run_experiment.py

    return build_layout()


def main():
    area, _ = build_area()
    header = (
        f"{'scen':4} {'seed':>4} {'T_A':>6} {'T_B':>6} {'T_C':>6} {'choice':>6}  "
        + "  ".join(f"{k:>15}" for k in PARTS)
    )
    print(header)
    for scen, seeds in SEEDS.items():
        for seed in seeds:
            seen.clear()
            res = sim.run_trip(area, scen, "informed", seed, warmup=300, cap=1)
            c = seen.get("counts", {})
            print(
                f"{scen:4} {seed:>4} {seen.get('A', 0):6.1f} {seen.get('B', 0):6.1f} "
                f"{seen.get('C', 0):6.1f} {res['choice']:>6}  "
                + "  ".join(f"{c.get(k, 0):>15}" for k in PARTS)
            )


if __name__ == "__main__":
    main()

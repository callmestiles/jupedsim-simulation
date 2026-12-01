"""Connected layout of the three routes (unfolded, with bends).

Every segment keeps its measured length and width; only the directions are chosen
so that B and C meet at M and all routes meet at J. Units: metres. y points "north".
Generated 13 Nov 2026 from the Route Measurements tab (walkway = 43.25 m x 3.89 m).
"""

import os

# Cafe porch (B7): outer door -> glass box -> inner door, with the two doors at
# opposite sides of the box (outer door on the left walking in from the faculty,
# inner door on the right). Measured 30 Nov 2026; both doors assumed always open.
FT = 0.3048  # m per foot
PORCH_OUTER_DOOR = 3.2 * FT  # 0.98 m
PORCH_INNER_DOOR = 3.2 * FT  # 0.98 m
PORCH_BOX_WIDTH = 8.5 * FT  # 2.59 m
PORCH_WALL = 0.15  # m: thickness of the glass wall / door frame at each door
# B7_WIDTH sets both doors at once (sensitivity runs, e.g. B7_WIDTH=1.82).
if "B7_WIDTH" in os.environ:
    PORCH_OUTER_DOOR = PORCH_INNER_DOOR = float(os.environ["B7_WIDTH"])
B7_WIDTH = PORCH_BOX_WIDTH  # the B7 segment is the box; its doors are cut out in routes.porch_pieces()

# Terrace seat pockets: people sit down / get up at the tables beside the terrace
# strip (TERRACE_END, x 23.25..29.45, y -81.145..-78.855), not on it. Three small
# pockets of floor on the table side (south), 1 m along the strip and 0.8 m deep.
TERRACE_POCKET_X = (
    28.2,
    26.4,
    24.6,
)  # centres; M is at x = 29.45, the front gate at 23.25
TERRACE_POCKETS = [
    (
        x - 0.5,
        -81.95,
        x + 0.5,
        -81.10,
    )  # (xmin, ymin, xmax, ymax); overlaps the strip edge by 4.5 cm
    for x in TERRACE_POCKET_X
]

START_AREA = (
    -2.0,
    -2.0,
    2.0,
    2.0,
)  # minx, miny, maxx, maxy (4 m x 4 m); robot starts at (0, 0)

# (segment, start_xy, end_xy, width_m)
ROUTE_A_ONLY = [  # start area -> J (195.93 m)
    ("A1", (-2.0, 0.0), (-34.055, 1.702), 3.96),
    ("A2", (-34.055, 1.702), (-55.724, 2.853), 2.04),
    ("A3", (-55.724, 2.853), (-64.013, 3.293), 1.98),
    ("A4", (-64.013, 3.293), (-64.788, -6.978), 8.23),
    ("A5", (-64.788, -6.978), (-65.179, -12.163), 3.05),
    ("A6", (-65.179, -12.163), (-67.332, -40.682), 2.9),
    ("A7", (-67.332, -40.682), (-68.476, -55.839), 2.83),
    ("STAIRS", (-68.476, -55.839), (-68.614, -57.664), 1.68),
    ("A8", (-68.614, -57.664), (-70.3, -80.0), 2.8),
    ("A9", (-70.3, -80.0), (-20.0, -80.0), 3.96),
]

ROUTE_B_ONLY = [  # start area -> M (102.89 m)
    ("B0", (0.0, -2.0), (-0.462, -4.548), 3.66),
    ("B1", (-0.462, -4.548), (-3.656, -22.161), 3.66),
    ("B2", (-3.656, -22.161), (-7.528, -43.513), 1.37),
    ("B3", (-7.528, -43.513), (-8.028, -46.268), 1.37),
    ("B4", (-8.028, -46.268), (-9.866, -56.403), 1.37),
    ("B5", (-9.866, -56.403), (-7.108, -57.819), 2.13),
    ("B6", (-7.108, -57.819), (5.79, -64.445), 3.35),
    (
        "B7",
        (5.79, -64.445),
        (9.17, -66.181),
        B7_WIDTH,
    ),  # cafe porch, 3.8 m door to door
    ("B8", (9.17, -66.181), (15.307, -69.334), 1.98),
    ("B9", (15.307, -69.334), (29.45, -76.6), 1.83),
    ("B10", (29.45, -76.6), (29.45, -80.0), 1.37),
]

ROUTE_C_ONLY = [  # start area -> M (136.0 m; C5a = first 12.8 m of C5)
    ("C1", (2.0, 0.0), (43.103, -26.675), 2.13),
    ("C2", (43.103, -26.675), (67.429, -42.462), 2.13),
    ("C3", (67.429, -42.462), (46.094, -74.27), 4.11),
    ("C4", (46.094, -74.27), (42.25, -80.0), 4.11),
    ("C5a", (42.25, -80.0), (29.45, -80.0), 1.22),
]

SHARED_BC = [  # M -> J (49.45 m): last 6.2 m of terrace + walkway
    ("TERRACE_END", (29.45, -80.0), (23.25, -80.0), 2.29),
    ("WALKWAY", (23.25, -80.0), (-20.0, -80.0), 3.89),
]

LAB_FRONT = [  # J -> lab door (6.9 m), all routes
    ("LAB_FRONT", (-20.0, -80.0), (-20.0, -86.9), 2.74),
]

# Corners where a route bends: fill with a circle so the strip has no notch.
BEND_FILLS = [  # (centre_xy, radius_m, where)
    ((-64.013, 3.293), 0.99, "A3/A4"),
    ((-70.3, -80.0), 1.4, "A8/A9"),
    ((-9.866, -56.403), 0.685, "B4/B5"),
    ((29.45, -76.6), 0.685, "B9/B10"),
    ((67.429, -42.462), 1.065, "C2/C3"),
    ((42.25, -80.0), 0.61, "C4/C5a"),
]

M = (29.45, -80.0)  # B joins C's terrace aisle
J = (-20.0, -80.0)  # lab junction on the walkway
DOOR = (-20.0, -86.9)  # Cezeri Lab door (end of LAB_FRONT)

# Parts removed from the walkable area: (minx, miny, maxx, maxy)
OBSTACLES = [
    (23.25, -81.145, 23.55, -80.76),  # front gate for diamond cafe, south post
    (23.25, -79.24, 23.55, -78.855),  # front gate for diamond cafe, north post
]

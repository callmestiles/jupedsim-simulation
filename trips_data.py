"""Crowd trips between places (replaces the streams in streams_data.py).

Copied from the Places and Trips tabs of the study sheet on 30 Nov 2026.

How busy a trip is follows from how busy its two places are:
    trip weight = score(place 1) x score(place 2)      (none 0, low 1, medium 2, high 3)
Each trip's walkers are split between its paths by the path shares, and
    people per minute on a path (both directions) = k x UNIT_RATE x trip weight x share
where k is the crowd level (CROWD_SCALE, as before).
"""

import math

from layout_data import ROUTE_A_ONLY, ROUTE_B_ONLY, ROUTE_C_ONLY, TERRACE_POCKET_X
from streams_data import ZONES  # the measured 1 m zones from v1

# ---------------------------------------------------------------- places

# "Beyond the stairs" people join or leave A8 at a side path a few metres
# below the stairs. Distance from the bottom of the stairs, along A8:
GATE_ON_A8 = 5.0  # m  (TO CONFIRM on site)


def zone_along(segments, name, distance, length=1.0):
    """A 1 m zone across a segment, `distance` metres from its start (same format as ZONES)."""
    for seg_name, (x0, y0), (x1, y1), width in segments:
        if seg_name == name:
            L = math.hypot(x1 - x0, y1 - y0)
            ux, uy = (x1 - x0) / L, (y1 - y0) / L
            start = (x0 + ux * distance, y0 + uy * distance)
            end = (start[0] + ux * length, start[1] + uy * length)
            return (start, end, width)
    raise ValueError(f"No segment called {name}")


# The faculty entrance has one zone per route: a person leaves (or arrives)
# by the door of the route their path uses.
FACULTY = "Faculty entrance"
FACULTY_ZONE = {
    "A": ZONES["ENTRANCE_A"],
    "B": ZONES["ENTRANCE_B"],
    "C": ZONES["ENTRANCE_C"],
}

# Terrace seats: people sit down / get up in the seat pockets beside the terrace
# strip (layout_data.TERRACE_POCKETS), not on the strip and not at junction M.
# Each terrace trip is shared equally between the three pockets.
TERRACE_SPOTS = [
    (
        (x + 0.5, -81.55),
        (x - 0.5, -81.55),
        0.8,
    )  # fills the pocket: 1 m long, 0.8 m deep
    for x in TERRACE_POCKET_X
]

PLACE_ZONES = {  # each place: one or more spawn/exit zones
    "Plaza": [ZONES["PLAZA"]],  # gate to the bus area
    "Beyond the stairs": [
        zone_along(ROUTE_A_ONLY, "A8", GATE_ON_A8)
    ],  # gate to the gym etc.
    "Cafe inside": [ZONES["COUNTER"]],  # B8
    "Cafe terrace": TERRACE_SPOTS,
}

# Busy level of each place in each scenario (Places tab)
LEVELS = {
    FACULTY: {"S1": "low", "S2": "high", "S3": "medium"},
    "Cafe inside": {"S1": "low", "S2": "medium", "S3": "high"},
    "Cafe terrace": {"S1": "low", "S2": "medium", "S3": "high"},
    "Plaza": {"S1": "low", "S2": "high", "S3": "medium"},
    "Beyond the stairs": {"S1": "low", "S2": "medium", "S3": "medium"},
}
SCORE = {"none": 0, "low": 1, "medium": 2, "high": 3}

# People per minute (both directions) for one unit of trip weight, at k = 1.
# PROVISIONAL until the crowd counts: v1 had 40 people/min through the cafe
# doors at lunch at k = 1, and the cafe doors' lunch load is 18.2 units
# (Segment Load tab), so 40 / 18.2 = 2.2. The counts will replace these,
# one value per scenario.
UNIT_RATE = {"S1": 2.2, "S2": 2.2, "S3": 2.2}


def trip_weight(place_1, place_2, scenario):
    return SCORE[LEVELS[place_1][scenario]] * SCORE[LEVELS[place_2][scenario]]


# ---------------------------------------------------------------- paths


def waypoint(segments, name):
    """Middle of a segment, reached within half its width (same as the robot's waypoints)."""
    for seg_name, (x0, y0), (x1, y1), width in segments:
        if seg_name == name:
            return ((x0 + x1) / 2, (y0 + y1) / 2), width / 2
    raise ValueError(f"No segment called {name}")


# JuPedSim walks people the shortest way to the next stage, so a path only
# needs waypoints where the shortest way is NOT the path we want.
A6 = waypoint(ROUTE_A_ONLY, "A6")  # forces Route A (outdoor stairs)
A9 = waypoint(ROUTE_A_ONLY, "A9")  # forces the walk along A9 / the walkway
B2 = waypoint(ROUTE_B_ONLY, "B2")  # forces Route B (ramps)
B9 = waypoint(ROUTE_B_ONLY, "B9")  # forces the walk through the cafe
C3 = waypoint(ROUTE_C_ONLY, "C3")  # forces Route C (road)

# (place 1, place 2, paths). Each path: name, share, waypoints in the order
# walked from place 1 to place 2, and which faculty door it uses (if any).
TRIPS = [
    (
        FACULTY,
        "Plaza",
        [
            {"name": "Only path", "share": 1.0, "via": [], "door": "A"},
        ],
    ),
    (
        FACULTY,
        "Beyond the stairs",
        [
            {
                "name": "Route A (outdoor stairs)",
                "share": 0.7,
                "via": [A6],
                "door": "A",
            },
            {
                "name": "Through the cafe",
                "share": 0.2,
                "via": [B2, B9, A9],
                "door": "B",
            },
            {"name": "Along the road", "share": 0.1, "via": [C3, A9], "door": "C"},
        ],
    ),
    (
        FACULTY,
        "Cafe inside",
        [
            {"name": "Cafe doors", "share": 0.8, "via": [B2], "door": "B"},
            {"name": "Road and terrace door", "share": 0.2, "via": [C3], "door": "C"},
        ],
    ),
    (
        FACULTY,
        "Cafe terrace",
        [
            {"name": "Through the cafe", "share": 0.9, "via": [B2, B9], "door": "B"},
            {"name": "Along the road", "share": 0.1, "via": [C3], "door": "C"},
        ],
    ),
    (
        "Plaza",
        "Beyond the stairs",
        [
            {"name": "Only path", "share": 1.0, "via": []},
        ],
    ),
    (
        "Plaza",
        "Cafe inside",
        [
            {"name": "Route B (through the faculty)", "share": 0.6, "via": [B2]},
            {"name": "Route A (down the stairs)", "share": 0.4, "via": [A6, A9]},
        ],
    ),
    (
        "Plaza",
        "Cafe terrace",
        [
            {"name": "Route B (through the faculty)", "share": 0.6, "via": [B2, B9]},
            {"name": "Route A (down the stairs)", "share": 0.4, "via": [A6, A9]},
        ],
    ),
    (
        "Beyond the stairs",
        "Cafe inside",
        [
            {"name": "Only path", "share": 1.0, "via": [A9]},
        ],
    ),
    (
        "Beyond the stairs",
        "Cafe terrace",
        [
            {"name": "Only path", "share": 1.0, "via": [A9]},
        ],
    ),
    (
        "Cafe inside",
        "Cafe terrace",
        [
            {"name": "Only path", "share": 1.0, "via": []},
        ],
    ),
]


def zones_for(place, path):
    """The spawn/exit zones of a place for one path (the faculty depends on the door used)."""
    if place == FACULTY:
        return [FACULTY_ZONE[path["door"]]]
    return PLACE_ZONES[place]

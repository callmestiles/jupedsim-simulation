"""Crowd streams: where people appear and leave, and how many per minute.

Each zone is a 1 m long piece of path: (start_xy, end_xy, width_m), same format as layout_data.py.
People appear at a random free spot inside a zone and leave when they reach the zone at the other end.
Rates are people per minute for BOTH directions together (half go each way), from Dunamis's
estimates of the busiest minute (14 Nov 2026). S1 = quiet, S2 = class change, S3 = lunch.
"""

ZONES = {
    "ENTRANCE_A": ((-2.0, 0.0), (-2.999, 0.053), 3.96),  # A1
    "ENTRANCE_B": ((0.0, -2.0), (-0.178, -2.984), 3.66),  # B0
    "ENTRANCE_C": ((2.0, 0.0), (2.839, -0.544), 2.13),  # C1
    "PLAZA": ((-64.363, -1.344), (-64.438, -2.341), 8.23),  # A4
    "STAIRS_BOTTOM": ((-68.614, -57.664), (-68.689, -58.661), 2.8),  # A8
    "A9_FAR_END": ((-70.3, -80.0), (-69.3, -80.0), 3.96),  # A9
    "LOBBY": ((-3.478, -21.177), (-3.656, -22.161), 3.66),  # B1
    "COUNTER": ((11.794, -67.529), (12.683, -67.986), 1.98),  # B8
    "BACK_GATE": ((42.807, -79.17), (42.25, -80.0), 4.11),  # C4
    "TERRACE_M": ((29.45, -80.0), (28.45, -80.0), 2.29),  # TERRACE_END
}

# ST7 needs a waypoint: otherwise the shortest way from the entrance to the back gate is through B.
C_ROAD_WAYPOINT = ((55.266, -34.569), 1.065)  # middle of C2, reach = half its width

STREAMS = [  # (name, end_1, end_2, waypoints, {scenario: people per minute, both directions})
    ("ST1 A-entrance", "ENTRANCE_A", "PLAZA", [], {"S1": 5, "S2": 35, "S3": 32}),
    (
        "ST2a A-stairs to plaza",
        "STAIRS_BOTTOM",
        "PLAZA",
        [],
        {"S1": 2.5, "S2": 15, "S3": 17.5},
    ),
    (
        "ST2b A-stairs to entrance",
        "STAIRS_BOTTOM",
        "ENTRANCE_A",
        [],
        {"S1": 2.5, "S2": 15, "S3": 17.5},
    ),
    (
        "ST3 Walkway to terrace",
        "A9_FAR_END",
        "TERRACE_M",
        [],
        {"S1": 5, "S2": 40, "S3": 40},
    ),
    ("ST4 B-building", "ENTRANCE_B", "LOBBY", [], {"S1": 5, "S2": 30, "S3": 45}),
    ("ST5 B-through", "LOBBY", "COUNTER", [], {"S1": 5, "S2": 40, "S3": 40}),
    (
        "ST7 C-road",
        "ENTRANCE_C",
        "BACK_GATE",
        [C_ROAD_WAYPOINT],
        {"S1": 5, "S2": 15, "S3": 15},
    ),
    (
        "ST8 Terrace-through",
        "BACK_GATE",
        "TERRACE_M",
        [],
        {"S1": 5, "S2": 15, "S3": 15},
    ),
]

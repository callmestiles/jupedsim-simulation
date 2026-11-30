import math

from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from layout_data import *

ROUTE_A = [  # (segment, length_m, width_m)
    ("A1", 32.1, 3.96),
    ("A2", 21.7, 2.04),
    ("A3", 8.3, 1.98),
    ("A4", 10.3, 8.23),  # hexagon plaza
    ("A5", 5.2, 3.05),
    ("A6", 28.6, 2.90),
    ("A7", 15.2, 2.83),
    ("STAIRS", 1.83, 1.68),
    ("A8", 22.4, 2.80),
    ("A9", 50.3, 3.96),
    ("A10", 6.9, 2.74),
]

ROUTE_B = [  # (segment, length_m, width_m)
    ("B0", 2.59, 3.66),  # entrance step + landing; width not measured, assumed = B1
    ("B1", 17.9, 3.66),  # lobby
    ("B2", 21.7, 1.37),  # ramp down
    ("B3", 2.8, 1.37),  # ramp landing (turn)
    ("B4", 10.3, 1.37),  # second ramp
    ("B5", 3.1, 2.13),
    ("B6", 14.5, 3.35),  # corridor
    ("B7", 3.8, 0.91),  # double glass doors
    ("B8", 6.9, 1.98),  # counter
    ("B9", 15.9, 1.83),  # aisle to terrace door
    ("B10", 3.4, 1.37),  # threshold
    ("B11", 6.2, 2.29),  # end of terrace -> front gate (shared with C5's last part)
    ("B12", 43.25, 3.89),  # shared walkway (average of B12 and C6)
    ("B13", 6.9, 2.74),  # lab front (shared by all)
]

ROUTE_C = [  # (segment, length_m, width_m)
    ("C1", 49.0, 2.13),  # hedge path, then pavement only (road excluded)
    ("C2", 29.0, 2.13),  # pavement only
    ("C3", 38.3, 4.11),  # slope down
    ("C4", 6.9, 4.11),  # -> back gate
    ("C5", 19.0, 1.22),  # terrace aisle -> front gate
    ("C6", 43.25, 3.89),  # shared walkway (average of B12 and C6)
    ("C7", 6.9, 2.74),  # lab front (shared by all)
]


def build_strip(segments):
    pieces = []
    x = 0.0
    for name, length, width in segments:
        new_piece = box(x, -width / 2, x + length, width / 2)
        pieces.append(new_piece)
        x += length
    return unary_union(pieces), x


def segment_span(segments, name):
    """Return (x_start, x_end) of the segment called `name`."""
    x = 0.0
    for seg_name, length, width in segments:
        if name == seg_name:
            return x, x + length
        x += length
    raise ValueError(f"No segment called {name}")


def build_layout():
    pieces = [box(*START_AREA)]
    lengths = []
    for segments in (ROUTE_A_ONLY, ROUTE_B_ONLY, ROUTE_C_ONLY, SHARED_BC, LAB_FRONT):
        total = 0
        for _, start_xy, end_xy, width in segments:
            pieces.append(
                LineString([start_xy, end_xy]).buffer(width / 2, cap_style="flat")
            )
            total += LineString([start_xy, end_xy]).length
        lengths.append(total)

    for centre_xy, radius, _ in BEND_FILLS:
        pieces.append(Point(centre_xy).buffer(radius))

    area = unary_union(pieces)
    area = area.buffer(0.01, join_style="mitre").buffer(-0.01, join_style="mitre")
    for obstacle in OBSTACLES:
        area = area.difference(box(*obstacle))
    return area, lengths


def segment_polygon(segments, name):
    """The rectangle for one named segment."""
    for seg_name, start_xy, end_xy, width in segments:
        if seg_name == name:
            return LineString([start_xy, end_xy]).buffer(width / 2, cap_style="flat")
    raise ValueError(f"No segment called {name}")


def exit_area(depth=0.5):
    """The last `depth` metres of the lab front, in front of the door."""
    _, _, end_xy, width = LAB_FRONT[0]
    x, y = end_xy
    return box(x - width / 2, y, x + width / 2, y + depth)


def stair_area(segments, name, down_forward, length=None):
    """(polygon, down_vector) for stairs on one segment.

    down_forward: True if walking start -> end goes DOWN the stairs.
    length: None = the whole segment; a number = only the first `length` metres.
    """
    for seg_name, start, end, width in segments:
        if seg_name == name:
            magnitude = math.hypot(end[0] - start[0], end[1] - start[1])
            u = ((end[0] - start[0]) / magnitude, (end[1] - start[1]) / magnitude)
            if length is not None:
                end = (start[0] + u[0] * length, start[1] + u[1] * length)
            poly = LineString([start, end]).buffer(width / 2, cap_style="flat")
            down = u if down_forward else (-u[0], -u[1])
            return poly, down

    raise ValueError(f"no segment called {name}")


def build_stairs():
    """Every stair area in the model, for the SpeedController."""
    return [
        stair_area(ROUTE_A_ONLY, "STAIRS", down_forward=True),
        stair_area(ROUTE_B_ONLY, "B0", down_forward=False, length=0.305),
    ]

"""What the bottleneck-aware robot watches: the narrow spots on each route.

At each narrow spot the robot looks at two things (decided 2 Dec 2026):
  - queue: how many people within WATCH_RADIUS of the spot are stuck, i.e. moving
    slower than SLOW_SPEED (people walking past, sitting down or getting up are
    moving normally, so they do not count);
  - rate: how many people crossed the spot in the last WATCH_WINDOW seconds.
The wait at the spot is how long the queue takes to get through:
    wait = queue / rate
Guards: with fewer than QUEUE_MIN stuck people there is no wait; with QUEUE_MIN or
more stuck and nobody getting through for WATCH_WINDOW seconds, the spot is
"blocked" (wait = BLOCKED_WAIT, the trip limit).
(First version, Little's law over everyone near the spot, gave false waits when only
a few people were around: 3 people and 2 crossings in 30 s looked like 37 s.)

The robot gets the same information as the informed robot (where everyone is);
it only uses it differently. The crossing record is kept all the time, as fixed
campus sensors would, so the robot never stops to watch.
"""

import math
from collections import deque

from layout_data import (
    OBSTACLES,
    PORCH_INNER_DOOR,
    ROUTE_A_ONLY,
    ROUTE_B_ONLY,
    ROUTE_C_ONLY,
)

WATCH_RADIUS = 5.0  # m: the queue is counted this close to the spot
SLOW_SPEED = 0.5  # m/s: slower than this counts as stuck in the queue
WATCH_WINDOW = 30.0  # s: "getting through" = crossings in this long
QUEUE_MIN = 3  # stuck people: fewer than this, no wait
BLOCKED_WAIT = 900.0  # s: people stuck but nobody getting through (= trip limit)


class Spot:
    """A narrow spot: a line people cross, its centre, its width and its routes."""

    def __init__(self, name, end_1, end_2, width, routes):
        self.name = name
        self.line = (end_1, end_2)
        self.centre = ((end_1[0] + end_2[0]) / 2, (end_1[1] + end_2[1]) / 2)
        # only people this close to the centre can have just crossed the line
        self.reach = math.dist(end_1, end_2) / 2 + 1.0
        self.width = width  # m, the narrowest part (for the paper's table)
        self.routes = routes  # which robot routes pass it, e.g. "BC"


def across(segments, name):
    """The line across a segment at its middle: (end_1, end_2)."""
    for seg_name, (x0, y0), (x1, y1), w in segments:
        if seg_name == name:
            L = math.hypot(x1 - x0, y1 - y0)
            nx, ny = -(y1 - y0) / L * w / 2, (x1 - x0) / L * w / 2
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            return (cx + nx, cy + ny), (cx - nx, cy - ny)
    raise ValueError(f"No segment called {name}")


def front_gate():
    """The line between the two front gate posts (layout_data.OBSTACLES)."""
    (sx0, _, sx1, s_top), (_, n_bottom, _, _) = OBSTACLES  # south post, north post
    x = (sx0 + sx1) / 2
    return (x, s_top), (x, n_bottom), n_bottom - s_top


GATE_1, GATE_2, GATE_WIDTH = front_gate()
SPOTS = [
    Spot("Stairs", *across(ROUTE_A_ONLY, "STAIRS"), 1.68, "A"),
    Spot("Cafe porch", *across(ROUTE_B_ONLY, "B7"), PORCH_INNER_DOOR, "B"),
    Spot("B10", *across(ROUTE_B_ONLY, "B10"), 1.37, "B"),
    Spot("Front gate", GATE_1, GATE_2, GATE_WIDTH, "BC"),
    Spot("C5a", *across(ROUTE_C_ONLY, "C5a"), 1.22, "C"),
]


def _crossed(p, q, a, b):
    """True if the step p -> q crosses the line a - b."""

    def side(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])

    d1, d2 = side(a, b, p), side(a, b, q)
    d3, d4 = side(p, q, a), side(p, q, b)
    return (d1 > 0) != (d2 > 0) and (d3 > 0) != (d4 > 0)


class Watch:
    """Keeps everyone's speed, and the times people crossed each spot in the last
    WATCH_WINDOW seconds. Call update(sim) regularly (every 0.5 s is enough)."""

    def __init__(self):
        self.last = {}  # agent id -> position at the previous update
        self.last_t = None
        self.speed = {}  # agent id -> speed since the previous update, m/s
        self.times = {s.name: deque() for s in SPOTS}

    def update(self, sim):
        t = sim.elapsed_time()
        now = {a.id: tuple(a.position) for a in sim.agents()}
        step = t - self.last_t if self.last_t is not None else None
        self.speed = {}
        for aid, q in now.items():
            p = self.last.get(aid)
            if p is None:
                continue  # just appeared: no speed yet, so never counted as stuck
            if step:
                self.speed[aid] = math.dist(p, q) / step
            for s in SPOTS:
                if math.dist(q, s.centre) > s.reach:
                    continue
                if _crossed(p, q, *s.line):
                    self.times[s.name].append(t)
        self.last, self.last_t = now, t
        for d in self.times.values():
            while d and d[0] < t - WATCH_WINDOW:
                d.popleft()

    def rate(self, spot):
        """People per second crossing the spot over the last WATCH_WINDOW seconds."""
        return len(self.times[spot.name]) / WATCH_WINDOW


def spot_wait(sim, watch, spot, exclude=None):
    """Estimated wait at one spot (s): stuck people there / people getting through."""
    near = sim.agents_in_range(spot.centre, WATCH_RADIUS)  # agent ids (ints)
    queue = sum(
        1
        for aid in near
        if aid != exclude and watch.speed.get(aid, SLOW_SPEED) < SLOW_SPEED
    )
    if queue < QUEUE_MIN:
        return 0.0
    rate = watch.rate(spot)
    if rate == 0:
        return BLOCKED_WAIT
    return min(BLOCKED_WAIT, queue / rate)


def spot_waits(sim, watch, exclude=None):
    """{spot name: estimated wait there}."""
    return {s.name: spot_wait(sim, watch, s, exclude) for s in SPOTS}


def route_waits(sim, watch, exclude=None):
    """{route: total estimated wait at the narrow spots on that route}."""
    waits = spot_waits(sim, watch, exclude)
    return {r: sum(waits[s.name] for s in SPOTS if r in s.routes) for r in "ABC"}

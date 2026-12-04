"""What the bottleneck-aware robot watches: the narrow spots on each route.

At each narrow spot the robot looks at three things (decided 2 Dec 2026):
  - queue: how many people within WATCH_RADIUS of the spot are stuck, i.e. moving
    slower than SLOW_SPEED (people walking past, sitting down or getting up are
    moving normally, so they do not count);
  - growth: how fast that queue has grown over the last WATCH_WINDOW seconds
    (queue now minus queue then, per second; negative if it is shrinking);
  - rate: how many people crossed the spot in the last WATCH_WINDOW seconds.
The robot predicts the queue for when it will reach the spot, arrive_in seconds
from now, and the wait is how long that queue takes to get through:
    queue on arrival = queue now + growth * arrive_in   (never below 0)
    wait = queue on arrival / rate
Guards: with fewer than QUEUE_MIN people predicted in the queue there is no wait;
with QUEUE_MIN or more and nobody getting through for WATCH_WINDOW seconds, the
spot is "blocked" (wait = BLOCKED_WAIT, the trip limit).
History: the first version used Little's law over everyone near the spot and gave
false waits when only a few people were around (3 people and 2 crossings in 30 s
looked like 37 s). The second version used the queue as it is now; at lunch it
took B while the jam was still forming and was caught when the jam built (7 of 10
lunch trips arrived, against 10 of 10 for always taking A).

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
BLOCKED_WAIT = 600.0  # s: people stuck but nobody getting through (= trip limit)
GROWTH_MIN_SPAN = 10.0  # s: need at least this much queue history to measure growth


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
    """Keeps, for every narrow spot, the times people crossed it and the size of its
    stuck queue over the last WATCH_WINDOW seconds. Call update(sim) regularly
    (every 0.5 s is enough). Set `ignore` to the robot's id so it never counts itself."""

    def __init__(self):
        self.ignore = None
        self.last = {}  # agent id -> position at the previous update
        self.last_t = None
        self.speed = {}  # agent id -> speed since the previous update, m/s
        self.times = {s.name: deque() for s in SPOTS}  # crossing times
        self.queue = {s.name: deque() for s in SPOTS}  # (time, stuck people)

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
        for s in SPOTS:
            near = sim.agents_in_range(s.centre, WATCH_RADIUS)  # agent ids (ints)
            stuck = sum(
                1
                for aid in near
                if aid != self.ignore and self.speed.get(aid, SLOW_SPEED) < SLOW_SPEED
            )
            self.queue[s.name].append((t, stuck))
        for d in list(self.times.values()):
            while d and d[0] < t - WATCH_WINDOW:
                d.popleft()
        for d in self.queue.values():
            while d and d[0][0] < t - WATCH_WINDOW:
                d.popleft()

    def rate(self, spot):
        """People per second crossing the spot over the last WATCH_WINDOW seconds."""
        return len(self.times[spot.name]) / WATCH_WINDOW

    def stuck(self, spot):
        """Stuck people near the spot now."""
        d = self.queue[spot.name]
        return d[-1][1] if d else 0

    def growth(self, spot):
        """How fast the stuck queue grew over the last WATCH_WINDOW s (people/s)."""
        d = self.queue[spot.name]
        if not d or d[-1][0] - d[0][0] < GROWTH_MIN_SPAN:
            return 0.0
        (t0, n0), (t1, n1) = d[0], d[-1]
        return (n1 - n0) / (t1 - t0)


def spot_wait(watch, spot, arrive_in=0.0):
    """Predicted wait at one spot (s) for a robot arriving there in arrive_in s."""
    queue = max(0.0, watch.stuck(spot) + watch.growth(spot) * arrive_in)
    if queue < QUEUE_MIN:
        return 0.0
    rate = watch.rate(spot)
    if rate == 0:
        return BLOCKED_WAIT
    return min(BLOCKED_WAIT, queue / rate)

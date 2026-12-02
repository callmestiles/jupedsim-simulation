import itertools
import math
import os

import jupedsim as jps
from shapely.geometry import LineString

from models import agent_params
from streams_data import STREAMS, ZONES
from trips_data import TRIPS, UNIT_RATE, trip_weight, zone_shares, zones_for

RADIUS = 0.15  # pedestrian radius, Tordeux et al. (2016)
SPEED_MEAN, SPEED_SD = 1.34, 0.26  # Helbing & Molnár (1995)
SPEED_MIN, SPEED_MAX = 0.5, 2.0
MAX_TRIES = 10

CROWD_SCALE = float(os.environ.get("CROWD_SCALE", "0.2"))
# "trips" = people travel between places (v2, trips_data.py);
# "streams" = the eight v1 streams (streams_data.py), kept to reproduce the first paper.
CROWD_SOURCE = os.environ.get("CROWD_SOURCE", "trips")
SPLIT_MIN, SPLIT_MAX = (
    0.25,
    0.75,
)  # share of a stream/trip going end_1 -> end_2, drawn once per run


def zone_polygon(zone):
    """zone: a name from ZONES, or a (start_xy, end_xy, width) tuple."""
    start, end, width = ZONES[zone] if isinstance(zone, str) else zone
    return LineString([start, end]).buffer(width / 2, cap_style="flat")


class Direction:
    """One direction of one stream: where people appear, where they go, who is waiting."""

    def __init__(
        self,
        label,
        spawn_zone,
        journey_id,
        first_stage,
        rate_start,
        rate_end,
        ramp_start,
        ramp_len,
    ):
        self.label = label
        self.spawn_zone = spawn_zone  # (start_xy, end_xy, width)
        self.journey_id = journey_id
        self.first_stage = first_stage
        self.rate_start = rate_start  # people per second, one direction
        self.rate_end = rate_end
        self.ramp_start = ramp_start  # s: when the build-up begins
        self.ramp_len = ramp_len  # s: how long it takes
        self.waiting = []

    def rate_at(self, t):
        """Arrival rate at time t: rate_start before the build-up, rate_end after."""
        f = min(max((t - self.ramp_start) / self.ramp_len, 0.0), 1.0)
        return self.rate_start + f * (self.rate_end - self.rate_start)


def make_direction(
    sim,
    label,
    spawn_zone,
    target_zone,
    waypoints,
    start_rate,
    end_rate,
    ramp_start,
    ramp_len,
):
    """One direction: a journey through the waypoints to an exit at the target zone."""
    exit_id = sim.add_exit_stage(zone_polygon(target_zone))
    stages = [sim.add_waypoint_stage(pos, reach) for pos, reach in waypoints] + [
        exit_id
    ]
    journey = jps.JourneyDescription(stages)
    for a, b in itertools.pairwise(stages):
        journey.set_transition_for_stage(a, jps.Transition.create_fixed_transition(b))
    journey_id = sim.add_journey(journey)
    return Direction(
        label,
        spawn_zone,
        journey_id,
        stages[0],
        start_rate,
        end_rate,
        ramp_start,
        ramp_len,
    )


def setup_crowd(sim, scenario, controller, rng_split, ramp_start=300, ramp_len=300):
    """Create the journeys for every direction of every trip (or v1 stream).
    S4 builds up from S1 to S3 over ramp_len seconds, starting at ramp_start."""
    if CROWD_SOURCE == "streams":
        return setup_stream_crowd(sim, scenario, rng_split, ramp_start, ramp_len)

    first, last = ("S1", "S3") if scenario == "S4" else (scenario, scenario)
    directions = []
    for place_1, place_2, paths in TRIPS:
        # people per minute on this trip, both directions, before the path shares
        start_total = UNIT_RATE[first] * trip_weight(place_1, place_2, first)
        end_total = UNIT_RATE[last] * trip_weight(place_1, place_2, last)

        p = rng_split.uniform(SPLIT_MIN, SPLIT_MAX)  # share going place_1 -> place_2

        for path in paths:
            for spawn, target, wps, share in [
                (place_1, place_2, path["via"], p),
                (place_2, place_1, list(reversed(path["via"])), 1 - p),
            ]:
                # a place with several zones (terrace seats, cafe counter and tables)
                # splits its walkers between them by zone_shares
                spawn_zones, target_zones = (
                    zones_for(spawn, path),
                    zones_for(target, path),
                )
                spawn_shares, target_shares = (
                    zone_shares(spawn, path),
                    zone_shares(target, path),
                )
                for spawn_zone, s_share in zip(spawn_zones, spawn_shares):
                    for target_zone, t_share in zip(target_zones, target_shares):
                        factor = (
                            CROWD_SCALE * path["share"] * share * s_share * t_share / 60
                        )  # per minute -> per second
                        directions.append(
                            make_direction(
                                sim,
                                f"{spawn} -> {target} ({path['name']})",
                                spawn_zone,
                                target_zone,
                                wps,
                                start_total * factor,
                                end_total * factor,
                                ramp_start,
                                ramp_len,
                            )
                        )
    return directions


def setup_stream_crowd(sim, scenario, rng_split, ramp_start, ramp_len):
    """v1: the eight streams of streams_data.py."""
    directions = []
    for name, end_1, end_2, waypoints, rates in STREAMS:
        if scenario == "S4":
            start_total, end_total = rates["S1"], rates["S3"]
        else:
            start_total = end_total = rates[scenario]

        p = rng_split.uniform(SPLIT_MIN, SPLIT_MAX)

        for spawn, target, wps, share in [
            (end_1, end_2, waypoints, p),
            (end_2, end_1, list(reversed(waypoints)), 1 - p),
        ]:
            directions.append(
                make_direction(
                    sim,
                    f"{name}: {spawn} -> {target}",
                    ZONES[spawn],
                    target,
                    wps,
                    CROWD_SCALE * start_total * share / 60,
                    CROWD_SCALE * end_total * share / 60,
                    ramp_start,
                    ramp_len,
                )
            )
    return directions


def random_spot(zone, rng_place, margin=RADIUS + 0.05):
    """A random point inside a zone, at least `margin` from its two sides."""
    (x0, y0), (x1, y1), width = zone
    L = math.hypot(x1 - x0, y1 - y0)

    t = rng_place.uniform(margin / L, 1 - margin / L)
    s = rng_place.uniform(-(width / 2 - margin), width / 2 - margin)

    across_x, across_y = -(y1 - y0) / L, (x1 - x0) / L
    x_position = x0 + t * (x1 - x0) + s * across_x
    y_position = y0 + t * (y1 - y0) + s * across_y

    return (x_position, y_position)


def crowd_step(sim, directions, rng_arrivals, rng_place, controller):
    dt = sim.delta_time()
    t = sim.elapsed_time()
    for d in directions:
        if rng_arrivals.random() < d.rate_at(t) * dt:
            rand_speed = rng_arrivals.normal(SPEED_MEAN, SPEED_SD)
            while rand_speed < SPEED_MIN or rand_speed > SPEED_MAX:
                rand_speed = rng_arrivals.normal(SPEED_MEAN, SPEED_SD)
            d.waiting.append(rand_speed)

        while len(d.waiting) != 0:
            placed = False
            for _ in range(MAX_TRIES):
                spot = random_spot(d.spawn_zone, rng_place)
                if len(list(sim.agents_in_range(spot, 2 * RADIUS + 0.05))) == 0:
                    agent_id = sim.add_agent(
                        agent_params(
                            d.journey_id,
                            d.first_stage,
                            spot,
                            d.waiting[0],
                            RADIUS,
                        )
                    )
                    controller.register(agent_id, d.waiting[0])
                    d.waiting.pop(0)
                    placed = True
                    break
            if not placed:
                break

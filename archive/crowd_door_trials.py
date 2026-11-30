import itertools
import math

import jupedsim as jps
from shapely.geometry import LineString

from streams_data import STREAMS, ZONES

RADIUS = 0.15  # same size as the robot
SPEED_MEAN, SPEED_SD = 1.34, 0.26  # Helbing & Molnár (1995)
SPEED_MIN, SPEED_MAX = 0.5, 2.0
MAX_TRIES = 10


def zone_polygon(name):
    start, end, width = ZONES[name]
    return LineString([start, end]).buffer(width / 2, cap_style="flat")


class Direction:
    """One direction of one stream: where people appear, where they go, who is waiting."""

    def __init__(
        self, label, spawn_zone, journey_id, first_stage, rate_per_s, door_sign
    ):
        self.label = label
        self.spawn_zone = spawn_zone  # (start_xy, end_xy, width)
        self.journey_id = journey_id
        self.first_stage = first_stage
        self.rate_per_s = rate_per_s
        self.door_sign = door_sign
        self.waiting = []  # the waiting line: one speed per person


def setup_crowd(sim, scenario, controller):
    """Create the exits, waypoints and journeys for every stream direction."""
    directions = []
    for name, end_1, end_2, waypoints, rates in STREAMS:
        rate_each_way = rates[scenario] / 2 / 60  # people per second, one direction
        for spawn, target, wps in [
            (end_1, end_2, waypoints),
            (end_2, end_1, list(reversed(waypoints))),
        ]:
            exit_id = sim.add_exit_stage(zone_polygon(target))
            stages = [sim.add_waypoint_stage(pos, reach) for pos, reach in wps] + [
                exit_id
            ]
            journey = jps.JourneyDescription(stages)
            for a, b in itertools.pairwise(stages):
                journey.set_transition_for_stage(
                    a, jps.Transition.create_fixed_transition(b)
                )
            journey_id = sim.add_journey(journey)

            door_sign = None
            if name.startswith("ST5"):
                door_sign = +1 if target == "COUNTER" else -1
                controller.register_door_journey(journey_id, door_sign)

            directions.append(
                Direction(
                    f"{name}: {spawn} -> {target}",
                    ZONES[spawn],
                    journey_id,
                    stages[0],
                    rate_each_way,
                    door_sign,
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
    for d in directions:
        if rng_arrivals.random() < d.rate_per_s * dt:
            rand_speed = rng_arrivals.normal(SPEED_MEAN, SPEED_SD)
            while rand_speed < SPEED_MIN or rand_speed > SPEED_MAX:
                rand_speed = rng_arrivals.normal(SPEED_MEAN, SPEED_SD)
            d.waiting.append(rand_speed)

        if d.door_sign == -1 and not controller.cafe_may_enter(sim, len(d.waiting)):
            continue  # cafe side must wait this step: they stay in the line

        while len(d.waiting) != 0:
            placed = False
            for _ in range(MAX_TRIES):
                spot = random_spot(d.spawn_zone, rng_place)
                if len(list(sim.agents_in_range(spot, 2 * RADIUS + 0.05))) == 0:
                    agent_id = sim.add_agent(
                        jps.CollisionFreeSpeedModelAgentParameters(
                            journey_id=d.journey_id,
                            stage_id=d.first_stage,
                            position=spot,
                            desired_speed=d.waiting[0],
                            radius=RADIUS,
                        )
                    )
                    controller.register(agent_id, d.waiting[0])
                    d.waiting.pop(0)
                    placed = True
                    break
            if not placed:
                break

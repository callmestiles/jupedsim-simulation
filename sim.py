import math
import os
import pathlib

import jupedsim as jps
import numpy as np
from shapely.geometry import Point, box

from bottlenecks import SPOTS, Watch, spot_wait
from controller import STAIR_SPEED_DOWN, SpeedController
from crowds import crowd_step, setup_crowd
from layout_data import LAB_FRONT, ROUTE_A_ONLY, ROUTE_B_ONLY, ROUTE_C_ONLY, SHARED_BC
from models import agent_params, make_model
from routes import build_stairs, exit_area, segment_polygon

ROBOT_RADIUS = 0.2
ROBOT_SPEED = 1.2

ROUTE_WAYPOINT = {"A": "A6", "B": "B2", "C": "C3"}
ROUTE_SEGMENTS = {"A": ROUTE_A_ONLY, "B": ROUTE_B_ONLY, "C": ROUTE_C_ONLY}
ROUTE_FULL = {
    "A": ROUTE_A_ONLY + LAB_FRONT,
    "B": ROUTE_B_ONLY + SHARED_BC + LAB_FRONT,
    "C": ROUTE_C_ONLY + SHARED_BC + LAB_FRONT,
}
# A replanning robot first reconsiders when it leaves this segment, then every RECHECK
# seconds for the rest of the trip, until it switches (at most once). Until 2 Dec 2026
# it reconsidered only once, here; a lunch jam that formed later went unseen.
DECISION_AFTER = {"A": "A1", "B": os.environ.get("DECISION_B", "B1"), "C": "C1"}
RECHECK = 10.0  # s

MARGIN = 10.0

RHO_MAX = 5.4
GAMMA = 1.913
V_MIN = 0.1

START_REACH = 1.0  # m: "back at the start" counts within 1 m of (0, 0)

# Robot stops (e.g. a head-on stand-off at a narrow bend): every STOP_CHECK seconds,
# the robot counts as stopped if it moved slower than STOP_SPEED since the last check.
STOP_SPEED = 0.2  # m/s, same as stall_check.py
STOP_CHECK = 0.5  # s
ALL_SEGMENTS = [
    (name, segment_polygon(lst, name))
    for lst in (ROUTE_A_ONLY, ROUTE_B_ONLY, ROUTE_C_ONLY, SHARED_BC, LAB_FRONT)
    for name, _, _, _ in lst
]


def segment_name_at(position):
    """Name of the first segment containing `position`, or "off-route"."""
    p = Point(position)
    return next((name for name, poly in ALL_SEGMENTS if poly.contains(p)), "off-route")


def walk_alone(
    area, route_length, last_width, speed=1.2, dt=0.05, traj_file=None, slow_zones=()
):
    """One agent walks the whole route on an empty campus. Returns travel time in seconds."""
    writer = (
        jps.SqliteTrajectoryWriter(output_file=pathlib.Path(traj_file))
        if traj_file
        else None
    )
    sim = jps.Simulation(
        model=jps.CollisionFreeSpeedModel(),
        geometry=area,
        dt=dt,
        trajectory_writer=writer,
    )

    #         It must stay inside the walkable area, so use last_width.
    exit_length = 0.5
    exit_area = box(
        route_length - exit_length, -last_width / 2, route_length, last_width / 2
    )
    exit_id = sim.add_exit_stage(exit_area)
    journey_id = sim.add_journey(jps.JourneyDescription([exit_id]))
    start = (0.5, 0.0)
    sim.add_agent(
        jps.CollisionFreeSpeedModelAgentParameters(
            journey_id=journey_id, stage_id=exit_id, position=start, desired_speed=speed
        )
    )

    try:
        while sim.agent_count() > 0 and sim.elapsed_time() < 1000:  # safety stop
            for agent in sim.agents():
                x = agent.position[0]
                v = speed
                for start_x, end_x, slow_speed in slow_zones:
                    if start_x <= x <= end_x:
                        v = slow_speed
                agent.model.desired_speed = v

            sim.iterate()
    finally:
        if writer is not None:
            writer.close()
    return sim.elapsed_time()


def midpoint(segments, name):
    """Return the middle point of a segment and half its width (the reach distance)."""
    for segment_name, start_xy, end_xy, width in segments:
        if name == segment_name:
            mid = ((start_xy[0] + end_xy[0]) / 2, (start_xy[1] + end_xy[1]) / 2)
            return mid, width / 2
    raise ValueError(f"No segment called {name}")


def walk_route(
    area, waypoint, reach, speed=1.2, dt=0.05, traj_file=None, slow_zones=()
):
    writer = (
        jps.SqliteTrajectoryWriter(output_file=pathlib.Path(traj_file))
        if traj_file
        else None
    )
    sim = jps.Simulation(
        model=jps.CollisionFreeSpeedModel(),
        geometry=area,
        dt=dt,
        trajectory_writer=writer,
    )

    wp_id = sim.add_waypoint_stage(waypoint, reach)

    exit_polygon = exit_area(0.5)
    exit_id = sim.add_exit_stage(exit_polygon)

    journey = jps.JourneyDescription([wp_id, exit_id])
    journey.set_transition_for_stage(
        wp_id, jps.Transition.create_fixed_transition(exit_id)
    )
    journey_id = sim.add_journey(journey)

    start = (0.0, 0.0)
    sim.add_agent(
        jps.CollisionFreeSpeedModelAgentParameters(
            journey_id=journey_id, stage_id=wp_id, position=start, desired_speed=speed
        )
    )

    try:
        while sim.agent_count() > 0 and sim.elapsed_time() < 1000:  # safety stop
            for agent in sim.agents():
                v = speed
                for zone, slow_speed in slow_zones:
                    if zone.contains(Point(agent.position)):
                        v = slow_speed
                agent.model.desired_speed = v

            sim.iterate()
    finally:
        if writer is not None:
            writer.close()
        for agent in sim.agents():
            print(
                "still here at",
                agent.position,
                "| current target:",
                "waypoint" if agent.stage_id == wp_id else "exit",
            )

    return sim.elapsed_time()


def weidmann_speed(rho, v0):
    if rho == 0:
        return v0
    result = v0 * (1 - math.exp(-GAMMA * (1 / rho - 1 / RHO_MAX)))
    return max(result, V_MIN)


def estimate_route_time(sim, segments, exclude=None):
    positions = [Point(a.position) for a in sim.agents() if a.id != exclude]
    total = 0.0
    for name, start, end, width in segments:
        L = math.hypot(end[0] - start[0], end[1] - start[1])
        area = L * width
        segment_shape = segment_polygon(segments, name)
        count = sum(1 for p in positions if segment_shape.contains(p))
        rho = count / area
        v0 = STAIR_SPEED_DOWN if name == "STAIRS" else ROBOT_SPEED
        total += L / weidmann_speed(rho, v0)
    return total


def add_robot(sim, controller, route, exit_id):
    route_waypoint = ROUTE_WAYPOINT[route]
    route_segments = ROUTE_SEGMENTS[route]
    waypoint, reach = midpoint(route_segments, route_waypoint)
    wp_id = sim.add_waypoint_stage(waypoint, reach)

    journey = jps.JourneyDescription([wp_id, exit_id])
    journey.set_transition_for_stage(
        wp_id, jps.Transition.create_fixed_transition(exit_id)
    )
    journey_id = sim.add_journey(journey)

    start = (0.0, 0.0)
    robot_id = sim.add_agent(
        agent_params(journey_id, wp_id, start, ROBOT_SPEED, ROBOT_RADIUS)
    )

    controller.register(robot_id, ROBOT_SPEED)
    return robot_id


def run_trip(
    area,
    scenario,
    route,
    seed,
    warmup=300,
    cap=600,  # s after departure; was 900 until 2 Dec 2026
    dt=0.05,
    traj_file=None,
    replan=False,
    aware=False,
):
    """One robot trip. route: "A", "B" or "C" (fixed), "informed" (the route with the
    lowest crowd-based estimate at departure) or "aware" (the route with the lowest
    estimate once the waits at narrow spots are added, bottlenecks.py).
    replan: reconsider from the decision point on, every RECHECK seconds, and switch
    at most once; aware: use the waits when doing so."""
    writer = (
        jps.SqliteTrajectoryWriter(
            output_file=pathlib.Path(traj_file), every_nth_frame=10
        )
        if traj_file
        else None
    )

    sim = jps.Simulation(
        model=make_model(),
        geometry=area,
        dt=dt,
        trajectory_writer=writer,
    )

    controller = SpeedController(build_stairs())

    rng_arrivals = np.random.default_rng(seed)
    rng_place = np.random.default_rng(seed + 100_000)
    rng_split = np.random.default_rng(seed + 200_000)

    directions = setup_crowd(sim, scenario, controller, rng_split, ramp_start=warmup)

    robot_id = None
    depart = None
    choice = None
    robot_route = None
    trigger = None
    next_check = None  # sim time of the replanning robot's next check
    switched_to = None
    switch_at = None
    check_every = max(1, round(STOP_CHECK / dt))  # iterations between stop checks
    last_pos = None
    stop_len = 0.0  # length of the current stop, s
    stop_where = None
    max_stop = 0.0  # longest stop so far, s
    max_stop_at = ""  # segment where the longest stop started
    watch = Watch()  # crossings of the narrow spots, kept all the time
    estimates, aware_estimates, aware_choice = {}, {}, None

    exit_id = sim.add_exit_stage(exit_area())
    switch_journeys = add_switch_journeys(sim, exit_id) if replan else None

    def result(trip_time):
        """One CSV row's worth: the trip, plus both robots' estimates at departure."""
        row = {
            "time": trip_time,
            "choice": choice,
            "aware_choice": aware_choice,
            "robot_id": robot_id,
            "route": robot_route,
            "switched_to": switched_to,
            "switch_at": switch_at,
            "max_stop_s": round(max_stop, 1),
            "max_stop_at": max_stop_at,
        }
        for r in "ABC":
            row[f"est_{r}"] = round(estimates[r], 1) if estimates else None
            row[f"aware_{r}"] = (
                round(aware_estimates[r], 1) if aware_estimates else None
            )
        return row

    try:
        while True:
            crowd_step(sim, directions, rng_arrivals, rng_place, controller)
            controller.update(sim)
            sim.iterate()
            t = sim.elapsed_time()
            if sim.iteration_count() % check_every == 0:
                watch.update(sim)

            if (
                t >= warmup
                and robot_id is None
                and len(list(sim.agents_in_range((0.0, 0.0), 2 * ROBOT_RADIUS + 0.05)))
                == 0
            ):
                estimates = {r: estimate_route_time(sim, ROUTE_FULL[r]) for r in "ABC"}
                choice = min(estimates, key=estimates.get)
                waits = {r: waits_on(watch, r) for r in "ABC"}
                aware_estimates = {r: estimates[r] + waits[r] for r in "ABC"}
                aware_choice = min(aware_estimates, key=aware_estimates.get)
                robot_route = {"informed": choice, "aware": aware_choice}.get(
                    route, route
                )
                robot_id = add_robot(sim, controller, robot_route, exit_id)
                watch.ignore = robot_id  # the robot never counts itself in a queue
                depart = t
                if replan:
                    _, ahead = split_route(robot_route)
                    trigger = segment_polygon(ROUTE_FULL[robot_route], ahead[0][0])

            if robot_id is not None:
                alive = any(a.id == robot_id for a in sim.agents())
                if not alive:
                    return result(t - depart)

                if sim.iteration_count() % check_every == 0:
                    pos = sim.agent(robot_id).position
                    if last_pos is not None:
                        moved = math.dist(pos, last_pos)
                        if moved / (check_every * dt) < STOP_SPEED:
                            if stop_len == 0:
                                stop_where = segment_name_at(last_pos)
                            stop_len += check_every * dt
                            if stop_len > max_stop:
                                max_stop, max_stop_at = stop_len, stop_where
                        else:
                            stop_len = 0.0
                    last_pos = pos

                if replan and switched_to is None:
                    xy = tuple(sim.agent(robot_id).position)
                    if next_check is None and trigger.contains(Point(xy)):
                        next_check = t  # first check: just past the decision point
                    if next_check is not None and t >= next_check:
                        next_check = t + RECHECK
                        new = replan_choice(
                            sim, robot_route, robot_id, xy, watch if aware else None
                        )
                        if new is not None:
                            sim.switch_agent_journey(
                                robot_id,
                                switch_journeys[new][0],
                                switch_journeys[new][1],
                            )
                            switched_to = new
                            switch_at = t

            if t > warmup + cap:
                return result(None)
    finally:
        if writer is not None:
            writer.close()


def split_route(route):
    """Split a route's segments at its decision point: (behind, ahead)."""
    segs = ROUTE_FULL[route]
    decision_seg = DECISION_AFTER[route]
    for i, (name, start, end, width) in enumerate(segs):
        if decision_seg == name:
            behind = segs[: i + 1]
            ahead = segs[i + 1 :]

            return behind, ahead
    raise ValueError(f"no segment called {decision_seg}")


def route_position(route, xy):
    """Where xy is along a route: (segment number, metres along that segment),
    taken at the nearest point of the route's centre line."""
    best = None
    for i, (_, (x0, y0), (x1, y1), _) in enumerate(ROUTE_FULL[route]):
        L = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        a = min(max((xy[0] - x0) * ux + (xy[1] - y0) * uy, 0.0), L)
        d = math.dist(xy, (x0 + ux * a, y0 + uy * a))
        if best is None or d < best[0] - 1e-9:
            best = (d, i, a)
    return best[1], best[2]


def along(route, xy):
    """Metres along a route's centre line, from its start to the point nearest xy."""
    i, a = route_position(route, xy)
    return sum(math.dist(start, end) for _, start, end, _ in ROUTE_FULL[route][:i]) + a


def waits_on(watch, route, walked=0.0, back=0.0):
    """Predicted waits at the narrow spots still ahead on `route`, for a robot that has
    walked `walked` metres of it, after first walking `back` metres back to the start.
    The time to reach each spot uses the robot's free speed (bottlenecks.spot_wait)."""
    total = 0.0
    for s in SPOTS:
        if route in s.routes:
            d = along(route, s.centre) - walked
            if d > 0:
                total += spot_wait(watch, s, (back + d) / ROBOT_SPEED)
    return total


def split_at(route, xy):
    """Split a route's segments where the robot is: (behind, ahead). The segment the
    robot is on is cut in two at its position."""
    segs = ROUTE_FULL[route]
    i, a = route_position(route, xy)
    name, start, end, width = segs[i]
    L = math.dist(start, end)
    cut = (
        start[0] + (end[0] - start[0]) * a / L,
        start[1] + (end[1] - start[1]) * a / L,
    )
    behind = segs[:i] + ([(name, start, cut, width)] if a > 0.1 else [])
    ahead = ([(name, cut, end, width)] if L - a > 0.1 else []) + segs[i + 1 :]
    return behind, ahead


def replan_choice(sim, route, robot_id, xy, watch=None):
    """Should the robot at xy on `route` turn back and take another route?
    Returns the route to switch to, or None to stay.
    watch: the narrow-spot Watch for the bottleneck-aware robot; None = no waits.
    Staying costs the rest of the route plus the predicted waits at spots still ahead.
    Switching costs walking back to the start (plus the waits at spots on the way
    back), then the whole new route with its predicted waits. Switch only if that is
    at least MARGIN seconds faster."""
    behind, ahead = split_at(route, xy)
    here = along(route, xy)
    ahead_wait = back_wait = 0.0
    if watch is not None:
        ahead_wait = waits_on(watch, route, walked=here)
        for s in SPOTS:  # spots already passed, met again on the way back
            if route in s.routes and along(route, s.centre) <= here:
                back_wait += spot_wait(
                    watch, s, (here - along(route, s.centre)) / ROBOT_SPEED
                )
    stay = estimate_route_time(sim, ahead, robot_id) + ahead_wait
    back = estimate_route_time(sim, behind, robot_id) + back_wait
    estimates = {
        r: back
        + estimate_route_time(sim, ROUTE_FULL[r], robot_id)
        + (waits_on(watch, r, back=here) if watch is not None else 0.0)
        for r in "ABC"
        if r != route
    }
    choice = min(estimates, key=estimates.get)
    if estimates[choice] < stay - MARGIN:
        return choice
    return None


def add_switch_journeys(sim, exit_id):
    """For each route: a journey start -> that route's waypoint -> exit.
    Returns {route: (journey_id, first_stage_id)}."""
    journeys = {}
    for r in "ABC":
        start_pos = (0.0, 0.0)
        start_stage = sim.add_waypoint_stage(start_pos, START_REACH)
        route_waypoint = ROUTE_WAYPOINT[r]
        route_segments = ROUTE_SEGMENTS[r]
        waypoint, reach = midpoint(route_segments, route_waypoint)
        wp_id = sim.add_waypoint_stage(waypoint, reach)
        journey = jps.JourneyDescription([start_stage, wp_id, exit_id])
        journey.set_transition_for_stage(
            start_stage, jps.Transition.create_fixed_transition(wp_id)
        )
        journey.set_transition_for_stage(
            wp_id, jps.Transition.create_fixed_transition(exit_id)
        )

        journey_id = sim.add_journey(journey)
        journeys[r] = (journey_id, start_stage)

    return journeys

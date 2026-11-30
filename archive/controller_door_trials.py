import math

from shapely import Point

STAIR_SPEED_DOWN = 0.73  # Pouw et al. (2024), average speed going down
STAIR_SPEED_UP = 0.63  # Pouw et al. (2024), average speed going up
T_YIELD = float("inf")


class SpeedController:
    """Sets every agent's speed each step: its own speed, then the stairs limit (door rule comes next)."""

    def __init__(self, stairs_poly, stairs_down):
        self.base = {}  # agent_id -> that person's own walking speed
        self.stairs_poly = stairs_poly
        self.stairs_down = stairs_down  # unit vector pointing DOWN the stairs
        self.cafe_waiting_since = None
        self.cafe_priority = False
        self.door_poly = None  # None = no door rule
        self.door_sign = {}
        self.owner = None

    def register(self, agent_id, speed):
        self.base[agent_id] = speed

    def set_door(self, door_poly, approach=2.0):
        self.door_poly = door_poly
        self.approach = approach
        self.door_sign = {}  # journey_id -> +1 (towards counter) or -1 (towards lobby)
        self.owner = None

    def register_door_journey(self, journey_id, sign):
        if self.door_poly is None:
            return  # no door rule: don't register anyone
        self.door_sign[journey_id] = sign

    def door_owner(self, sim):
        """First come, first served: the owner keeps the door until their side has cleared it."""
        if self.door_poly is None:
            return None
        present = {
            +1: False,
            -1: False,
        }  # anyone from each side in the door or approach?
        closest = {+1: float("inf"), -1: float("inf")}
        for agent in sim.agents():
            sign = self.door_sign.get(agent.journey_id)
            if sign is None:
                continue
            dist = self.door_poly.distance(Point(agent.position))
            if dist <= self.approach:
                present[sign] = True
                closest[sign] = min(closest[sign], dist)

        if self.owner is not None and present[self.owner]:
            return self.owner  # their side is still using it: keep it
        # the owner's side has cleared (or nobody owned it): hand it to whoever is there
        if present[+1] and present[-1]:
            self.owner = (
                +1 if closest[+1] < closest[-1] else -1
            )  # both arrived at once: closest
        elif present[+1]:
            self.owner = +1
        elif present[-1]:
            self.owner = -1
        else:
            self.owner = None
        return self.owner

    def cafe_may_enter(self, sim, cafe_line_length):
        """Called once per step from crowd_step. True = cafe-side people may be placed now."""
        if self.door_poly is None:
            return True
        now = sim.elapsed_time()
        if cafe_line_length == 0:
            self.cafe_waiting_since = None
            self.cafe_priority = False
            return True

        if self.cafe_waiting_since is None:
            self.cafe_waiting_since = now

        self.cafe_priority = (now - self.cafe_waiting_since) >= T_YIELD

        lobby_inside = False
        lobby_near = False
        for agent in sim.agents():
            if self.door_sign.get(agent.journey_id) != +1:
                continue  # not a lobby→counter person
            dist = self.door_poly.distance(Point(agent.position))
            if dist == 0:
                lobby_inside = True
            elif dist <= self.approach:
                lobby_near = True

        if self.cafe_priority:
            return not lobby_inside  # waited long enough: only someone INSIDE blocks
        return not (lobby_inside or lobby_near)  # normally: inside OR near blocks

    def update(self, sim):
        owner = self.door_owner(sim)
        for agent in sim.agents():
            v = self.base[agent.id]
            if self.stairs_poly.contains(Point(agent.position)):
                if math.sumprod(agent.orientation, self.stairs_down) > 0:
                    v = min(v, STAIR_SPEED_DOWN)
                else:
                    v = min(v, STAIR_SPEED_UP)

            if agent.journey_id in self.door_sign:
                sign = self.door_sign[agent.journey_id]
                dist = self.door_poly.distance(Point(agent.position))
                if (
                    dist != 0
                    and dist <= self.approach
                    and owner != None
                    and sign != owner
                ):
                    v = 0

            if (
                self.cafe_priority
                and self.door_sign.get(agent.journey_id) == +1
                and 0 < dist <= self.approach
            ):
                v = 0

            agent.model.desired_speed = v

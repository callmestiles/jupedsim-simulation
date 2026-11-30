import math

from shapely import Point

STAIR_SPEED_DOWN = 0.73  # Pouw et al. (2024), average speed going down
STAIR_SPEED_UP = 0.63  # Pouw et al. (2024), average speed going up


class SpeedController:
    """Sets every agent's speed each step: its own speed, then the stairs limit"""

    def __init__(self, stairs):
        self.base = {}  # agent_id -> that person's own walking speed
        self.stairs = stairs

    def register(self, agent_id, speed):
        self.base[agent_id] = speed

    def update(self, sim):
        for agent in sim.agents():
            v = self.base[agent.id]
            pos = Point(agent.position)
            for poly, down in self.stairs:
                if poly.contains(pos):
                    if math.sumprod(agent.orientation, down) > 0:
                        v = min(v, STAIR_SPEED_DOWN)
                    else:
                        v = min(v, STAIR_SPEED_UP)
                        
                    break

            agent.model.desired_speed = v

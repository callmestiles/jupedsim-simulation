"""Which crowd model to use: CFSM (main results) or SFM (robustness check)."""

import os

import jupedsim as jps

CROWD_MODEL = os.environ.get("CROWD_MODEL", "CFSM")


def make_model():
    if CROWD_MODEL == "SFM":
        return jps.SocialForceModel()
    return jps.CollisionFreeSpeedModel()


def agent_params(journey_id, stage_id, position, speed, radius):
    cls = (
        jps.SocialForceModelAgentParameters
        if CROWD_MODEL == "SFM"
        else jps.CollisionFreeSpeedModelAgentParameters
    )
    return cls(
        journey_id=journey_id,
        stage_id=stage_id,
        position=position,
    desired_speed=speed,
        radius=radius,
    )

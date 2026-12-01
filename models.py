"""Which crowd model to use: CFSM (main results), SFM or AVM (robustness checks).

AVM = Anticipation Velocity Model (Xu, Chraibi & Seyfried, 2021), in JuPedSim since 1.3.0.
It adds anticipation to the collision-free speed model, so people coming the other way
steer round each other earlier; it was designed to reduce the counterflow deadlocks
that CFSM shows in narrow passages like the cafe door."""

import os

import jupedsim as jps

CROWD_MODEL = os.environ.get("CROWD_MODEL", "CFSM")


def make_model():
    if CROWD_MODEL == "SFM":
        return jps.SocialForceModel()
    if CROWD_MODEL == "AVM":
        return jps.AnticipationVelocityModel()
    return jps.CollisionFreeSpeedModel()


def agent_params(journey_id, stage_id, position, speed, radius):
    cls = {
        "SFM": jps.SocialForceModelAgentParameters,
        "AVM": jps.AnticipationVelocityModelAgentParameters,
    }.get(CROWD_MODEL, jps.CollisionFreeSpeedModelAgentParameters)
    return cls(
        journey_id=journey_id,
        stage_id=stage_id,
        position=position,
        desired_speed=speed,
        radius=radius,
    )

"""Local dashboard adapter for the single qualified student. Torch is optional."""
from math import isfinite

from junctioniq.ai.checkpoint import Unavailable, weights
from junctioniq.common.catalog import badges
from junctioniq.controllers import Action
from junctioniq.controllers.registry import Entry, REGISTRY
from junctioniq.safety import Timing

KEY = "expert_guided"
NAME = "AI V3.1-B — Expert Guided"


class LiveStudent:
    name = NAME

    def __init__(self):
        net = weights()
        import torch
        from junctioniq.ai.policy import Independent
        if torch.get_num_threads() != 1:
            torch.set_num_threads(1)
        self.policy = Independent(net)
        self.switches = 0

    def decide(self, observation):
        # Engine calls only during locked intervals and the terminal sample.
        return Action.HOLD


CONTROLLERS = {**REGISTRY, KEY: Entry(NAME, "Frozen B-123 · CPU · independent 1 s reviews",
               "ai", LiveStudent, {"inputs": 95, "interval": 1}, ("neural",), timing=Timing(interval=1))}


# Published primary means from the independent timing study.
QUALIFICATION = [
    dict(name=name, delay_s=delay, veh_h=flow, wait95_s=wait)
    for name, delay, flow, wait in (
        (REGISTRY["native"].name, 60.506, 1303.440, 158.590),
        (REGISTRY["saturation"].name, 46.431, 1340.240, 120.138),
        (NAME + " · B-123 independent (selected)", 44.913, 1341.200, 117.046),
        ("B-42 independent", 44.306, 1345.680, 116.066),
        ("B-123 scheduled", 45.868, 1341.800, 119.524),
        ("B-42 scheduled", 46.586, 1336.480, 121.462),
        ("Independent · two-model mean", 44.609, 1343.440, 116.556),
        ("Scheduled · two-model mean", 46.227, 1339.140, 120.493),
    )
]


def live_badges(key):
    if key == KEY:
        return ["Recommended AI"]
    if key == "saturation":
        return ["Best Rule-Based"]
    return badges(key)


def catalog():
    rows = [dict(v.public(k), badges=live_badges(k)) for k, v in CONTROLLERS.items()]
    try:
        weights()
    except Unavailable as exc:
        rows[-1].update(live=False, unavailable=str(exc))
    return rows


def advance(r):
    """Run exactly one step. The ordinary engine still owns every transition."""
    if not r.control or not isinstance(r.control.engine.controller, LiveStudent):
        r.step()
        return
    import numpy as np
    engine = r.control.engine
    controller = engine.controller
    policy = controller.policy
    obs = r.step(external=True)
    policy.observe(obs)
    if not r.awaiting_action:
        return
    if r.time == r.cfg["duration"]:
        r.resume()
        return
    legal = engine.legal_green(obs)
    mask = np.array([a in legal for a in Action])
    choice, kind = policy.propose(mask)
    if choice is None or not mask[choice]:
        raise RuntimeError("AI observation or legal selection unavailable")
    r.resume(tuple(Action)[choice])
    event = engine.log[-1]
    if event["time_s"] != obs.time_s:
        raise RuntimeError("AI decision misalignment")
    if kind == "review" and choice and event["accepted"] and not event["override"]:
        controller.switches += 1
    detail = dict(approach=obs.signal.green, reason=kind,
                  explanation={"review": "Neural choice.", "mandatory": "Required switch, neural destination.",
                               "single": "Only one legal action. No inference."}[kind],
                  legal=mask.tolist(), neural_count=len(policy.latencies), voluntary=controller.switches,
                  model="V3.1-B · B-123", interval_s=1)
    if policy.last_outputs is not None:
        # The qualified forward pass masks illegal logits to negative infinity.
        detail.update(latency_us=policy.latencies[-1],
                      logits=[v if isfinite(v) else None for head in policy.last_outputs
                              for v in head[0].tolist()])
    event["policy"] = detail

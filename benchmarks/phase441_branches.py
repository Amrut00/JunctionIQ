"""Predefined, small paired one-action deviations with greedy continuation."""
import argparse
from hashlib import sha256
import json
from math import isclose
import xml.etree.ElementTree as ET

import numpy as np

from junctioniq.common.observations import DIRECTIONS
from junctioniq.environment import ACTIONS, Encoder, Hold
from junctioniq.environment.reward import Ledger, Reward
from junctioniq.safety import Timing
from junctioniq.simulation.runner import Runner
from .phase43 import export, policy
from .phase441 import ROOT, MODELS, case_path, profile, values

SEED = 20001
SLACK = {"low": 50, "balanced": 25, "heavy": 5, "near_saturation": 1}


def pick(choices: list[dict], target_s: float) -> dict:
    holds = (r for r in choices if not r["action"] and 120 <= r["time_s"] <= 720)
    return min(holds, key=lambda r: (abs(r["service_slack_s"]-target_s), r["time_s"]))


def snapshot(r: Runner) -> dict:
    m = r.metrics
    counts = r.control.engine.counts
    return dict(delay=m.summary()["inclusive_delay_s"], crossed=len(m.crossed),
                pending=len(m.pending), overrides=counts["fairness"]+counts["safety"],
                waits=[m.summary(s)["mean_wait_s"] for s in DIRECTIONS])


def branch(cfg, xml, agent, choice, switch):
    at, gamma = choice["time_s"], agent.cfg.gamma
    ledger, encoder = Ledger(Reward()), Encoder()
    prefix = sha256(xml)
    windows = {}
    start = at
    interval = exact = discounted = 0.
    first = None
    with Runner(scenario=cfg, routes=ET.fromstring(xml), timing=Timing(interval=1),
                controller_factory=Hold) as r:
        e = r.control.engine
        while r.time < cfg["duration"]:
            obs = r.step(external=True)
            encoder.track(obs)
            before = ledger.balances()
            ledger.sample(r.metrics, obs, r.dt)
            t = r.time
            if t > at:
                reward = ledger.cost(before)[0]
                interval += reward
                exact += gamma**(t-r.dt-at)*reward
                if r.awaiting_action or t == cfg["duration"]:
                    discounted += gamma**(start-at)*interval
                    if first is None:
                        first = dict(first_s=t-at, raw_reward=interval, exact_reward=exact)
                    interval, start = 0., t
            if t == at:
                baseline = snapshot(r)
                assert r.awaiting_action
            if t-at in (30, 60, 120) or t == cfg["duration"]:
                end = snapshot(r)
                windows[t-at] = dict(delay_vehicle_s=end["delay"]-baseline["delay"],
                    crossed=end["crossed"]-baseline["crossed"], pending=end["pending"],
                    worst_mean_wait_s=max(end["waits"]),
                    overrides=end["overrides"]-baseline["overrides"])
            if r.awaiting_action:
                if t == cfg["duration"]:
                    r.resume()
                    continue
                state = encoder.encode(obs)
                legal = e.legal_green(obs)
                mask = [a in legal for a in ACTIONS]
                index = int(agent.select([state], [mask])[0])
                if t <= at:
                    prefix.update(state.tobytes()+bytes(mask)+bytes([index]))
                if t == at:
                    alt = choice["switch"]
                    q = values(agent, state)
                    assert index == 0 and mask[alt] and alt != 0
                    assert isclose(float(q[0]-q[alt]), choice["advantage"], abs_tol=1e-6)
                    if switch:
                        index = alt
                r.resume(ACTIONS[index])
                if t == at and switch:
                    assert e.log[-1]["execution"] == "TRANSITION_ACCEPTED"
        m = r.metrics.summary()
        assert not (e.fault or e.counts["fallbacks"] or r.control.uncleared or
                    m["collisions"] or m["teleports"] or m["unaccounted"] or
                    any(h.avoidable for h in e.service.history.values()))
        assert isclose(ledger.stopped+ledger.insertion, m["inclusive_delay_s"])
        rows = [dict(window_s=w, **row, **first, interval_return=discounted,
                     exact_return=exact) for w, row in windows.items()]
        return (prefix.hexdigest(), baseline), rows, m["mean_inclusive_s"]


def investigate(arm: str):
    agent = policy(MODELS[arm])
    rows = []
    for name, target in SLACK.items():
        data = json.loads(case_path(name, SEED, arm).read_text(encoding="utf8"))
        choice = pick(data["choices"], target)
        cfg, routes = profile(name, SEED, 900)
        xml = ET.tostring(routes)
        digest = sha256(xml).hexdigest()
        assert digest == data["rows"][0]["demand_sha256"]
        assert sha256(MODELS[arm].read_bytes()).hexdigest() == data["model"]
        for switch in (False, True):
            prefix, windows, delay = branch(cfg, xml, agent, choice, switch)
            if not switch:
                expected = prefix
                assert isclose(delay, data["rows"][0]["mean_inclusive_s"])
            else:
                assert prefix == expected
            rows.extend(dict(scenario=name, seed=SEED, controller=arm, demand_sha256=digest,
                             at_s=choice["time_s"], slack_s=choice["service_slack_s"],
                             deadline_s=choice["deadline_s"], predicted_gap=choice["advantage"],
                             action=choice["switch"] if switch else 0, **r) for r in windows)
        print(name, choice["time_s"], flush=True)
    export(ROOT/f"branches_{arm}.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=["best", "double_best"])
    investigate(parser.parse_args().arm)

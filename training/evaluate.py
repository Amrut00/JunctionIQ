"""Matched greedy policy evaluation. Full accounting stays outside inference."""
import argparse
from hashlib import sha256
import json
import xml.etree.ElementTree as ET

from junctioniq.common.catalog import display, learner_key
from junctioniq.common.observations import DIRECTIONS
from junctioniq.environment import JunctionEnv
from .agent import Agent
from .checkpoint import load
from .config import Config


def summary(env, total):
    r = env.runner
    e = r.control.engine
    m = r.metrics.summary()
    if abs(total*100 + m["inclusive_delay_s"]) > 1e-5:
        raise RuntimeError("Reward failed to reconcile")
    violations = sum(h.avoidable+h.unavoidable for h in e.service.history.values())
    if (e.fault or e.counts["fallbacks"] or r.control.uncleared or m["unaccounted"]
            or m["teleports"] or m["collisions"] or any(h.avoidable for h in e.service.history.values())):
        raise RuntimeError("Safety or accounting failure")
    return dict(reward=total, sha256=sha256(ET.tostring(r.routes)).hexdigest(),
                missed=sum(r.analytics.records.equity.misses.values()) if r.analytics else None,
                over_300=sum(t > 300 for t in r.metrics.wait.values()),
                safety=e.counts["safety"], fairness=e.counts["fairness"], violations=violations,
                **{s+"_wait": r.metrics.summary(s)["mean_wait_s"] for s in DIRECTIONS},
                **{k: m[k] for k in ("mean_inclusive_s", "inclusive_delay_s", "crossed",
                   "max_wait_s", "p95_wait_s", "stopped_vehicle_s", "inserted_delay_s",
                   "pending_delay_s", "pending", "unfinished", "collisions", "teleports")})


def evaluate(agent):
    c = agent.cfg
    rows = []
    with JunctionEnv(instrumented=True) as env:
        for name in c.validation:
            x, info = env.reset(seed=c.validation_seed, options=dict(scenario=name, duration=c.duration))
            total = 0.
            while True:
                action = int(agent.select([x], [info["action_mask"]])[0])
                x, reward, end, limit, info = env.step(action)
                if info["discard"] or not info["valid"]:
                    raise RuntimeError("Invalid evaluation step")
                total += reward
                if end or limit:
                    break
            rows.append(dict(scenario=name, seed=c.validation_seed, **summary(env, total)))
    return rows


def learner(config, device):
    with JunctionEnv() as env:
        return Agent(config, env.observation_space.shape[0], int(env.action_space.n), device)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "cpu"))
    args = parser.parse_args()
    saved = load(args.model)
    model = learner(Config(**saved["config"]), args.device)
    model.online.load_state_dict(saved["online"])
    label = learner_key(model.cfg.algorithm, model.cfg.exact)
    print(json.dumps([dict(row, controller=model.cfg.algorithm, controller_name=display(label))
                      for row in evaluate(model)], indent=2))

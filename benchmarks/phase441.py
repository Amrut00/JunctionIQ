"""Matched Phase 4.4.1 evaluation. No learner updates or dashboard registrations."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from traci.exceptions import TraCIException

from junctioniq.environment import ACTIONS
from junctioniq.simulation.actuated import profile, PROFILES
from . import phase43
from .phase43 import BASE, PRIMARY, STUDY, measure, policy
from .phase43_report import read

ROOT = Path("outputs/ddqn_phase441")
CASES = ROOT / "cases"
SEEDS = (20000, 20001, 20002)
MODELS = {"best": PRIMARY/"best-model.pt", "final": PRIMARY/"final-model.pt",
          "double_best": ROOT/"best-model.pt", "double_final": ROOT/"final-model.pt"}
ARMS = (*BASE, "legal_hold", *MODELS)


def legal_hold(mask) -> int:
    """HOLD is index zero. Break mandatory destination ties N, E, S, W."""
    for i, allowed in enumerate(mask):
        if allowed:
            return i
    raise ValueError("Empty legal mask")


class LegalHold:
    def select(self, states, masks):
        return [legal_hold(mask) for mask in masks]


def values(agent, state) -> np.ndarray:
    import torch
    with torch.no_grad():
        return agent.online(torch.as_tensor(state).unsqueeze(0))[0].numpy()


class Decisions:
    def __init__(self, agent):
        self.agent = agent
        self.rows = []
        self.signals = []
        self.agreed = 0

    def __call__(self, obs, state, mask, index):
        self.agreed += index == legal_hold(mask)
        row = dict(time_s=obs.time_s, action=index, eligible=mask[0] and any(mask[1:]))
        self.rows.append(row)
        if not row["eligible"]:
            return
        side = obs.signal.green
        row.update(current=side, green_s=obs.signal.green_s, current_queue=obs.approaches[side].queue)
        for name, a in obs.approaches.items():
            row.update({name+"_queue": a.queue, name+"_max_wait_s": a.max_wait_s,
                        name+"_mean_wait_s": a.mean_wait_s, name+"_discharges": a.flow.discharges,
                        name+"_idle_s": a.flow.occupied_idle_s, name+"_saturated": a.flow.saturated})
        if isinstance(self.agent, LegalHold):
            return
        q = values(self.agent, state)
        switches = np.flatnonzero(mask[1:])+1
        best = int(switches[q[switches].argmax()])
        row.update(q_hold=float(q[0]), switch=best, q_best=float(q[best]),
                   q_mean=float(q[switches].mean()), advantage=float(q[0]-q[best]))

    def finish(self, engine, duration):
        events = {v["time_s"]: v for v in engine.log}
        overrides = [t for t, event in events.items() if event["override"]]
        self.signals = [(v["time_s"], v["stage"], v["next"]) for v in engine.transitions]
        for i, row in enumerate(self.rows):
            if not row["eligible"]:
                continue
            t = row["time_s"]
            end = self.rows[i+1]["time_s"] if i+1 < len(self.rows) else duration
            event = events[t]
            deadlines = [v for k, v in event["remaining_s"].items()
                         if k != row["current"] and v is not None]
            row.update(deadline_s=min(deadlines, default=None),
                       service_slack_s=-min(v[0] for v in event["orders"].values()),
                       elapsed_s=end-t, intervention=any(t <= s < end for s in overrides),
                       voluntary=event["execution"] == "TRANSITION_ACCEPTED")
        return dict(agreed=self.agreed if self.rows else None, decisions=len(self.rows),
                    eligible=sum(r["eligible"] for r in self.rows),
                    eligible_holds=sum(r["eligible"] and not r["action"] for r in self.rows),
                    maximum_endings=sum(e["execution"] == "MAX_GREEN_REACHED" for e in events.values()),
                    maximum_overrides=sum(e["execution"] == "MAX_GREEN_REACHED" and
                                          bool(e["override"]) for e in events.values()))


def case_path(scenario: str, seed: int, arm: str, directory: Path = CASES) -> Path:
    return directory / f"{scenario}-{seed}-{arm}.json"


def trial(case):
    cfg, xml, arm, model, path = case
    agent = None
    if model is not None:
        agent = policy(model)
    elif arm == "legal_hold":
        agent = LegalHold()
    for attempt in range(2):
        audit = Decisions(agent) if arm != "native" else None
        try:
            rows = measure(cfg, xml, arm, agent, startup=phase43.startup_lock, observer=audit)
            break
        except TraCIException as exc:
            if attempt or "server already finished" not in str(exc):
                raise
    data = dict(rows=rows, signals=audit.signals if audit else [],
                choices=[r for r in audit.rows if r["eligible"]] if audit else [],
                model=sha256(model.read_bytes()).hexdigest() if model is not None else None)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf8")
    tmp.replace(path)
    return path.name


def inputs():
    archived = {(r["scenario"], int(r["seed"])): r["demand_sha256"]
                for r in read(STUDY, "final") if r["side"] == "total" and r["controller"] == "native"}
    for name in PROFILES:
        for seed in SEEDS:
            cfg, routes = profile(name, seed, 900)
            xml = ET.tostring(routes)
            if sha256(xml).hexdigest() != archived[name, seed]:
                raise ValueError("Demand mismatch")
            yield cfg, xml


def study(arms, workers: int, resume: bool, *, models=MODELS, directory: Path = CASES):
    directory.mkdir(parents=True, exist_ok=True)
    cases = []
    for cfg, xml in inputs():
        for arm in arms:
            path = case_path(cfg["name"], cfg["seed"], arm, directory)
            if not resume or not path.exists():
                cases.append((cfg, xml, arm, models.get(arm), path))
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx, initializer=phase43.initialize_pool,
                             initargs=(ctx.Lock(),)) as pool:
        for i, name in enumerate(pool.map(trial, cases), 1):
            if i % 10 == 0 or i == len(cases):
                print(i, len(cases), name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--arms", choices=ARMS, nargs="+", default=ARMS)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    study(args.arms, args.workers, args.resume)

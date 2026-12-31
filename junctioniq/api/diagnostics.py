"""Bounded execution records, separate from high-frequency vehicle snapshots."""
from collections import deque
from dataclasses import asdict

from junctioniq.controllers.actuated import successors


def fleet(r):
    meta = r.analytics.meta
    return [dict(v, approach=meta[v["id"]]["approach"], movement=meta[v["id"]]["movement"],
                 halted=v["speed_mps"] < r.threshold) for v in r.visual["vehicles"]]


def timing(r):
    if not r.control:
        return None
    e = r.control.engine
    s = r.observation.signal
    limit = e.cfg.minimum if s.green else e.cfg.clearance if s.stage == "all_red" else e.cfg.yellow
    evaluation = r.time + e.cfg.interval - r.time % e.cfg.interval
    return dict(stage=e.stage, mandatory=max(0, limit-s.elapsed_s), reserved=e.next,
                minimum=e.cfg.minimum, maximum=e.cfg.maximum,
                evaluation=evaluation if evaluation <= r.cfg["duration"] else None,
                competing=bool(e.service.demand - {s.green}), fault=e.fault)


class Decisions:
    def __init__(self):
        self.rows = deque(maxlen=4096)
        self.phase = None
        self.serial = 0
        self.policy = self.neural = None
        self.meaningful = None

    def sample(self, r):
        phase = r.observation.signal.stage
        if r.control:
            log = r.control.engine.log
            if not log or log[-1]["time_s"] != r.time:
                return
            event = dict(log[-1])
            detail = event.get("policy")
            if detail and "passage_gap_s" in detail and detail["approach"]:
                side = detail["approach"]
                d = r.observation.approaches[side].detection
                event["policy"] = dict(detail, passage_s=d.last_passage_s,
                                       next_call=next((s for s in successors(side)
                                                       if detail["demand"][s]), None))
            if detail and detail.get("approach"):
                self.policy = event
                if detail.get('logits'):
                    self.neural = event
        else:
            if phase == self.phase:
                return
            event = dict(time_s=r.time, phase=self.phase or "start", stage=phase,
                         requested=None, applied=phase, override=None, accepted=None,
                         explanation=f"Scheduled {phase.replace('_', ' ')} in the fixed cycle.")
            self.phase = phase
        self.serial += 1
        event["id"] = self.serial
        self.rows.append(event)
        if (not self.meaningful or event["override"] or event.get("fallback")
                or event["phase"] != event["stage"] or event.get("requested") != "HOLD"
                or event.get("policy", {}).get("reason") !=
                self.meaningful.get("policy", {}).get("reason")):
            self.meaningful = event

    def state(self, r):
        data = dict(latest=self.rows[-1] if self.rows else None, meaningful=self.meaningful)
        if r.control:
            e = r.control.engine
            data.update(neural=self.neural, policy=self.policy, counts=dict(e.counts), fault=e.fault,
                        target=e.cfg.target, services={s: dict(asdict(h), present=s in e.service.demand)
                                                       for s, h in e.service.history.items()})
        return data

    def page(self, kind, before, limit):
        def matches(x):
            return (kind == "all" or x["override"] == kind
                    or kind == "changes" and x["phase"] != x["stage"]
                    or kind == "extensions" and x["phase"] == x["stage"] == "green"
                    and x["accepted"] and x["requested"] == "HOLD"
                    and x["elapsed_s"] >= x["constraints"]["minimum"] and bool(set(x["demand"]) - {x["approach"]})
                    or kind == "sensor" and x.get("fallback") == "SENSOR_FAILURE")
        rows = [x for x in reversed(self.rows) if (not before or x["id"] < before) and matches(x)]
        return dict(rows=rows[:limit], more=len(rows) > limit, latest_id=self.serial)

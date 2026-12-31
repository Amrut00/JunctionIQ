"""Matched supervised controller evaluation, including action attribution."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack, nullcontext
from hashlib import sha256
import multiprocessing as mp
from pathlib import Path
from statistics import fmean
import xml.etree.ElementTree as ET

from benchmarks.actuated import Trace, save
from junctioniq.common.observations import DIRECTIONS
from junctioniq.controllers.registry import REGISTRY
from junctioniq.environment import ACTIONS, Encoder, Hold
from junctioniq.safety import Timing
from junctioniq.simulation.actuated import profile, PROFILES
from junctioniq.simulation.runner import Runner

PANEL = ("balanced", "heavy", "near_saturation", "directional_imbalance", "uturn_heavy")
BASE = ("native", "cyclic", "actuated", "adaptive", "saturation")
STUDY = Path("outputs/dqn43_study")
PRIMARY = Path("outputs/dqn_phase43")


def policy(path, initial=False):
    from training.checkpoint import load
    from training.evaluate import learner
    from training.config import Config
    saved = load(path)
    agent = learner(Config(**saved["config"]), "cpu")
    if not initial:
        agent.online.load_state_dict(saved["online"])
    return agent


def behavior(e, duration, interval):
    """Count actual boundaries, not every masked tick during intergreen."""
    counts, streaks, spans = Counter(), [], []
    since = None
    for event in e.log:
        t = event["time_s"]
        ending = event["phase"] == "green" and event["stage"] == "yellow"
        eligible = (event["phase"] == "green" and event["elapsed_s"] >= e.cfg.minimum
                    and t % interval == 0 and t < duration)
        n = sum(v and a.side != event["approach"] for a, v in event["legal"].items())
        if eligible:
            counts["choices" if n > 1 else "forced"] += 1
            counts["opportunities"] += 1
            counts["risk"] += any(x is not None and x <= 9+interval for x in event["remaining_s"].values())
            counts["requested_"+event["requested"]] += 1
            counts["executed_"+event["applied"].value] += 1
            counts["decision_changes"] += ending
            if event["requested"] == "HOLD":
                counts["free_holds"] += n > 1
                if since is None:
                    since = t
            elif since is not None and not ending:
                streaks.append(t-since)
                since = None
        if event["override"]:
            counts["between"] += not eligible
            counts["off_grid"] += t % interval != 0
        if ending:
            spans.append(event["elapsed_s"])
            mandatory = event["execution"] in ("MAX_GREEN_REACHED", "SERVICE_DEADLINE_RISK")
            if event["override"] or mandatory:
                counts["supervised"] += 1
            elif n == 1:
                counts["masked"] += 1
            else:
                counts["voluntary"] += 1
            if eligible and n == 1 and event["requested_next"] and event["accepted"]:
                counts["forced_request"] += 1
            if since is not None:
                streaks.append(t-since)
                counts["hold_to_forced"] += mandatory and (not eligible or event["requested"] == "HOLD")
                since = None
    if since is not None:
        streaks.append(duration-since)
    keys = "opportunities choices forced risk decision_changes free_holds supervised voluntary masked forced_request between off_grid hold_to_forced".split()
    keys.extend(prefix+a.value for prefix in ("requested_", "executed_") for a in ACTIONS)
    fair, safety = e.counts["fairness"], e.counts["safety"]
    return dict(**{k: counts[k] for k in keys}, mean_hold_s=fmean(streaks) if streaks else 0,
                max_hold_s=max(streaks, default=0), max_green_s=max(spans, default=0),
                supervised_pct=100*counts["supervised"]/len(spans) if spans else None,
                voluntary_pct=100*counts["voluntary"]/len(spans) if spans else None,
                fair_hour=fair*3600/duration, safety_hour=safety*3600/duration,
                fair_green=fair/len(spans) if spans else None,
                fair_opportunity=fair/counts["opportunities"] if counts["opportunities"] else None,
                safety_green=safety/len(spans) if spans else None,
                safety_opportunity=safety/counts["opportunities"] if counts["opportunities"] else None)


def measure(cfg, xml, label, agent=None, light=False, startup=None, observer=None):
    entry = REGISTRY.get(label)
    timing = entry.timing if entry else Timing(interval=1)
    encoder = Encoder()
    duration = cfg["duration"]
    routes = ET.fromstring(xml)
    with ExitStack() as stack:
        # Keep the port probe and connection handshake together across workers.
        with startup if startup is not None else nullcontext():
            r = stack.enter_context(Runner(scenario=cfg, routes=routes,
                                    controller_factory=entry.factory if entry else Hold,
                                    timing=timing, analytics=not light))
        trace = None if light else Trace(r)
        e = r.control.engine if r.control else None
        while r.time < duration:
            obs = r.step(external=agent is not None)
            if agent is not None:
                encoder.track(obs)
                if r.awaiting_action:
                    if r.time == duration:
                        r.resume()
                    else:
                        legal = e.legal_green(obs)
                        mask = [a in legal for a in ACTIONS]
                        state = encoder.encode(obs)
                        index = int(agent.select([state], [mask])[0])
                        assert mask[index]
                        if observer is not None:
                            observer(obs, state, mask, index)
                        r.resume(ACTIONS[index])
            if trace:
                trace.sample(r)
        assert ET.tostring(routes) == xml and len(routes) == len(r.metrics.schedule)
        meta = dict(scenario=cfg["name"], seed=cfg["seed"], controller=label,
                    demand_sha256=sha256(xml).hexdigest())
        if trace:
            rows = [dict(**meta, side=s, **trace.row(r, s)) for s in ("total", *DIRECTIONS)]
            t = rows[0]
            t["worst_direction_s"] = max((v["mean_inclusive_s"] for v in rows[1:]
                                          if v["mean_inclusive_s"] is not None), default=None)
            t["transition_s"] = t["yellow_s"]+t["clearance_s"]
            assert not t["uncleared"]
        else:
            t = dict(**meta, side="total", **r.metrics.summary())
            rows = [t]
            spans = [v["duration_s"] for v in e.transitions if v["previous"] == "green"]
            t.update(completed_greens=len(spans), avg_green_s=fmean(spans) if spans else None,
                     transition_s=duration-sum(h.green_s for h in e.service.history.values()),
                     fairness_overrides=e.counts["fairness"], deadlines=sum(
                         h.avoidable+h.unavoidable for h in e.service.history.values()))
        if any(t[k] for k in ("collisions", "teleports", "unaccounted")):
            raise RuntimeError(t)
        if e:
            if trace and t["observed_red_s"] != e.service.maximum_red:
                raise RuntimeError("Detector ledger mismatch")
            if e.fault or r.control.uncleared or e.counts["fallbacks"] or any(
                    h.avoidable for h in e.service.history.values()):
                raise RuntimeError(e.counts)
            t.update(behavior(e, duration, timing.interval), safety_overrides=e.counts["safety"])
        elif trace:
            t["max_green_s"] = max((g for greens in trace.green.values() for g in greens), default=0)
        if observer is not None:
            t.update(observer.finish(e, duration))
        return rows


def initialize_pool(lock):
    global startup_lock
    startup_lock = lock


def trial(case):
    cfg, xml, label, model = case
    agent = policy(model, label == "initial") if model else None
    return measure(cfg, xml, label, agent, startup=startup_lock)


def export(path, rows):
    keys = dict.fromkeys(k for row in rows for k in row)
    save(path, [keys | row for row in rows])


def study(mode, root, workers):
    STUDY.mkdir(parents=True, exist_ok=True)
    smoke = Path("outputs/dqn42/best-model.pt")
    models = {"initial": smoke, "smoke": smoke}
    if mode == "final":
        models = {x: root/(x+"-model.pt") for x in ("best", "final")}
    cases = []
    for name in (PANEL if mode == "initial" else PROFILES):
        for seed in ((20000,) if mode == "initial" else (20000, 20001, 20002)):
            cfg, routes = profile(name, seed, 900)
            xml = ET.tostring(routes)
            cases.extend((cfg, xml, label, models.get(label)) for label in (*BASE, *models))
    rows = []
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx, initializer=initialize_pool,
                             initargs=(ctx.Lock(),)) as pool:
        for i, batch in enumerate(pool.map(trial, cases), 1):
            rows.extend(batch)
            if i % 7 == 0:
                assert len({v["demand_sha256"] for v in rows[-35:]}) == 1
                print(i, batch[0]["scenario"], batch[0]["seed"], flush=True)
                export(STUDY/(mode+".csv"), rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["initial", "final"])
    parser.add_argument("--root", type=Path, default=PRIMARY)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    study(args.mode, args.root, args.workers)

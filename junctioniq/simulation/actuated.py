"""Offline vehicle-actuated demo with optional SUMO-GUI."""
import argparse
import json
from functools import partial

from junctioniq.controllers.actuated import VehicleActuated
from .demand import load, presets
from .four_way import demand, vehicle
from .runner import Runner

PROFILES = (*presets(), "uturn_heavy", "single", "isolated", "reversal")


def profile(name: str, seed: int, duration: float):
    if name not in PROFILES:
        raise ValueError(name)
    options = dict(network="extended", seed=seed, duration=duration, name=name)
    if name == "uturn_heavy":
        options.update(rate_per_hour=420, turns=dict(left=.1, straight=.15, right=.25, uturn=.5))
    if name in ("single", "isolated"):
        options.update(rate_per_hour=0, rates={"north": 1500})
    if name == "reversal":
        options.update(rate_per_hour=0, segments=[
            dict(side=s, start=a, end=min(b, duration), rate=1200)
            for s, a, b in [("north", 0, 450), ("south", 450, duration)] if duration > a])
    cfg = load(name if name in presets() else "balanced", **options)
    routes = demand(cfg)
    if name == "isolated":
        for t in range(60, int(duration)+1, 120):
            if t < duration:
                routes.append(vehicle("west", 1, "car", t, f"isolated_{t}"))
        routes[:] = sorted(routes, key=lambda v: float(v.get("depart")))
    return cfg, routes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=PROFILES, default="balanced")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--duration", type=float, default=900)
    parser.add_argument("--speed", type=float)
    parser.add_argument("--gap", type=float, default=3)
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args()
    demo(args, partial(VehicleActuated, args.gap), f"gap {args.gap:g}s")


def demo(args, factory, label, detailed=False):
    cfg, routes = profile(args.scenario, args.seed, args.duration)
    with Runner(scenario=cfg, routes=routes, gui=args.gui, speed=args.speed,
                controller_factory=factory) as r:
        print(f"{args.scenario} seed {args.seed} | {label} | scheduled {len(routes)}")
        while r.time < args.duration:
            r.step()
            e = r.control.engine
            if e.log and e.log[-1]["time_s"] == r.time:
                event = e.log[-1]
                detail = event.get("policy", {})
                print(f"{r.time:6.1f}s {event['approach']} {event['phase']} "
                      f"{detail.get('reason', '')} {detail.get('explanation', '')} "
                      f"| {event['execution']} -> {event['stage']} {event['applied']}", flush=True)
                if detailed:
                    print(json.dumps(event, allow_nan=False))
            if not r.time % 30 or r.time == args.duration:
                m = r.metrics.summary()
                print(f"{r.time:g}s | queued {m['queue']} | crossed {m['crossed']} | "
                      f"pending {m['pending']} | mean stopped {m['mean_wait_s']:.2f}s", flush=True)


if __name__ == "__main__":
    main()

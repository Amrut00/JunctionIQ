"""Terminal demonstration of the observation contract."""

import argparse
import json
import math
from pathlib import Path

from .runner import Runner
from .demand import presets, load
from junctioniq.common.observations import DIRECTIONS


def show(r: Runner):
    obs = r.observation
    print(f"\n{r.time:7.1f}s  {obs.signal.stage}  elapsed {obs.signal.elapsed_s:.1f}s"
          f"  crossed {len(r.metrics.crossed)}")
    print("Side     Vehicles  Queue  Mean wait(s)  Max wait(s)  Entries/h")
    for side, a in obs.approaches.items():
        print(f"{side:6} {a.vehicles:10} {a.queue:6} {a.mean_wait_s:13.2f}"
              f" {a.max_wait_s:12.2f} {a.rate_vph:10.1f}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--scenario", choices=presets(), default="balanced")
    choice.add_argument("--config", type=Path)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--dominant", choices=DIRECTIONS)
    parser.add_argument("--multiplier", type=float)
    parser.add_argument("--rate", action="append", default=[], metavar="SIDE=VPH")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--uturn-heavy", action="store_true")
    parser.add_argument("--group", choices=("lane", "type", "movement", "approach"))
    parser.add_argument("--surge", choices=DIRECTIONS, help="Apply a 2.5x surge at 30 s for 60 s")
    parser.add_argument("--events", type=Path, help="Export runtime event log")
    parser.add_argument("--duration", type=float)
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--speed", type=float, help="simulated seconds per wall second")
    parser.add_argument("--json", type=Path, help="write final controller observation")
    args = parser.parse_args()
    if args.list:
        print("\n".join(presets()))
        return
    try:
        options = {k: v for k, v in vars(args).items()
                   if k in ("seed", "duration", "dominant", "multiplier") and v is not None}
        if args.extended or args.uturn_heavy:
            options["network"] = "extended"
        if args.uturn_heavy:
            options.update(name="uturn_heavy", turns=dict(left=.1, straight=.15, right=.25, uturn=.5),
                           rate_per_hour=420)
        cfg = load(args.config or args.scenario, **options)
        if args.surge and cfg["duration"] < 90:
            parser.error("Runtime surge requires at least 90 seconds")
        for item in args.rate:
            side, rate = item.split("=")
            cfg.setdefault("rates", {})[side] = float(rate)
        with Runner(scenario=cfg, gui=args.gui, speed=args.speed, analytics=bool(args.group),
                    runtime=bool(args.surge or args.events)) as r:
            print(f"{cfg['name']}  seed {cfg['seed']}  scheduled {len(r.metrics.schedule)}")
            for value in (cfg["duration"], args.interval):
                if not math.isfinite(value) or value <= 0 or value % r.dt:
                    parser.error(f"duration and interval must be positive multiples of {r.dt}")
            while r.time < cfg["duration"]:
                target = min(r.time + args.interval, cfg["duration"])
                if args.surge and r.time < 30 <= target:
                    r.step(round((30 - r.time) / r.dt))
                    print(r.trigger_surge(args.surge, 2.5, 60))
                    print("Updated schedule:", len(r.metrics.schedule))
                if target > r.time:
                    r.step(round((target - r.time) / r.dt))
                show(r)
                if args.group:
                    print("Group           Active  Incoming Queue Stops Crossed")
                    for key, group in r.analytics.groups(args.group).items():
                        print(f"{key:16}{group['active']:6} {group['incoming']:9}"
                              f" {group['queue']:5} {group['stops']:5} {group['crossed']:7}")
            if args.events:
                args.events.parent.mkdir(parents=True, exist_ok=True)
                args.events.write_text(json.dumps(r.runtime.log, indent=2), encoding="utf-8")
            if args.json:
                args.json.parent.mkdir(parents=True, exist_ok=True)
                args.json.write_text(r.observation.to_json() + "\n", encoding="utf-8")
    except KeyboardInterrupt:
        print("Simulation interrupted.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

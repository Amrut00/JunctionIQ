"""Terminal demonstration of the observation contract."""

import argparse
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
        cfg = load(args.config or args.scenario, **options)
        for item in args.rate:
            side, rate = item.split("=")
            cfg.setdefault("rates", {})[side] = float(rate)
        with Runner(scenario=cfg, gui=args.gui, speed=args.speed) as r:
            print(f"{cfg['name']}  seed {cfg['seed']}  scheduled {len(r.metrics.schedule)}")
            for value in (cfg["duration"], args.interval):
                if not math.isfinite(value) or value <= 0 or value % r.dt:
                    parser.error(f"duration and interval must be positive multiples of {r.dt}")
            while r.time < cfg["duration"]:
                r.step(round(min(args.interval, cfg["duration"] - r.time) / r.dt))
                show(r)
            if args.json:
                args.json.parent.mkdir(parents=True, exist_ok=True)
                args.json.write_text(r.observation.to_json() + "\n", encoding="utf-8")
    except KeyboardInterrupt:
        print("Simulation interrupted.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

"""Terminal demonstration of the observation contract."""

import argparse
import math
from pathlib import Path

from .runner import Runner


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
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--duration", type=float, default=900)
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--speed", type=float, help="simulated seconds per wall second")
    parser.add_argument("--json", type=Path, help="write final controller observation")
    args = parser.parse_args()
    try:
        with Runner(args.seed, gui=args.gui, speed=args.speed) as r:
            for value in (args.duration, args.interval):
                if not math.isfinite(value) or value <= 0 or value % r.dt:
                    parser.error(f"duration and interval must be positive multiples of {r.dt}")
            while r.time < args.duration:
                r.step(round(min(args.interval, args.duration - r.time) / r.dt))
                show(r)
            if args.json:
                args.json.parent.mkdir(parents=True, exist_ok=True)
                args.json.write_text(r.observation.to_json() + "\n", encoding="utf-8")
    except KeyboardInterrupt:
        print("Simulation interrupted.")


if __name__ == "__main__":
    main()

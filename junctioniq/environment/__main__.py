"""Random legal smoke episode, optionally displayed by SUMO-GUI."""
import argparse
from . import JunctionEnv

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="balanced")
    parser.add_argument("--duration", type=float, default=120)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args()
    with JunctionEnv(render_mode="human" if args.gui else None) as env:
        env.action_space.seed(args.seed)
        obs, info = env.reset(seed=args.seed, options=dict(scenario=args.scenario, duration=args.duration))
        total = 0.
        while True:
            action = env.action_space.sample(mask=info["action_mask"])
            obs, reward, done, limit, info = env.step(action)
            if info["discard"]:
                raise RuntimeError(info["reason"])
            total += reward
            if done or limit:
                break
        print(dict(shape=obs.shape, time=info["time_s"], reward=total,
                   inclusive_delay_s=env.runner.metrics.summary()["inclusive_delay_s"]))

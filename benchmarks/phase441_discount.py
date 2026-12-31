"""Replay the first completed episode from each collector without learning."""
from math import isclose

import numpy as np

from junctioniq.environment import JunctionEnv
from training.checkpoint import load
from .phase43 import export
from .phase43_report import read
from .phase441 import ROOT


def sample():
    saved = load(ROOT/"latest.pt")
    replay = saved["replay"][1]
    actions = read(ROOT, "actions")[:saved["steps"]]
    rows = []
    with JunctionEnv(interval_gamma=saved["config"]["gamma"], stop_at_locked_limit=True) as env:
        for worker in range(4):
            first = actions[worker]
            seed = int(first["seed"])
            state, info = env.reset(seed=seed, options=dict(scenario=first["scenario"], duration=900))
            for i, r in enumerate(actions):
                if int(r["seed"]) != seed:
                    continue
                assert int(r["worker"]) == worker
                np.testing.assert_array_equal(state, replay["state"][i].numpy())
                np.testing.assert_array_equal(info["action_mask"], replay["mask"][i].numpy())
                action = int(r["requested"])
                state, reward, terminated, truncated, info = env.step(action)
                assert not info["discard"] and not terminated and info["valid"]
                raw = info["undiscounted_reward"]
                assert isclose(raw, replay["reward"][i].item(), rel_tol=1e-6)
                assert info["elapsed_s"] == float(r["duration"])
                rows.append(dict(step=i+1, worker=worker, seed=seed, scenario=r["scenario"],
                                 action=action, elapsed_s=info["elapsed_s"],
                                 raw=raw, exact=reward, difference=reward-raw))
                if truncated:
                    break
            else:
                raise ValueError("Expected a complete episode")
    export(ROOT/"discount.csv", rows)
    print(len(rows), "matched transitions")


if __name__ == "__main__":
    sample()

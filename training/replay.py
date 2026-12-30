"""Compact CPU replay with equal sampling probability per represented scenario."""
import numpy as np
import torch


class Replay:
    def __init__(self, capacity, inputs, actions):
        self.capacity = capacity
        self.size = self.cursor = 0
        self.data = {k: np.empty((capacity, inputs), np.float32) for k in ("state", "next_state")}
        self.data.update({k: np.empty((capacity, actions), bool) for k in ("mask", "next_mask")})
        for dtype, keys in [(np.uint8, "action executed scenario"), (np.float32, "reward elapsed"),
                            (bool, "bootstrap terminated truncated intervention forced")]:
            for k in keys.split():
                self.data[k] = np.empty(capacity, dtype)

    @property
    def nbytes(self):
        return sum(a.nbytes for a in self.data.values())

    def add(self, state, mask, action, result, scenario):
        successor, reward, terminated, truncated, info = result
        if info["discard"]:
            return False
        next_mask = info["action_mask"]
        bootstrap = not terminated and info["bootstrap"]
        if (not 0 <= action < len(mask) or not mask[action] or not info["valid"]
                or info["requested"] != action or (bootstrap and not np.any(next_mask))
                or not np.isfinite([reward, info["elapsed_s"]]).all() or info["elapsed_s"] <= 0
                or not np.isfinite(state).all() or not np.isfinite(successor).all()):
            raise ValueError("Invalid replay transition")
        row = dict(state=state, mask=mask, action=action, reward=reward, next_state=successor,
                   next_mask=next_mask, elapsed=info["elapsed_s"], bootstrap=bootstrap,
                   terminated=terminated, truncated=truncated, executed=info["executed"],
                   intervention=info["intervention"], forced=np.count_nonzero(mask)==1, scenario=scenario)
        for key, value in row.items():
            self.data[key][self.cursor] = value
        self.size = min(self.capacity, self.size+1)
        self.cursor = (self.cursor+1) % self.capacity
        return True

    def sample(self, batch, rng):
        labels = self.data["scenario"][:self.size]
        if not self.size:
            raise ValueError("Replay is empty")
        selected = rng.choice(np.unique(labels), batch)
        indices = np.empty(batch, dtype=np.int64)
        for label in np.unique(selected):
            use = selected == label
            indices[use] = rng.choice(np.flatnonzero(labels == label), use.sum())
        return {k: v[indices] for k, v in self.data.items()}

    def pack(self):
        return self.cursor, {k: torch.from_numpy(v[:self.size]) for k, v in self.data.items()}

    def restore(self, saved):
        self.cursor, arrays = saved
        self.size = len(arrays["action"])
        for k, v in arrays.items():
            self.data[k][:self.size] = v.numpy()

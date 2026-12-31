"""Checked, deterministic offline examples. No live simulation or torch required."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

import numpy as np

from junctioniq.controllers import Action
from junctioniq.environment.expert_features import EXTRA, DIVISORS
from junctioniq.environment.features import NAMES, LOW, SCALES

VERSION = "v5-demo-1"
GROUPS = ("train", "development", "audit")


def manifest(root: Path) -> dict:
    meta = json.loads((root / "manifest.json").read_text(encoding="utf8"))
    if (meta["version"] != VERSION or meta["observation"] != "95+sensor-v1"
            or meta["names"] != list(NAMES) or meta["extra"] != list(EXTRA)
            or meta["base_divisors"] != SCALES.tolist()*4 + [1]*9 + [45, 10]
            or meta["divisors"] != DIVISORS or meta["duration_s"] != 900
            or meta["actions"] != [a.value for a in Action]):
        raise ValueError("Unsupported demonstration schema")
    seeds, hashes, counts = set(), set(), Counter()
    for ep in meta["episodes"]:
        seed = ep["seed"]
        if (ep["group"] not in GROUPS or seed in seeds or not 10000 <= seed < 20000
                or not re.fullmatch("[a-f0-9]{64}", ep["demand_sha256"])
                or ep["demand_sha256"] in hashes or not re.fullmatch("[a-z_]+", ep["scenario"])
                or ep["episode"] != f'{ep["scenario"]}-{seed}'
                or sum(ep["counts"].values()) != 900):
            raise ValueError("Invalid or overlapping episode")
        seeds.add(seed)
        hashes.add(ep["demand_sha256"])
        counts.update(ep["counts"])
    if not seeds or counts != Counter(meta["counts"]):
        raise ValueError("Dataset count mismatch")
    return meta


def read_episode(root: Path, ep: dict) -> dict[str, np.ndarray]:
    path = root / (ep["episode"] + ".npz")
    if sha256(path.read_bytes()).hexdigest() != ep["sha256"]:
        raise ValueError(f"Digest mismatch for {path}")
    with np.load(path, allow_pickle=False) as archive:
        d = dict(archive)
    x, extra, mask = d["base"], d["extra"], d["mask"]
    if (x.shape != (900, len(NAMES)) or extra.shape != (900, len(EXTRA))
            or d["request"].dtype != np.int64 or d["executed"].dtype != np.int64
            or mask.shape != (900, 5) or mask.dtype != bool
            or x.dtype != np.float32 or extra.dtype != np.float32
            or not ((LOW <= x) & (x <= 1)).all() or not ((0 <= extra) & (extra <= 1)).all()
            or not np.array_equal(d["time"], np.arange(1, 901))
            or Counter(d["label"].tolist()) != Counter(ep["counts"])):
        raise ValueError("Malformed episode")
    idx = d["primary"]
    keep = np.isin(d["label"], ["hold", "switch"])
    if (not np.array_equal(idx, np.flatnonzero(keep))
            or not np.array_equal(d["excluded"], np.flatnonzero(~keep))
            or not np.array_equal(d["voluntary"], keep)):
        raise ValueError("Invalid partition")
    y = d["request"][idx]
    if (not ((0 <= y) & (y < 5)).all() or not mask[idx, y].all()
            or not mask[idx, 0].all() or not mask[idx, 1:].any(axis=1).all()
            or not np.array_equal(d["executed"][idx], y)
            or not np.array_equal(d["label"][idx] == "hold", y == 0)
            or not (d["review"][idx] & d["valid"][idx] & (d["override"][idx] == "")
                    & (d["phase"][idx] == "green") & (d["elapsed"][idx] >= 10)
                    & (d["time"][idx] < 900)).all()):
        raise ValueError("Invalid voluntary action")
    return d


def features(d: dict, idx: np.ndarray, representation: str) -> np.ndarray:
    x = d["base"]
    if representation == "A":
        return x[idx]
    if representation == "B":
        if (idx < 5).any():
            raise ValueError("Missing causal history")
        return np.concatenate([x[idx - lag] for lag in (0, 1, 5)], axis=1)
    if representation == "C":
        return np.concatenate([x[idx], d["extra"][idx]], axis=1)
    raise ValueError("Unknown representation")


class Demonstrations:
    """Map-style dataset yielding float32 features, boolean mask and int64 target."""

    def __init__(self, root: Path, group: str, representation: str = "C"):
        if group not in GROUPS:
            raise ValueError("Unknown split")
        rows = []
        for ep in manifest(root)["episodes"]:
            if ep["group"] == group:
                data = read_episode(root, ep)
                idx = data["primary"]
                rows.append((features(data, idx, representation), data["mask"][idx], data["request"][idx]))
        if not rows:
            raise ValueError("Empty split")
        self.x, self.mask, self.y = (np.concatenate(column) for column in zip(*rows))

    def __len__(self) -> int:
        return len(self.y)

    def __getitem__(self, index: int):
        return self.x[index], self.mask[index], self.y[index]

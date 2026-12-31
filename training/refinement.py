"""Phase 4.4.5 single-round integrity, controlled refits and classification."""
import argparse
from hashlib import sha256
import json

import numpy as np
import torch

from benchmarks.imitation import checkpoint
from training.aggregation import DATA, LIMIT, ROOT, SOURCES, manifest, plan
from training.imitation import SETTINGS, dataset, evaluate, fit, load


def check_examples(d, count):
    x, mask, student, target, time, episode = (d[k] for k in
        ("x", "mask", "student", "y", "time", "episode"))
    if (not 0 < count <= LIMIT or x.shape != (count, 177) or x.dtype != np.float32
            or not np.isfinite(x).all() or mask.shape != (count, 5) or mask.dtype != bool
            or not mask[:, 0].all() or not mask[:, 1:].any(1).all()
            or not ((x[:, -2] == 1) | (x[:, -1] == 0)).all()
            or not ((time >= 10) & (time < 900) & (time % 1 == 0)).all()
            or ((np.diff(episode) == 0) & (np.diff(time) <= 0)).any()):
        raise ValueError("Invalid pre-action state or timing")
    for y in (student, target):
        if (y.shape != (count,) or not ((y >= 0) & (y < 5)).all()
                or not mask[np.arange(count), y].all()):
            raise ValueError("Invalid request")


def combined():
    original = manifest(DATA)
    info = json.loads((ROOT/"round.json").read_text())
    episodes = info["episodes"]
    prior = set(info["excluded"])
    file = ROOT/"round.npz"
    if (info["schema"] != "aggregation-1" or info["teacher"] != "saturation"
            or info["original"] != sha256((DATA/"manifest.json").read_bytes()).hexdigest()
            or not 0 < len(episodes) <= 200 or info["sha256"] != sha256(file.read_bytes()).hexdigest()):
        raise ValueError("Stale dataset")
    jobs = plan(prior)
    seeds = {e["seed"] for e in original["episodes"]}
    hashes = {e["demand_sha256"] for e in original["episodes"]}
    for i, ep in enumerate(episodes):
        if (ep["id"] != i or (ep["scenario"], ep["seed"], ep["source"]) != jobs[i]
                or ep["seed"] in seeds or not 10000 <= ep["seed"] < 20000
                or ep["demand"] in hashes or ep["model"] != checkpoint(ep["source"])[1]):
            raise ValueError("Episode overlap or provenance error")
        seeds.add(ep["seed"])
        hashes.add(ep["demand"])
    with np.load(file, allow_pickle=False) as archive:
        d = dict(archive)
    ids = np.repeat(np.arange(len(episodes)), [e["count"] for e in episodes])
    if not np.array_equal(ids, d["episode"]):
        raise ValueError("Episode alignment")
    check_examples(d, len(ids))
    old = dataset("train")
    print(len(ids), "labels", int((d["y"] != d["student"]).sum()), "disagreements", flush=True)
    return tuple(torch.cat((a, torch.from_numpy(d[k]))) for a, k in zip(old, ("x", "mask", "y"))), info


def train():
    torch.set_num_threads(SETTINGS["threads"])
    torch.use_deterministic_algorithms(True)
    data, info = combined()
    dev = dataset("development")
    if any((ROOT/k).exists() for k in SOURCES):
        raise FileExistsError("A refinement directory exists")
    for run in SOURCES:
        fit(run, data, dev, info["original"], root=ROOT, interval_rows=58451,
            provenance=info["sha256"])


def inspect():
    torch.set_num_threads(1)
    scores = {}
    for group in ("development", "audit"):
        data = dataset(group)
        scores[group] = {}
        for run in SOURCES:
            for key, net in ((run, checkpoint(run)[0]), ("new-"+run, load(ROOT/run/"best.pt"))):
                result = evaluate(net, data)
                if result["invalid"]:
                    raise ValueError("Masked predictions")
                scores[group][key] = result
                print(group, key, round(result["macro_f1"], 5))
    (ROOT/"scores.json").write_text(json.dumps(scores, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("train", "inspect"))
    train() if parser.parse_args().mode == "train" else inspect()

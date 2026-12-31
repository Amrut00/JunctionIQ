"""Episode-disjoint, phase- and mask-matched descriptive diagnostics. No fitting."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

from benchmarks.expert import ROOT, SCENARIOS, plan
from junctioniq.environment.features import LOW, NAMES
from junctioniq.simulation.actuated import profile
from training.demonstrations import features, manifest, read_episode


def nearest(x: np.ndarray, keys: np.ndarray, train: np.ndarray, audit: np.ndarray):
    """Exact search in bounded blocks. Missing support gets index -1 and distance inf."""
    if np.any(train & audit):
        raise ValueError("Overlapping reference and query sets")
    index = np.full(len(x), -1)
    distance = np.full(len(x), np.inf)
    for key in np.unique(keys[audit]):
        source = np.flatnonzero(train & (keys == key))
        if not source.size:
            continue
        bank = x[source].astype(np.float64)
        norm = np.einsum("ij,ij->i", bank, bank)
        targets = np.flatnonzero(audit & (keys == key))
        for start in range(0, len(targets), 128):
            q = targets[start:start+128]
            query = x[q].astype(np.float64)
            best = (norm - 2 * (query @ bank.T)).argmin(axis=1)
            index[q] = source[best]
            distance[q] = np.sqrt(np.mean((query - bank[best])**2, axis=1))
    return index, distance


def duplicates(x: np.ndarray, keys: np.ndarray, episode: np.ndarray, y: np.ndarray) -> dict:
    # Exact float32 bytes with zero sign canonicalized. Count groups, not row pairs.
    seen = {}
    for i, row in enumerate(x + np.float32(0)):
        k = (keys[i], row.tobytes())
        if k not in seen:
            seen[k] = (episode[i], y[i])
        else:
            ep, label = seen[k]
            seen[k] = (ep if ep == episode[i] else -1, label if label == y[i] else -1)
    return dict(groups=sum(int(ep < 0) for ep, _ in seen.values()),
                conflicts=sum(int(ep < 0 and y0 < 0) for ep, y0 in seen.values()))


def compare(data: dict, rep: str, include_wait: bool = False) -> tuple[dict, np.ndarray, np.ndarray]:
    x = data[rep].copy()
    # Growth is signed. Map to a unit range before RMS distances.
    for lag in range(3 if rep == "B" else 1):
        signed = lag*95 + np.flatnonzero(LOW < 0)
        x[:, signed] = (x[:, signed] + 1) / 2
    use = data["review"] | include_wait
    train = (data["group"] == "train") & use
    audit = (data["group"] == "audit") & use
    key, y = data["key"], data["y"]
    j, dist = nearest(x, key, train, audit)
    q = np.flatnonzero(audit & (j >= 0))
    n = j[q]
    if not len(q) or (data["episode"][q] == data["episode"][n]).any():
        raise ValueError("Empty support or leakage")
    conflict = y[q] != y[n]
    switch = y[q] != 0
    binary = switch != (y[n] != 0)
    clipped = data["clip"][q] | data["clip"][n]
    extra = data["C"][:, 95:]
    timing = (extra[q, -1] != extra[n, -1])
    mode = (extra[q, -2] != extra[n, -2])
    # Current approach only. Flowing and blockage thresholds from public detectors.
    side = key[q] // 32
    flow = (extra[q, side*20+16] > 0) != (extra[n, side*20+16] > 0)
    idle = (extra[q, side*20+17] >= 15/45) != (extra[n, side*20+17] >= 15/45)
    elapsed = data["elapsed"]
    elapsed_gap = elapsed[q] != elapsed[n]
    budget = data["budget"]
    comparable = (budget[q] > 0) & (budget[n] > 0)
    crosses_budget = comparable & ((elapsed[q] >= budget[q]) != (elapsed[n] >= budget[n]))

    def stats(take):
        bad = take & conflict
        return dict(pairs=int(take.sum()), agree=int((take & ~conflict).sum()),
                    binary=int((take & binary).sum()), destination=int((bad & ~binary).sum()),
                    switches=int((take & switch).sum()), switch_correct=int((take & switch & ~conflict).sum()),
                    clipped_pairs=int((take & clipped).sum()), clipped_conflict=int((bad & clipped).sum()),
                    clock_conflict=int((bad & timing).sum()), mode_conflict=int((bad & mode).sum()),
                    flow_idle_conflict=int((bad & (flow | idle)).sum()),
                    elapsed_conflict=int((bad & elapsed_gap).sum()),
                    budget_conflict=int((bad & crosses_budget).sum()),
                    review_conflict=int((bad & (data["review"][q] != data["review"][n])).sum()))

    result = dict(queries=int(audit.sum()), coverage=len(q),
                  distance=np.percentile(dist[q], [0, 10, 50, 90, 100]).tolist(),
                  exact=duplicates(data[rep][use], key[use], data["episode"][use], y[use]),
                  all=stats(dist[q] <= 1))
    for threshold in (.05, .10, .15):
        result[str(threshold)] = stats(dist[q] <= threshold)
    return result, dist[q], conflict


def analyze(root: Path) -> dict:
    meta = manifest(root)
    rows = defaultdict(list)
    scenarios = {name: Counter() for name in SCENARIOS}
    groups = defaultdict(Counter)
    counts, clipped = Counter(), Counter()
    runs = []
    expected = plan()
    if len(meta["episodes"]) > len(expected):
        raise ValueError("Episode budget exceeded")
    for i, ep in enumerate(meta["episodes"]):
        name, seed, group = expected[i]
        if (ep["scenario"], ep["seed"], ep["group"]) != expected[i]:
            raise ValueError("Unexpected allocation")
        _, routes = profile(name, seed, 900)
        if sha256(ET.tostring(routes)).hexdigest() != ep["demand_sha256"]:
            raise ValueError("Demand mismatch")
        d = read_episode(root, ep)
        idx = d["primary"]
        select = np.flatnonzero(d["voluntary"] | (d["label"] == "scheduled_wait"))
        for rep in "ABC":
            rows[rep].append(features(d, select, rep))
        rows["y"].append(d["request"][select])
        rows["group"].append(np.full(len(select), group))
        rows["episode"].append(np.full(len(select), i))
        rows["key"].append(32*d["base"][select, 84:88].argmax(1) + d["mask"][select] @ (2**np.arange(5)))
        rows["review"].append(d["review"][select])
        rows["elapsed"].append(d["elapsed"][select])
        rows["budget"].append(d["budget"][select])
        rows["clip"].append(d["clipped"][select].any(1))
        for length, col in zip(d["clipped"][idx].sum(0), NAMES):
            if length:
                clipped[col] += int(length)
        for is_hold, run in groupby(d["label"] == "hold"):
            if is_hold:
                runs.append(len(list(run)))
        for bucket in (scenarios[name], groups[group], counts):
            bucket.update(ep["counts"])
            bucket.update(dict(zip(["H", "N", "E", "S", "W"],
                                   np.bincount(d["request"][idx], minlength=5).tolist())))
            bucket.update(episodes=1, optional=int(d["optional"].sum()),
                          mandatory=int(d["mandatory"].sum()), recovery=int(d["recovery"][idx].sum()),
                          congested=int(d["congested"][idx].sum()),
                          clipped=int(d["clipped"][idx].any(1).sum()),
                          one_legal=int(((d["mask"].sum(1) == 1) & (d["label"] != "locked")).sum()),
                          between=sum(bool(v[3]) for v in ep["between"]),
                          interventions=int((d["override"] != "").sum()),
                          fairness=ep["counters"].get("fairness", 0), safety=ep["counters"].get("safety", 0),
                          violations=sum(h["avoidable"]+h["unavoidable"] for h in ep["service"].values()),
                          calls=ep["counters"].get("calls", 0), matched=int(ep["matched"]),
                          collisions=ep["collisions"], teleports=ep["teleports"],
                          uncleared=ep["uncleared"], unaccounted=ep["unaccounted"])
        valid = d["valid"]
        if (not np.array_equal(d["extra"][valid, -2], d["congested"][valid])
                or not np.array_equal(d["review"][valid], (d["extra"][valid, -2] == 1)
                                      | (d["extra"][valid, -1] == 0))):
            raise ValueError("Review reconstruction mismatch")
    data = {key: np.concatenate(value) for key, value in rows.items()}
    result = dict(seconds=meta["seconds"], peak_rss=meta["peak_rss"],
                  bytes=sum(ep["size"] for ep in meta["episodes"]), scenarios=scenarios,
                  groups=groups, counts=counts, clipped=clipped, runs=len(runs),
                  repeat=sum(r-1 for r in runs), lengths=np.percentile(runs, [50, 90, 100]).tolist())
    distances, errors = {}, {}
    for rep in "ABC":
        result[rep], distances[rep], errors[rep] = compare(data, rep)
    common = np.maximum.reduce(list(distances.values())) <= .10
    result["common"] = dict(pairs=int(common.sum()), **{
        rep: int((common & ~errors[rep]).sum()) for rep in "ABC"})
    result["with_wait"] = compare(data, "A", True)[0]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    report = analyze(args.root)
    (args.root/"audit.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(report["counts"])

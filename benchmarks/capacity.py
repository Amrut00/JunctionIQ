"""Saturated movement experiment, separate from development and evaluation demand."""

from collections import Counter
import json
from pathlib import Path
from statistics import mean

from junctioniq.simulation import four_way as scene
from junctioniq.simulation.runner import Runner

CYCLE = 104
WARMUP = 2
CYCLES = 8
SEEDS = (71, 83, 97)


def calibrate(seed):
    # Equal movement shares deliberately load all three dedicated lanes.
    cfg = dict(scene.settings(), rate_per_hour=1500, seed=seed,
               turns=dict.fromkeys(scene.TURNS, 1 / 3), duration=11 * CYCLE)
    routes = scene.demand(cfg)
    lane = {v.get("id"): int(v.get("departLane")) for v in routes}
    results = []
    with Runner(seed, routes=routes) as sim:
        sim.step(round(WARMUP * CYCLE / sim.dt))
        for cycle in range(CYCLES):
            for side in scene.SIDES:
                m = sim.metrics
                before = m.crossed.copy()
                start = m.full[side].lane_queues
                pending = sum(m.origin[v] == side for v in m.pending)
                sim.step(round(20 / sim.dt))
                end = m.full[side].lane_queues
                at_green = Counter(lane[v] for v in m.crossed - before if m.origin[v] == side)
                remaining = m.full[side].lane_counts
                sim.step(round(6 / sim.dt))
                exits = Counter(lane[v] for v in m.crossed - before if m.origin[v] == side)
                results.append(dict(seed=seed, cycle=cycle, side=side, pending=pending,
                                    start=start, end=end, remaining=remaining,
                                    green_exits=[at_green[i] for i in range(3)],
                                    exits=[exits[i] for i in range(3)]))
        if m.collisions or m.teleports:
            raise RuntimeError(m.summary())
    return results


if __name__ == "__main__":
    rows = [row for seed in SEEDS for row in calibrate(seed)]
    path = Path("outputs/capacity.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(rows), encoding="utf-8")
    for side in (*scene.SIDES, "all"):
        group = [r for r in rows if side in ("all", r["side"])]
        print(side, "veh/h", round(mean(sum(r["exits"]) for r in group) * 3600 / CYCLE, 2))
        for i, turn in enumerate(scene.TURNS):
            queued = [r for r in group if r["start"][i] and r["end"][i]]
            avg = mean(r["exits"][i] for r in queued)
            print(turn, len(queued), "of", len(group), "queued; exits", round(avg, 3),
                  "veh/h", round(avg * 3600 / CYCLE, 2),
                  "green only", round(mean(r["green_exits"][i] for r in queued), 3),
                  "empty at green end", sum(r["remaining"][i] == 0 for r in group))
    for cycle in range(CYCLES):
        group = [r for r in rows if r["cycle"] == cycle]
        print(cycle + WARMUP + 1, "queue", round(mean(sum(r["start"]) for r in group), 2),
              "pending", round(mean(r["pending"] for r in group), 2))

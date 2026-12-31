"""Interleaved CPU proposal timing with identical recorded inputs, no optimizer."""
import json
from time import perf_counter_ns

import numpy as np
import torch

from benchmarks.refinement import model
from benchmarks.refinement_panel import MODELS, REFINED, ROOT
from training.imitation import dataset
from training.student import StudentPolicy


def measure():
    torch.set_num_threads(1)
    x, mask, _ = dataset("development")
    keys = MODELS+REFINED
    students = [StudentPolicy(model(k)[0]) for k in keys]
    result = np.empty((1056, len(keys)))
    for step, i in enumerate(np.linspace(0, len(x)-1, len(result), dtype=int)):
        state, legal = x[i].numpy(), mask[i].numpy()
        for offset in range(len(keys)):
            col = (offset+step) % len(keys)
            policy = students[col]
            policy.vector, policy.review = state, True
            start = perf_counter_ns()
            action, mode = policy.propose(legal)
            result[step, col] = (perf_counter_ns()-start)/1000
            if mode != "review" or not legal[action]:
                raise RuntimeError("Unexpected selection")
    summary = {}
    for k, samples in zip(keys, result[32:].T):
        summary[k] = dict(mean_us=float(samples.mean()), median_us=float(np.median(samples)),
                          p95_us=float(np.percentile(samples, 95)))
    (ROOT/"latency.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    for name, record in measure().items():
        print(name, *(round(v, 2) for v in record.values()))

"""Six CPU behavioral cloning runs. No simulator, reward or replay updates."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from training.demonstrations import Demonstrations, manifest, VERSION

DATA = Path("outputs/expert443")
ROOT = Path("outputs/imitation444")
RUNS = tuple(f"{v}-{seed}" for v in "ABC" for seed in (42, 123))
SETTINGS = dict(hidden=[256, 256, 128], lr=.0003, batch=128, epochs=30, patience=5,
                clip=10, destination_weight=1., optimizer="Adam", criterion="development macro F1",
                schema=VERSION, weighting="inverse square root", threads=1)


class Student(nn.Module):
    def __init__(self, variant: str):
        super().__init__()
        if variant not in ("A", "B", "C"):
            raise ValueError(variant)
        self.variant = variant
        self.width = 177 if variant == "C" else 95
        self.body = nn.Sequential(nn.Linear(self.width, 256), nn.ReLU(), nn.Linear(256, 256),
                                  nn.ReLU(), nn.Linear(256, 128), nn.ReLU())
        self.action = nn.Linear(128, 5 if variant == "A" else 2)
        self.destination = None if variant == "A" else nn.Linear(128, 4)

    def forward(self, x, mask):
        z = self.body(x)
        can_switch = mask[:, 1:].any(1)
        allowed = mask if self.destination is None else torch.stack((mask[:, 0], can_switch), 1)
        logits = self.action(z).masked_fill(~allowed, -torch.inf)
        destinations = logits[:, 1:] if self.destination is None else self.destination(z).masked_fill(
            ~mask[:, 1:], -torch.inf)
        return logits, destinations


def predictions(outputs):
    logits, destinations = outputs
    dest = destinations.argmax(1) + 1
    action = logits.argmax(1)
    if logits.shape[1] == 2:
        action = action * dest
    return action, dest


def weights(y):
    counts = torch.bincount(y, minlength=5).float()
    if (counts == 0).any():
        raise ValueError("Missing training class")
    return counts.rsqrt(), torch.stack((counts[0], counts[1:].sum())).rsqrt(), counts[1:].rsqrt()


def objective(outputs, y, weight):
    logits, destinations = outputs
    if logits.shape[1] == 5:
        return F.cross_entropy(logits, y, weight=weight[0])
    switch = y != 0
    loss = F.cross_entropy(logits, switch.long(), weight=weight[1])
    if switch.any():
        loss = loss + SETTINGS["destination_weight"] * F.cross_entropy(
            destinations[switch], y[switch]-1, weight=weight[2])
    return loss


def score(y, predicted, dest, mask) -> dict:
    truth, action = np.asarray(y), np.asarray(predicted)
    cm = np.bincount(5*truth + action, minlength=25).reshape(5, 5)
    n, p = cm.sum(1), cm.sum(0)
    precision = cm.diagonal()/np.maximum(1, p)
    recall = cm.diagonal()/np.maximum(1, n)
    f1 = 2*cm.diagonal()/np.maximum(1, p+n)
    tp = int(cm[1:, 1:].sum())
    actual, proposed = int(n[1:].sum()), int(p[1:].sum())
    direct = np.bincount(truth[truth == np.asarray(dest)], minlength=5)
    return dict(count=len(y), accuracy=cm.trace()/len(y), balanced=recall.mean(),
                precision=precision.mean(), recall=recall.mean(), macro_f1=f1.mean(),
                hold_precision=precision[0], hold_recall=recall[0],
                switch_precision=tp/max(1, proposed), switch_recall=tp/max(1, actual),
                switch_f1=2*tp/max(1, actual+proposed),
                destination=direct[1:].sum()/max(1, actual),
                correct_switch=cm.diagonal()[1:].sum()/max(1, actual),
                direction=(direct[1:]/np.maximum(1, n[1:])).tolist(),
                end_direction=recall[1:].tolist(), predicted=p.tolist(), matrix=cm.tolist(),
                invalid=int((~np.asarray(mask)[np.arange(len(y)), action]).sum()))


def dataset(group: str):
    ds = Demonstrations(DATA, group, "C")
    if (len(ds) != {"train": 58451, "development": 7416, "audit": 7335}[group]
            or ds.x.shape[1] != 177):
        raise ValueError("Unexpected dataset")
    return tuple(torch.from_numpy(a) for a in (ds.x, ds.mask, ds.y))


def load(path: Path) -> Student:
    saved = torch.load(path, map_location="cpu", weights_only=True)
    if saved["config"]["schema"] != VERSION:
        raise ValueError("Unknown input schema")
    model = Student(saved["config"]["variant"])
    model.load_state_dict(saved["state"])
    return model.eval()


def save(path: Path, model: Student, config: dict, epoch: int):
    tmp = path.with_suffix(".tmp")
    torch.save(dict(config=config, epoch=epoch, state=model.state_dict()), tmp)
    tmp.replace(path)


@torch.inference_mode()
def evaluate(model, data):
    x, mask, y = data
    pred, dest = predictions(model(x[:, :model.width], mask))
    return score(y, pred, dest, mask)


def fit(run: str, train, dev, digest: str, *, root=ROOT, interval_rows=None, provenance=None):
    directory = root/run
    directory.mkdir()
    start = perf_counter()
    variant, seed = run.split("-")
    torch.manual_seed(int(seed))
    rng = torch.Generator().manual_seed(int(seed))
    model = Student(variant)
    opt = torch.optim.Adam(model.parameters(), lr=SETTINGS["lr"])
    x, mask, y = train
    weight = weights(y)
    config = dict(**SETTINGS, variant=variant, seed=int(seed), manifest=digest,
                  width=model.width, parameters=sum(p.numel() for p in model.parameters()),
                  weights=[w.tolist() for w in weight], torch=str(torch.__version__))
    if interval_rows is not None:
        if not 0 < interval_rows <= len(y):
            raise ValueError("Invalid number of samples per validation interval")
        config.update(interval_rows=interval_rows, provenance=provenance)
    remaining = torch.empty(0, dtype=torch.long)
    (directory/"config.json").write_text(json.dumps(config, indent=2))
    best, selected = -1., 0
    with (directory/"epochs.jsonl").open("w") as log:
        for epoch in range(1, SETTINGS["epochs"]+1):
            total = 0.
            model.train()
            size = interval_rows or len(y)
            if len(remaining) < size:
                order = torch.randperm(len(y), generator=rng)
                remaining = torch.cat((remaining, order))
            draw, remaining = remaining[:size], remaining[size:]
            for idx in draw.split(SETTINGS["batch"]):
                opt.zero_grad(set_to_none=True)
                loss = objective(model(x[idx, :model.width], mask[idx]), y[idx], weight)
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), SETTINGS["clip"], error_if_nonfinite=True)
                opt.step()
                total += loss.item()*len(idx)
            model.eval()
            result = evaluate(model, dev)
            row = dict(epoch=epoch, loss=total/size, train=evaluate(model, train),
                       development=result, seconds=perf_counter()-start)
            print(json.dumps(row, allow_nan=False), file=log, flush=True)
            if result["macro_f1"] > best:
                best, selected = result["macro_f1"], epoch
                save(directory/"best.pt", model, config, epoch)
            if epoch-selected >= SETTINGS["patience"]:
                break
    save(directory/"final.pt", model, config, epoch)
    summary = dict(run=run, seconds=perf_counter()-start, epochs=epoch, selected=selected,
                   macro_f1=best, bytes=(directory/"best.pt").stat().st_size)
    (directory/"summary.json").write_text(json.dumps(summary))
    print(summary, flush=True)


def train_all():
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    train, dev = dataset("train"), dataset("development")
    dataset("audit")  # Integrity and size only, never passed to fit.
    digest = sha256((DATA/"manifest.json").read_bytes()).hexdigest()
    ROOT.mkdir(exist_ok=False)
    for run in RUNS:
        fit(run, train, dev, digest)


def inspect():
    torch.set_num_threads(1)
    episodes = manifest(DATA)["episodes"]
    output = {}
    for group in ("development", "audit"):
        x, mask, y = dataset(group)
        scenarios = np.concatenate([np.repeat(ep["scenario"], ep["counts"].get("hold", 0)
                                    + ep["counts"].get("switch", 0))
                                    for ep in episodes if ep["group"] == group])
        output[group] = {}
        for run in ("hold", "first_rival", *RUNS):
            if run in RUNS:
                model = load(ROOT/run/"best.pt")
                with torch.inference_mode():
                    pred, dest = predictions(model(x[:, :model.width], mask))
            else:
                dest = mask[:, 1:].long().argmax(1)+1
                pred = torch.zeros_like(y) if run == "hold" else dest
            result = score(y, pred, dest, mask)
            print(group, run, round(result["macro_f1"], 5), result["invalid"])
            result["scenarios"] = {}
            for name in np.unique(scenarios):
                i = scenarios == name
                result["scenarios"][str(name)] = score(y[i], pred[i], dest[i], mask[i])
            output[group][run] = result
    (ROOT/"classification.json").write_text(json.dumps(output, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("train", "inspect"))
    args = parser.parse_args()
    train_all() if args.mode == "train" else inspect()

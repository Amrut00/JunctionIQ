"""Independent, demand-matched lockstep simulations and local result validation."""
from contextlib import ExitStack
import csv
import gzip
import json
from hashlib import sha256
from math import isfinite
from pathlib import Path
import xml.etree.ElementTree as ET

from junctioniq.simulation.comparison import KEYS, Trace, comparison
from junctioniq.common.observations import DIRECTIONS
from junctioniq.controllers.registry import REGISTRY
from junctioniq.simulation.profiles import PROFILES, profile
from junctioniq.simulation.runner import Runner
from . import qualified
from .diagnostics import Decisions, fleet
from .session import encode

SIDES = ("total", *DIRECTIONS)
RESULTS = Path(__file__).resolve().parents[2] / "outputs/adaptive/metrics.csv"


STUDY = RESULTS.parents[1] / "saturation/primary_metrics.csv"


class Pair:
    """One dedicated thread owns both connections and handles one request at a time."""
    def __init__(self):
        self.stack = ExitStack()
        self.arms = []
        self.seq = 0

    def close(self):
        self.stack.close()
        self.arms.clear()

    def start(self, scenario, seed, duration, a, b):
        if a == b or a not in qualified.CONTROLLERS or b not in qualified.CONTROLLERS or scenario not in PROFILES:
            raise ValueError("Choose two distinct controllers and a known scenario")
        if qualified.KEY in (a, b):
            qualified.weights()
        cfg, routes = profile(scenario, seed, duration)
        xml = ET.tostring(routes)
        self.digest = sha256(xml).hexdigest()
        self.duration = duration
        for key in (a, b):
            r = self.stack.enter_context(Runner(scenario=cfg, routes=ET.fromstring(xml),
                mode="visual", analytics=True, controller_factory=qualified.CONTROLLERS[key].factory,
                timing=qualified.CONTROLLERS[key].timing))
            if sha256(ET.tostring(r.routes)).hexdigest() != self.digest:
                raise RuntimeError("Demand mismatch")
            self.arms.append((key, r, Trace(r), Decisions()))
        return self.snapshot()

    def snapshot(self):
        result = []
        for key, r, trace, decisions in self.arms:
            if self.seq:
                qualified.advance(r)
                trace.sample(r)
            if r.time != self.seq*.5:
                raise RuntimeError("Comparison clocks diverged")
            decisions.sample(r)
            event = decisions.rows[-1] if decisions.rows else {}
            metrics = {}
            for s in SIDES:
                row = trace.row(r, s)
                row["transition_s"] = row["yellow_s"] + row["clearance_s"]
                row["queue"] = sum(v.queue for k, v in r.metrics.full.items() if s in ("total", k))
                metrics[s] = row
            result.append(dict(controller=key, time_s=r.time, vehicles=fleet(r),
                               signal=r.visual["signal"], remaining_s=r.visual["remaining_s"],
                               decision=dict(time_s=event.get("time_s"), applied=event.get("applied"),
                                   policy=event.get("policy") if key == qualified.KEY else None,
                                   requested=event.get("requested"), override=event.get("override"),
                                   text=event.get("policy", {}).get("explanation", ""),
                                   execution=event.get("explanation", "Awaiting first evaluation")),
                               metrics=metrics))
        packet = dict(seq=self.seq, time_s=self.seq*.5, arms=result, hash=self.digest,
                      finished=self.seq*.5 >= self.duration)
        if not self.seq:
            packet.update(geometry=self.arms[0][1].geometry)
        self.seq += 1
        return encode(packet)


def results(path=None):
    """Validate either the original four-arm matrix or the expanded study."""
    if path is None and not STUDY.exists() and not RESULTS.exists():
        with gzip.open(Path(__file__).with_name("development.json.gz"), "rt", encoding="utf8") as f:
            return json.load(f)
    if path is None:
        path = STUDY if STUDY.exists() else RESULTS
    labels = tuple(k for k in REGISTRY if path == STUDY or k != "saturation")
    rows, seen = [], set()
    expect = {(n, seed): sha256(ET.tostring(profile(n, seed, 900)[1])).hexdigest()
              for n in PROFILES for seed in (42, 123)}
    required = set(KEYS) | set("""
        scheduled crossed pending missed observed_red_s deadlines mean_inclusive_s mean_queue
        peak_queue mean_wait_s p95_wait_s max_wait_s throughput_vph pending_vehicle_s transition_s
        fairness_overrides max_demand_red_s collisions teleports uncleared unaccounted safety_overrides
        green_s
    """.split())
    with path.open(encoding="utf8", newline="") as file:
        reader = csv.DictReader(file)
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Incomplete columns")
        for row in reader:
            arm = row["controller"]
            if arm not in labels:
                continue
            key = row["scenario"], int(row["seed"])
            identity = (*key, arm, row["side"])
            if (identity in seen or row["side"] not in SIDES
                    or row["demand_sha256"] != expect[key]):
                raise ValueError("Invalid matched results")
            seen.add(identity)
            for k in row.keys() - set(KEYS) - {"controller_name", "controller_badges"}:
                if row[k] == "":
                    row[k] = None
                else:
                    row[k] = float(row[k])
                    if not isfinite(row[k]) or row[k] < 0:
                        raise ValueError("Invalid metric")
            if row["side"] == "total" and row["green_s"] + row["transition_s"] != 900:
                raise ValueError("Wrong duration")
            if row["side"] == "total" and row["crossed"] > row["scheduled"]:
                raise ValueError("Inconsistent crossings")
            for k in ("scheduled", "crossed", "pending", "missed", "observed_red_s", "deadlines"):
                if row[k] is None:
                    raise ValueError("Missing metric")
            rows.append(row)
    if len(seen) != len(expect)*len(labels)*len(SIDES):
        raise ValueError("Incomplete matrix")
    return dict(seeds=[42, 123], duration=900, rows=list(comparison(rows, labels)))

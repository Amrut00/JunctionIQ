"""Synthetic piecewise Poisson demand. Times are simulation seconds."""

from copy import deepcopy
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random

from junctioniq.common.observations import DIRECTIONS

ELIGIBLE = ("car", "motorcycle", "auto")
ROOT = Path(__file__).resolve().parents[2] / "scenarios" / "four_way"
TURNS = ("left", "straight", "right")
TYPES = ("car", "motorcycle", "bus", "truck")


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    rate: float


def presets():
    return json.loads((ROOT / "presets.json").read_text())


def load(scenario="balanced", **overrides) -> dict:
    """A custom dict or Path extends balanced defaults. Overrides replace fields."""
    base = json.loads((ROOT / "balanced.json").read_text())
    preset = isinstance(scenario, str)
    if preset:
        available = presets()
        if scenario not in available:
            raise ValueError(f"Unknown scenario {scenario}")
        scenario = dict(available[scenario], name=scenario)
    elif isinstance(scenario, Path):
        scenario = json.loads(scenario.read_text(encoding="utf-8"))
    if not isinstance(scenario, dict):
        raise ValueError("Expected a preset name or JSON object")
    cfg = deepcopy(base | scenario | overrides)
    if cfg.get("network") == "extended":
        if "all_red" not in scenario and "all_red" not in overrides:
            cfg["all_red"] = 6
        if "turns" not in scenario and "turns" not in overrides:
            cfg["turns"] = dict(left=.2, straight=.55, right=.2, uturn=.05)
        if "mix" not in overrides and ("mix" not in scenario or preset):
            cfg["mix"] = dict(car=.45, motorcycle=.30, auto=.10, bus=.05, truck=.10)
            if preset and cfg["name"] == "mixed_traffic":
                cfg["mix"] = dict(car=.25, motorcycle=.40, auto=.10, bus=.10, truck=.15)
    if preset:
        side = cfg.get("dominant", "north")
        if "dominant" in cfg and side not in DIRECTIONS:
            raise ValueError("Invalid dominant direction")
        if "dominant" in scenario.get("rates", {}):
            if not isinstance(overrides.get("rates", {}), dict):
                raise ValueError("Expected directional rates")
            cfg["rates"] = {side: scenario["rates"]["dominant"]} | overrides.get("rates", {})
        if "segments" in scenario and "segments" not in overrides:
            if not number(cfg["duration"]):
                raise ValueError("Invalid duration")
            cfg["segments"] = [dict(e, side=side, end=min(e["end"], cfg["duration"]))
                               for e in scenario["segments"] if e["start"] < cfg["duration"]]
    validate(cfg)
    return cfg


def number(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def validate(cfg: dict):
    allowed = {"network", "eligible", "name", "seed", "duration", "green", "yellow", "all_red", "rate_per_hour",
               "mix", "turns", "rates", "turns_by_side", "dominant", "segments", "multiplier"}
    if set(cfg) - allowed or not isinstance(cfg.get("name"), str) or not cfg["name"].strip():
        raise ValueError("Unknown field or invalid scenario name")
    if type(cfg.get("seed")) is not int or not 0 <= cfg["seed"] < 2**31:
        raise ValueError("Invalid SUMO seed")
    for key in ("green", "yellow", "all_red"):
        if type(cfg.get(key)) is not int or cfg[key] <= 0:
            raise ValueError(f"Invalid {key}")
    duration = cfg.get("duration")
    if not number(duration) or not duration or duration % 0.5:
        raise ValueError("Duration must be a positive multiple of 0.5 s")
    if cfg.get("dominant", "north") not in DIRECTIONS:
        raise ValueError("Unknown dominant approach")
    for key in ("rates", "turns_by_side"):
        mapping = cfg.get(key, {})
        if not isinstance(mapping, dict) or set(mapping) - set(DIRECTIONS):
            raise ValueError(f"Unknown direction in {key}")
    def check_weights(weights, names):
        if (not isinstance(weights, dict) or set(weights) != set(names)
                or not all(number(x) and x <= 1 for x in weights.values())
                or not math.isclose(sum(weights.values()), 1)):
            raise ValueError("Invalid probabilities")

    extended = cfg.get("network", "legacy") == "extended"
    eligible = cfg.get("eligible", ELIGIBLE if extended else ())
    if (cfg.get("network", "legacy") not in ("extended", "legacy")
            or not isinstance(eligible, (list, tuple)) or any(k not in ELIGIBLE for k in eligible)
            or (eligible and not extended)):
        raise ValueError("Invalid network or U-turn eligibility")
    check_weights(cfg.get("mix"), (*TYPES, "auto") if extended else TYPES)
    for side in DIRECTIONS:
        weights = cfg.get("turns_by_side", {}).get(side, cfg.get("turns"))
        check_weights(weights, (*TURNS, "uturn") if extended else TURNS)
        u = weights.get("uturn", 0)
        permitted = sum(cfg["mix"][k] for k in set(eligible))
        if (u > 0 and not permitted) or (u == 1 and permitted < 1 - 1e-9):
            raise ValueError("No valid conditional movement distribution")
    check_weights(cfg.get("turns"), (*TURNS, "uturn") if extended else TURNS)
    multiplier = cfg.get("multiplier", 1)
    if not number(multiplier) or not isinstance(cfg.get("segments", []), list):
        raise ValueError("Invalid multiplier or segments")
    rates = [cfg.get("rate_per_hour"), *cfg.get("rates", {}).values()]
    occupied = {s: [] for s in DIRECTIONS}
    for event in cfg.get("segments", []):
        if not isinstance(event, dict) or set(event) != {"side", "start", "end", "rate"}:
            raise ValueError("Each segment requires side, start, end and rate")
        side, a, b = event["side"], event["start"], event["end"]
        if (side not in DIRECTIONS or not number(a) or not number(b)
                or a >= b or b > duration or a % 0.5 or b % 0.5):
            raise ValueError("Invalid demand interval")
        if any(a < end and start < b for start, end in occupied[side]):
            raise ValueError("Overlapping demand intervals")
        occupied[side].append((a, b))
        rates.append(event["rate"])
    if any(not number(x) or not number(x * multiplier) for x in rates):
        raise ValueError("Rates must be finite and nonnegative")


def periods(cfg, side) -> list[Segment]:
    base = cfg.get("rates", {}).get(side, cfg["rate_per_hour"])
    scale = cfg.get("multiplier", 1)
    cursor = 0
    result = []
    for event in sorted(cfg.get("segments", []), key=lambda e: e["start"]):
        if event["side"] != side:
            continue
        if cursor < event["start"]:
            result.append(Segment(cursor, event["start"], base * scale))
        result.append(Segment(event["start"], event["end"], event["rate"] * scale))
        cursor = event["end"]
    if cursor < cfg["duration"]:
        result.append(Segment(cursor, cfg["duration"], base * scale))
    return result


def draw(cfg, side, rng, depart, name):
    turns = cfg.get("turns_by_side", {}).get(side, cfg["turns"])
    if cfg.get("network") == "extended":
        kinds = (*TYPES, "auto")
        kind = rng.choices(kinds, [cfg["mix"][k] for k in kinds])[0]
        options = (*TURNS, "uturn") if kind in cfg.get("eligible", ELIGIBLE) else TURNS
        turn = rng.choices(options, [turns[k] for k in options])[0]
        lane = 2 if turn == "uturn" else TURNS.index(turn)
    else:
        lane = rng.choices(range(3), [turns[k] for k in TURNS])[0]
        kind = rng.choices(TYPES, [cfg["mix"][k] for k in TYPES])[0]
        turn = TURNS[lane]
    return side, lane, kind, math.floor(depart * 2) / 2, name, turn


def arrivals(cfg):
    """Preserve legacy draws for unmodified 900 s, 300 vph approaches."""
    validate(cfg)
    legacy = random.Random(cfg["seed"])
    offset = 0
    for side in DIRECTIONS:
        sections = periods(cfg, side)
        original = sections == [Segment(0, cfg["duration"], 300)] and cfg["duration"] <= 900
        if cfg["duration"] <= 900:
            # Always advance the reference stream by this side's original draws,
            # regardless of any changes on this or earlier approaches.
            t = 0.0
            while (t := t + legacy.expovariate(300 / 3600)) < 900:
                item = draw(cfg, side, legacy, t, f"{side}_{offset:05d}")
                if original and t < cfg["duration"]:
                    yield item
                offset += 1
        if original:
            continue
        rng = random.Random(f"{cfg['seed']}:{side}")
        index = 0
        for section in sections:
            if not section.rate:
                continue
            t = section.start
            while (t := t + rng.expovariate(section.rate / 3600)) < section.end:
                item = draw(cfg, side, rng, t, f"{side}_{index:05d}")
                yield item
                index += 1

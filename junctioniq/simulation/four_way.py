"""Build, replay or view the balanced intersection from the repository root."""

import argparse
import json
import math
import os
import random
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.check_environment import HOME, ROOT

SCENE = ROOT / "scenarios" / "four_way"
GENERATED = SCENE / "generated"
CONFIG = SCENE / "four_way.sumocfg"
SIDES = ("north", "east", "south", "west")
TURNS = ("left", "straight", "right")
TYPES = ("car", "motorcycle", "bus", "truck")
ENV = dict(os.environ, SUMO_HOME=str(HOME))


def binary(name: str) -> Path:
    return HOME / "bin" / f"{name}.exe"


def settings() -> dict:
    return json.loads((SCENE / "balanced.json").read_text())


def validate(cfg: dict) -> None:
    def positive(x):
        return type(x) in (int, float) and math.isfinite(x) and x > 0

    if cfg.get("name") != "balanced" or not positive(cfg.get("rate_per_hour")):
        raise ValueError("Expected balanced demand with a positive hourly rate")
    if type(cfg.get("seed")) is not int or not 0 <= cfg["seed"] < 2**31:
        raise ValueError("Invalid SUMO seed")
    for key in ("duration", "green", "yellow", "all_red"):
        if type(cfg.get(key)) is not int or cfg[key] <= 0:
            raise ValueError(f"Expected positive whole seconds for {key}")
    for key, names in (("turns", TURNS), ("mix", TYPES)):
        weights = cfg.get(key)
        if (not isinstance(weights, dict) or set(weights) != set(names)
                or not all(type(x) in (int, float) and 0 <= x <= 1 for x in weights.values())
                or not math.isclose(sum(weights.values()), 1)):
            raise ValueError(f"Invalid probabilities for {key}")


def write_xml(root: ET.Element, path: Path) -> None:
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def links(net: ET.Element) -> dict:
    mapping = {(c.get("from"), c.get("fromLane")): int(c.attrib["linkIndex"])
               for c in net.findall("connection") if c.get("tl") == "center"}
    expected = {(s + "_in", str(i)) for s in SIDES for i in range(3)}
    if set(mapping) != expected or set(mapping.values()) != set(range(12)):
        raise ValueError("Expected 12 distinct controlled lanes")
    return mapping


def build_network(cfg: dict, output: Path) -> None:
    validate(cfg)
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [binary("netconvert"), "-n", "cross.nod.xml", "-e", "cross.edg.xml",
           "-x", "cross.con.xml", "--no-turnarounds", "--lefthand",
           "--junctions.internal-link-detail", "16", "--junctions.corner-detail", "10"]
    with TemporaryDirectory() as tmp:
        net = Path(tmp) / "cross.net.xml"
        tls = Path(tmp) / "program.tll.xml"
        def convert(extra):
            subprocess.run([*cmd, *extra, "-o", net], cwd=SCENE / "network",
                           check=True, env=ENV, timeout=30)
            return links(ET.parse(net).getroot())

        mapping = convert([])
        root = ET.Element("tlLogics")
        logic = ET.SubElement(root, "tlLogic", id="center", type="static",
                              programID="0", offset="0")
        for side in SIDES:
            for key, indication in (("green", "G"), ("yellow", "y"), ("all_red", "r")):
                state = ["r"] * len(mapping)
                for (edge, lane), index in mapping.items():
                    if edge == side + "_in":
                        state[index] = indication
                ET.SubElement(logic, "phase", duration=str(cfg[key]), state="".join(state))
        write_xml(root, tls)
        if convert(["-i", tls]) != mapping:
            raise ValueError("netconvert changed the signal link order")
        output.write_bytes(net.read_bytes())


def vehicle(side: str, lane: int, kind: str, depart: float, name: str) -> ET.Element:
    destination = SIDES[(SIDES.index(side) + lane + 1) % 4]
    item = ET.Element("vehicle", id=name, type=kind, depart=f"{depart:.1f}",
                      departLane=str(lane))
    ET.SubElement(item, "route", edges=f"{side}_in {destination}_out")
    return item


def demand(cfg: dict) -> ET.Element:
    validate(cfg)
    rng = random.Random(cfg["seed"])
    vehicles = []
    for side in SIDES:
        t = 0.0
        while True:
            t += rng.expovariate(cfg["rate_per_hour"] / 3600)
            if t >= cfg["duration"]:
                break
            lane = rng.choices(range(3), [cfg["turns"][k] for k in TURNS])[0]
            kind = rng.choices(TYPES, [cfg["mix"][k] for k in TYPES])[0]
            vehicles.append(vehicle(side, lane, kind, math.floor(t * 2) / 2,
                                    f"{side}_{len(vehicles):05d}"))
    root = ET.Element("routes")
    root.extend(sorted(vehicles, key=lambda v: float(v.get("depart"))))
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "run", "gui"))
    cfg = settings()
    parser.add_argument("--seed", type=int, default=cfg["seed"])
    args = parser.parse_args()
    cfg["seed"] = args.seed
    routes = demand(cfg)
    build_network(cfg, GENERATED / "cross.net.xml")
    write_xml(routes, GENERATED / "balanced.rou.xml")
    print(f"Scheduled {len(routes)} vehicles, seed {args.seed}", flush=True)
    if args.action != "build":
        exe = binary("sumo-gui" if args.action == "gui" else "sumo")
        subprocess.run([exe, "-c", CONFIG, "--seed", str(args.seed), "--start"],
                       env=ENV, check=True, timeout=120 if args.action == "run" else None)


if __name__ == "__main__":
    main()

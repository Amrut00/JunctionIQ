"""Build, replay or view the balanced intersection from the repository root."""

import argparse
import json
import os
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

from .demand import TURNS, TYPES, arrivals, validate
from scripts.check_environment import HOME, ROOT

SCENE = ROOT / "scenarios" / "four_way"
GENERATED = SCENE / "generated"
CONFIG = SCENE / "four_way.sumocfg"
SIDES = ("north", "east", "south", "west")
ENV = dict(os.environ, SUMO_HOME=str(HOME))


def binary(name: str) -> Path:
    return HOME / "bin" / f"{name}.exe"


def settings() -> dict:
    return json.loads((SCENE / "balanced.json").read_text())


def write_xml(root: ET.Element, path: Path) -> None:
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def movement(origin, destination):
    return ("uturn", *TURNS)[(SIDES.index(destination) - SIDES.index(origin)) % 4]


def movement_links(net, extended):
    expected = {(s + "_in", d + "_out", str(min(i, 2)), str(i % 3))
                for j, s in enumerate(SIDES) for i in range(4 if extended else 3)
                for d in [SIDES[(j + i + 1) % 4]]}
    connections = [c for c in net.findall("connection") if not c.get("from").startswith(":")]
    mapping = {}
    owners = {}
    for c in connections:
        key = tuple(c.get(k) for k in ("from", "to", "fromLane", "toLane"))
        index = int(c.attrib["linkIndex"])
        if (c.get("tl") != "center" or key in mapping or not c.get("via")
                or owners.setdefault(index, key[0]) != key[0]):
            raise ValueError(f"Ambiguous controlled connection {key}")
        mapping[key] = index
    if set(mapping) != expected or set(owners) != set(range(len(owners))):
        raise ValueError("Unexpected movement set or signal indices")
    return mapping


def links(net):
    """Phase 1.1 compatibility for legacy lane-index callers."""
    return {(a, i): idx for (a, _, i, _), idx in movement_links(net, False).items()}


def type_files(cfg):
    names = ["types.rou.xml"]
    if cfg.get("network") == "extended":
        names.append("auto.rou.xml")
    return [SCENE / name for name in names]


def build_network(cfg: dict, output: Path) -> None:
    validate(cfg)
    output.parent.mkdir(parents=True, exist_ok=True)
    extended = cfg.get("network") == "extended"
    connections = "cross.con.xml" + (",uturn.con.xml" if extended else "")
    cmd = [binary("netconvert"), "-n", "cross.nod.xml", "-e", "cross.edg.xml",
           "-x", connections, "--no-turnarounds", "--lefthand",
           "--junctions.internal-link-detail", "16", "--junctions.corner-detail", "10"]
    with TemporaryDirectory() as tmp:
        net = Path(tmp) / "cross.net.xml"
        tls = Path(tmp) / "program.tll.xml"
        def convert(extra):
            subprocess.run([*cmd, *extra, "-o", net], cwd=SCENE / "network",
                           check=True, env=ENV, timeout=30)
            return movement_links(ET.parse(net).getroot(), extended)

        mapping = convert([])
        root = ET.Element("tlLogics")
        logic = ET.SubElement(root, "tlLogic", id="center", type="static",
                              programID="0", offset="0")
        for side in SIDES:
            for key, indication in (("green", "G"), ("yellow", "y"), ("all_red", "r")):
                state = ["r"] * (1 + max(mapping.values()))
                for (edge, _, _, _), index in mapping.items():
                    if edge == side + "_in":
                        state[index] = indication
                ET.SubElement(logic, "phase", duration=str(cfg[key]), state="".join(state))
        write_xml(root, tls)
        if convert(["-i", tls]) != mapping:
            raise ValueError("netconvert changed the signal link order")
        output.write_bytes(net.read_bytes())


def vehicle(side: str, lane: int, kind: str, depart: float, name: str, turn=None) -> ET.Element:
    turn = turn or TURNS[lane]
    destination = SIDES[(SIDES.index(side) + ("uturn", *TURNS).index(turn)) % 4]
    item = ET.Element("vehicle", id=name, type=kind, depart=f"{depart:.1f}",
                      departLane=str(lane))
    ET.SubElement(item, "route", edges=f"{side}_in {destination}_out")
    return item


def demand(cfg: dict) -> ET.Element:
    vehicles = [vehicle(*args) for args in arrivals(cfg)]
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

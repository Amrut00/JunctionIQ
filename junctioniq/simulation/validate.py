"""Check SUMO output for bounded replays and late heavy-vehicle crossings."""

import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

from .four_way import (CONFIG, ENV, SCENE, SIDES, binary, build_network, demand,
                       settings, type_files, vehicle, write_xml)

TYPES_FILE = SCENE / "types.rou.xml"


def controlled(cfg: dict) -> ET.Element:
    """Send three vehicles abreast near yellow, in two successive cycles."""
    routes = ET.Element("routes")
    stage = cfg["green"] + cfg["yellow"] + cfg["all_red"]
    for cycle, kind in enumerate(("truck", "bus")):
        for index, side in enumerate(SIDES):
            depart = (cycle * 4 + index) * stage + cfg["green"] - 1
            for lane in range(3):
                item = vehicle(side, lane, kind, depart, f"{side}_{kind}_{lane}")
                item.set("departSpeed", "max")
                item.set("departPos", "-17" if kind == "truck" else "-22")
                routes.append(item)
    return routes


def check_tracks(path: Path, cfg: dict, routes: ET.Element) -> None:
    lengths = {v.get("id"): float(v.get("length")) for file in type_files(cfg)
               for v in ET.parse(file).getroot()}
    stage = cfg["green"] + cfg["yellow"] + cfg["all_red"]
    step = float(ET.parse(CONFIG).find("time/step-length").get("value"))
    paths = {}
    entries = {}
    residual = []
    for _, frame in ET.iterparse(path):
        if frame.tag != "timestep":
            continue
        t = float(frame.get("time"))
        for v in frame:
            lane = v.get("lane")
            internal = lane.startswith(":")
            name = v.get("id")
            trace = paths.setdefault(name, [])
            if internal:
                entries.setdefault(name, t)
            if internal or not trace or trace[-1].startswith(":"):
                trace.append(lane)
            elif "_in_" in lane:
                trace[-1] = lane
            if (t + step) % stage == 0 and (internal or (
                    "_out_" in lane and float(v.get("pos")) < lengths[v.get("type")])):
                residual.append((t + step, name, lane, v.get("pos")))
        frame.clear()
    if residual:
        raise ValueError(f"Vehicles still clearing at next green: {residual}")
    for v in routes:
        origin, dest = v.find("route").get("edges").split()
        lane = v.get("departLane")
        trace = paths[v.get("id")]
        entry = entries[v.get("id")]
        if (SIDES[int(entry // stage) % 4] + "_in" != origin
                or entry % stage >= cfg["green"] + cfg["yellow"]):
            raise ValueError(f"Entry on red: {v.get('id')} at {entry}")
        if v.get("departPos") and v.get("type") in ("truck", "bus"):
            after_yellow = entry - float(v.get("depart")) - 1
            if not 0 <= after_yellow < cfg["yellow"]:
                raise ValueError(f"Missed controlled yellow entry: {v.get('id')} {after_yellow}")
        exit_lane = "0" if origin[:-3] == dest[:-4] else lane
        if (trace[0] != f"{origin}_{lane}" or trace[-1] != f"{dest}_{exit_lane}"
                or not any(x.startswith(":center_") for x in trace)):
            raise ValueError(f"Unexpected crossing for {v.get('id')}: {trace}")


def replay(cfg: dict, net: Path, routes: ET.Element, end: int, tracks=False) -> dict:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        schedule = root / "demand.rou.xml"
        write_xml(routes, schedule)
        cmd = [binary("sumo"), "-c", CONFIG, "-n", net, "-r", ",".join(map(str, [*type_files(cfg), schedule])),
               "--seed", str(cfg["seed"]), "--end", str(end), "--no-step-log",
               "--summary-output", "summary.xml", "--statistic-output", "stats.xml"]
        if tracks:
            cmd += ["--fcd-output", "tracks.xml", "--fcd-output.attributes", "id,lane,pos,type"]
        start = time.perf_counter()
        result = subprocess.run(cmd, cwd=root, env=ENV, timeout=60, stderr=subprocess.PIPE,
                                text=True)
        elapsed = time.perf_counter() - start
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="")
        result.check_returncode()
        summary = ET.parse(root / "summary.xml").getroot()
        stats = ET.parse(root / "stats.xml")
        row = summary[-1]
        arrived, departed, active, waiting, discarded = (
            int(row.get(k)) for k in ("arrived", "inserted", "running", "waiting", "discarded"))
        remaining = active + waiting
        report = dict(seed=cfg["seed"], scheduled=len(routes), departed=departed, arrived=arrived,
                      active=active, waiting=waiting, remaining=remaining,
                      seconds=float(stats.find("performance").get("end")), wall=round(elapsed, 4),
                      collisions=int(stats.find("safety").get("collisions")),
                      teleports=int(stats.find("teleports").get("total")),
                      braking=int(stats.find("safety").get("emergencyBraking")),
                      route_warnings=sum("route" in line.lower() for line in result.stderr.splitlines()))
        print(report, flush=True)
        if (report["seconds"] != end or discarded or departed != arrived + active
                or len(routes) != arrived + remaining or any(report[k] for k in
                ("collisions", "teleports", "braking", "route_warnings")) or result.stderr):
            raise ValueError(f"Unclean replay: {report}")
        if tracks:
            check_tracks(root / "tracks.xml", cfg, routes)
        return report


def main():
    cfg = settings()
    with TemporaryDirectory() as tmp:
        net = Path(tmp) / "cross.net.xml"
        build_network(cfg, net)
        for seed in (42, 123, 2026):
            cfg["seed"] = seed
            routes = demand(cfg)
            replay(cfg, net, routes, cfg["duration"])
            if replay(cfg, net, routes, cfg["duration"] + 300, tracks=True)["remaining"]:
                raise ValueError("Drainage bound exceeded")
        cfg["seed"] = 42
        if replay(cfg, net, controlled(cfg), 350, tracks=True)["remaining"]:
            raise ValueError("Incomplete controlled movements")


if __name__ == "__main__":
    main()

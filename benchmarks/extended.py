"""Independent extended network audit from SUMO trajectory and summary files."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import lru_cache
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from junctioniq.common.catalog import display
from junctioniq.simulation import four_way as scene
from junctioniq.simulation.demand import load, presets, ELIGIBLE

OUTPUT = Path("outputs/extended")


@lru_cache
def network(clearance):
    with TemporaryDirectory() as tmp:
        net = Path(tmp) / "cross.net.xml"
        scene.build_network(load(network="extended", all_red=clearance), net)
        return net.read_bytes()


def audit(case, routes=None):
    name, seed, clearance = case
    extra = {}
    if name == "uturn_heavy":
        extra = dict(turns=dict(left=.1, straight=.15, right=.25, uturn=.5), rate_per_hour=420)
    cfg = load(name if name in presets() else "balanced", seed=seed, network="extended",
               all_red=clearance, **extra)
    if routes is None:
        routes = scene.demand(cfg)
    lengths = {v.get("id"): float(v.get("length")) for path in scene.type_files(cfg)
               for v in ET.parse(path).getroot()}
    plan = {}
    for v in routes:
        a, b = v[0].get("edges").split()
        plan[v.get("id")] = (a[:-3], b[:-4], scene.movement(a[:-3], b[:-4]), v.get("type"))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "cross.net.xml").write_bytes(network(clearance))
        scene.write_xml(routes, root / "routes.xml")
        cmd = [scene.binary("sumo"), "-c", scene.CONFIG, "-n", root / "cross.net.xml",
               "-r", ",".join(map(str, [*scene.type_files(cfg), root / "routes.xml"])),
               "--seed", str(seed), "--no-step-log", "--end", "1200", "--precision", "5",
               "--summary-output", "summary.xml", "--statistic-output", "stats.xml",
               "--fcd-output", "tracks.xml", "--fcd-output.attributes", "id,lane,pos,speed,x,y"]
        subprocess.run(cmd, env=scene.ENV, cwd=root, timeout=120, check=True)
        summary = ET.parse(root / "summary.xml").getroot()
        stats = ET.parse(root / "stats.xml")
        report = dict(scenario=name, seed=seed, scheduled=len(plan))
        for key, frame in (("900", summary[1799]), ("1200", summary[-1])):
            for field in ("running", "waiting", "arrived", "inserted"):
                report[field + key] = int(frame.get(field))
            if (report["running"+key] + report["waiting"+key] + report["arrived"+key] != len(plan)
                    or int(frame.get("discarded"))):
                raise ValueError("Demand loss")
        stage = 23 + clearance
        entered, crossed, previous = set(), set(), {}
        red, residual, speeds = [], [], []
        for _, frame in ET.iterparse(root / "tracks.xml"):
            if frame.tag != "timestep":
                continue
            t = float(frame.get("time"))
            for v in frame:
                vid, lane = v.get("id"), v.get("lane")
                origin, dest, turn, kind = plan[vid]
                if lane.startswith(":"):
                    if vid not in entered:
                        if t % stage >= 23 or scene.SIDES[int(t // stage) % 4] != origin:
                            red.append((vid, t))
                        index = {"left":0, "straight":1, "right":2, "uturn":2}[turn]
                        expected = f"{origin}_in_{index}"
                        if previous.get(vid) != expected:
                            raise ValueError((vid, previous.get(vid), expected))
                        entered.add(vid)
                    if turn == "uturn":
                        speeds.append(float(v.get("speed")))
                        if any(abs(float(v.get(k))-300) > 20.51 for k in ("x", "y")):
                            raise ValueError("U-turn outside intersection")
                elif "_out_" in lane and vid not in crossed:
                    index = {"left":0, "straight":1, "right":2, "uturn":0}[turn]
                    if vid not in entered or lane != f"{dest}_out_{index}":
                        raise ValueError((vid, lane))
                    crossed.add(vid)
                previous[vid] = lane
                if (t + .5) % stage == 0 and (lane.startswith(":") or
                        ("_out_" in lane and float(v.get("pos")) < lengths[kind])):
                    residual.append((vid, kind, turn, t + .5, lane, v.get("pos")))
            if t == 899.5:
                report["crossed900"] = len(crossed)
                report["uturn900"] = sum(plan[v][2] == "uturn" for v in crossed)
            frame.clear()
        counts = Counter(p[2] for p in plan.values())
        for k in (*scene.TURNS, "uturn"):
            report[k] = counts[k]
        for k in ELIGIBLE:
            report[k+"_u"] = sum(plan[v][2:] == ("uturn", k) for v in crossed)
        report.update(crossed=len(crossed), u_entered=sum(plan[v][2]=="uturn" for v in entered),
                      u_completed=sum(plan[v][2]=="uturn" for v in crossed),
                      collisions=int(stats.find("safety").get("collisions")),
                      teleports=int(stats.find("teleports").get("total")),
                      braking=int(stats.find("safety").get("emergencyBraking")),
                      red=len(red), residual=len(residual), max_u_mps=max(speeds, default=0))
        if red or residual:
            print(case, red[:3], residual[:4], flush=True)
        return report


if __name__ == "__main__":
    cases = [(name, seed, load(network="extended")["all_red"])
             for name in (*presets(), "uturn_heavy") for seed in (42,123,2026)]
    with ProcessPoolExecutor(max_workers=3) as pool:
        reports = list(pool.map(audit, cases))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / "runs.csv").open("w", newline="", encoding="utf8") as file:
        writer = csv.DictWriter(file, fieldnames=[*reports[0], "controller_name"])
        writer.writeheader()
        writer.writerows(dict(row, controller_name=display("native")) for row in reports)
    print({k:sum(r[k] for r in reports) for k in reports[0] if k not in ("seed","scenario","max_u_mps")})
    if any(row[k] for row in reports for k in ("red", "residual", "collisions", "teleports", "braking")):
        raise RuntimeError("Investigate safety events in the extended report")

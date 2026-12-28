"""Static network and optional dynamic rendering data."""

import xml.etree.ElementTree as ET
import traci.constants as tc
from sumolib.geomhelper import move2side
from .four_way import movement


def geometry(net: ET.Element) -> dict:
    def points(item):
        return [tuple(map(float, pair.split(","))) for pair in item.get("shape", "").split()]

    lanes = {lane.get("id"): dict(shape=points(lane), width=float(lane.get("width", 3.5)))
             for lane in net.findall("edge/lane")}
    stops, movements, roads = {}, [], {}
    for name, lane in lanes.items():
        shape = lane["shape"]
        half = lane["width"] / 2
        left, right = move2side(shape, -half), move2side(shape, half)
        lane.update(boundaries=[left, right], permitted=[],
                    direction=[b-a for a, b in zip(shape[0], shape[-1])])
        if "_in_" in name:
            stops[name] = [left[-1], right[-1]]
    for edge in net.findall("edge"):
        if not edge.get("function"):
            ids = [v.get("id") for v in edge.findall("lane")]
            roads[edge.get("id")] = [lanes[ids[0]]["boundaries"][0],
                                     lanes[ids[-1]]["boundaries"][1]]
    onward = {c.get("from"): c.get("via") for c in net.findall("connection")
              if c.get("from").startswith(":")}
    for c in net.findall("connection"):
        if not c.get("tl"):
            continue
        origin = c.get("from") + "_" + c.get("fromLane")
        dest = c.get("to") + "_" + c.get("toLane")
        key = f"{origin}->{dest}"
        lanes[origin]["permitted"].append(key)
        path, via = [], c.get("via")
        while via:
            path.append(via)
            via = onward.get(via.rsplit("_", 1)[0])
        movements.append(dict(c.attrib, id=key, internal=path,
                              turn=movement(c.get("from")[:-3], c.get("to")[:-4])))
    return {
        "version": "1.4", "road_boundaries": roads, "stop_segments": stops,
        "bounds": tuple(map(float, net.find("location").get("convBoundary").split(","))),
        "lanes": lanes,
        "junctions": {j.get("id"): points(j) for j in net.findall("junction") if j.get("shape")},
        "stop_lines": {name: data["shape"][-1] for name, data in lanes.items() if "_in_" in name},
        "movements": movements,
    }


def snapshot(now: float, vehicles: dict, palette: dict) -> dict:
    return {"version": "1.4", "time_s": now, "vehicles": [
        dict(id=name, type=v[tc.VAR_TYPE], x=v[tc.VAR_POSITION][0], y=v[tc.VAR_POSITION][1],
             heading=v[tc.VAR_ANGLE], speed_mps=v[tc.VAR_SPEED], length=v[tc.VAR_LENGTH],
             width=v[tc.VAR_WIDTH], lane=v[tc.VAR_LANE_ID], edge=v[tc.VAR_ROAD_ID],
             wait_s=v[tc.VAR_WAITING_TIME], color=palette.get(v[tc.VAR_TYPE]))
        for name, v in vehicles.items()]}

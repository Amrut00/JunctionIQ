"""Static network and optional dynamic rendering data."""

import xml.etree.ElementTree as ET
import traci.constants as tc


def geometry(net: ET.Element) -> dict:
    def points(item):
        return [tuple(map(float, pair.split(","))) for pair in item.get("shape", "").split()]

    lanes = {lane.get("id"): dict(shape=points(lane), width=float(lane.get("width", 3.5)))
             for lane in net.findall("edge/lane")}
    return {
        "bounds": tuple(map(float, net.find("location").get("convBoundary").split(","))),
        "lanes": lanes,
        "junctions": {j.get("id"): points(j) for j in net.findall("junction") if j.get("shape")},
        "stop_lines": {name: data["shape"][-1] for name, data in lanes.items() if "_in_" in name},
        "movements": [dict(c.attrib) for c in net.findall("connection") if c.get("tl")],
    }


def snapshot(now: float, vehicles: dict, palette: dict) -> dict:
    return {"time_s": now, "vehicles": [
        dict(id=name, type=v[tc.VAR_TYPE], x=v[tc.VAR_POSITION][0], y=v[tc.VAR_POSITION][1],
             heading=v[tc.VAR_ANGLE], speed_mps=v[tc.VAR_SPEED], length=v[tc.VAR_LENGTH],
             width=v[tc.VAR_WIDTH], lane=v[tc.VAR_LANE_ID], edge=v[tc.VAR_ROAD_ID],
             wait_s=v[tc.VAR_WAITING_TIME], color=palette.get(v[tc.VAR_TYPE]))
        for name, v in vehicles.items()]}

"""Runner-owned TraCI adapter for opt-in extended-network experiments."""
from dataclasses import asdict
from math import isfinite

import traci.constants as tc

from junctioniq.safety import Engine
from junctioniq.safety.engine import AUTO


def clearance(rows, expected: set, lanes: dict[str, float]) -> bool | None:
    """Only return True for a complete, geometrically clear subscription."""
    if rows is None or set(rows) != expected:
        return None
    try:
        for row in rows.values():
            lane, pos, length = row[tc.VAR_LANE_ID], row[tc.VAR_LANEPOSITION], row[tc.VAR_LENGTH]
            if (lane not in lanes or not isfinite(pos) or not isfinite(length)
                    or pos < 0 or pos > lanes[lane] + 0.01 or length <= 0):
                return None
            if lane.startswith(":") or ("_out_" in lane and pos < length):
                return False
            if "_in_" not in lane and "_out_" not in lane:
                return None
    except (KeyError, TypeError, ValueError):
        return None
    return True


class Controlled:
    def __init__(self, runner, policy, timing):
        self.engine = Engine(policy, timing)
        self.tls = runner.conn.trafficlight
        self.lanes = {l.get("id"): float(l.get("length")) for l in runner.net.findall("edge/lane")}
        self.owners = {i: edge.removesuffix("_in") for (edge, _, _, _), i in runner.mapping.items()}
        links = self.tls.getControlledLinks("center")
        if (runner.dt != timing.step or len(links) != len(self.owners) or
                any(not group or any(not link[0].startswith(self.owners[i]+"_in_")
                                     for link in group) for i, group in enumerate(links))):
            raise ValueError("Controlled links or step differ from validated network")
        self.expected = self.state()
        self.verify(self.tls.getRedYellowGreenState("center"))
        self.write()
        self.uncleared = 0
        self.clearance_checks = 0

    def state(self):
        codes = {"green": "G", "yellow": "y", "red": "r"}
        colors = self.engine.colors
        return "".join(codes[colors[self.owners[i]]] for i in range(len(self.owners)))

    def verify(self, actual):
        if self.engine.fault or actual != self.expected:
            self.engine.fail("SIGNAL_MISMATCH")
            self.tls.setRedYellowGreenState("center", "r"*len(self.owners))
            raise RuntimeError(self.engine.fault)

    def write(self):
        self.expected = self.state()
        self.tls.setRedYellowGreenState("center", self.expected)
        self.verify(self.tls.getRedYellowGreenState("center"))

    def advance(self, runner, rows, proposal=AUTO):
        engine = self.engine
        before = engine.stage
        clear = None
        if before in ("all_red", "waiting") and engine.mandatory <= runner.dt:
            self.clearance_checks += 1
            ids = set(runner.conn.vehicle.getIDList())
            clear = clearance(rows, ids, self.lanes)
            if runner.metrics.teleports:
                clear = None
        # A missing context packet is different from a valid empty subscription.
        engine.tick(runner.observation if rows is not None else None, clear, proposal)
        if before != engine.stage:
            if engine.stage == "green" and clear is not True:
                self.uncleared += 1
                engine.fail("SIGNAL_MISMATCH")
            self.write()
        return before == "green" and engine.stage == "yellow"

    def report(self):
        e = self.engine
        return dict(controller=e.name, timing=asdict(e.cfg), counts=dict(e.counts),
                    services={k: asdict(v) for k, v in e.service.history.items()},
                    maximum_demand_red_s=e.service.maximum_red, extra_s=e.extra_s,
                    fault=e.fault, uncleared=self.uncleared, checks=self.clearance_checks, decisions=list(e.log),
                    transitions=list(e.transitions))

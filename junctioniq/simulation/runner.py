"""One SUMO child and one unlabelled TraCI connection per runner."""

import json
import math
from copy import deepcopy
from dataclasses import asdict
import subprocess
import time
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer

import sumolib
import traci
import traci.constants as tc

from junctioniq.safety import Timing
from junctioniq.safety.engine import AUTO
from .controlled import Controlled
from . import four_way as scene
from .demand import load
from .metrics import Episode
from .analytics import Analytics, Settings
from .runtime import Runtime
from .observations import Observer, signal
from .visualization import geometry, snapshot


@lru_cache(maxsize=4)
def _network(green, yellow, all_red, sources, network):
    """Cache immutable output by timings and plain XML content."""
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "cross.net.xml"
        cfg = load(network=network, green=green, yellow=yellow, all_red=all_red)
        scene.build_network(cfg, path)
        return path.read_bytes()


class Runner:
    def __init__(self, seed=None, *, gui=False, speed=None, mode="observe",
                 distance=100.0, window=30.0, threshold=0.1, routes=None,
                 output_dir=None, startup_timeout=15.0, scenario="balanced",
                 statistics=None, analytics=False, runtime=False, events=(),
                 controller_factory=None, timing=Timing(), **overrides):
        if mode not in ("simulation", "observe", "visual"):
            raise ValueError("Unknown runner mode")
        for value in (distance, window, threshold, startup_timeout, speed if speed is not None else 1):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("Expected finite positive parameters")
        if seed is not None:
            overrides["seed"] = seed
        self.cfg = load(scenario, **overrides)
        self.controller_factory, self.timing = controller_factory, timing
        self.control = None
        self.statistics = statistics
        self.rolling = runtime or bool(events)
        self.events = deepcopy(events)
        self.detail = Settings() if analytics is True else analytics
        if self.detail and mode == "simulation":
            raise ValueError("Analytics needs observation subscriptions")
        self.gui, self.speed, self.mode = gui, speed, mode
        self.distance, self.window, self.threshold = distance, window, threshold
        self.routes = routes
        self.output_dir = output_dir
        self.timeout = startup_timeout
        self.conn = self.proc = self.tmp = None
        self._geometry = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *args):
        self.close()

    def start(self):
        if self.tmp:
            raise RuntimeError("Runner already started")
        self.tmp = TemporaryDirectory(prefix="junctioniq-")
        try:
            self._launch()
            return self
        except BaseException:
            self.close()
            raise

    def _launch(self):
        self.control = None
        self._pending = None
        self.green_ended = False
        if self.controller_factory is not None and (
                self.mode == "simulation" or self.cfg.get("network") != "extended"):
            raise ValueError("Controlled testing requires extended observation mode")
        root = Path(self.tmp.name)
        net = root / "cross.net.xml"
        files = sorted((scene.SCENE / "network").glob("cross.*.xml"))
        if self.cfg.get("network") == "extended":
            files.append(scene.SCENE / "network" / "uturn.con.xml")
        net.write_bytes(_network(self.cfg["green"], self.cfg["yellow"], self.cfg["all_red"],
                                 tuple(p.read_bytes() for p in files), self.cfg.get("network", "legacy")))
        self.net = ET.parse(net).getroot()
        self._geometry = None
        self.mapping = scene.movement_links(self.net, self.cfg.get("network") == "extended")
        lengths = {l.get("id"): float(l.get("length")) for l in self.net.findall("edge/lane")
                   if "_in_" in l.get("id")}
        routes = scene.demand(self.cfg) if self.routes is None else deepcopy(self.routes)
        if len({v.get("id") for v in routes}) != len(routes):
            raise ValueError("Duplicate departure ID")
        for v in routes:
            if self.rolling:
                depart = float(v.get("depart"))
                if not 0 <= depart < self.cfg["duration"] or depart % 0.5:
                    raise ValueError("Runtime departures must be on the step grid within the horizon")
            a, b = v.find("route").get("edges").split()
            if a[:-3] == b[:-4] and (self.cfg.get("network") != "extended"
                    or v.get("type") not in self.cfg.get("eligible", ("car", "motorcycle", "auto"))
                    or v.get("departLane") != "2"):
                raise ValueError("Prohibited U-turn")
        self.last_departure = max((float(v.get("depart")) for v in routes), default=-1)
        schedule = root / "schedule.rou.xml"
        scene.write_xml(ET.Element("routes") if self.rolling else routes, schedule)
        self.port = sumolib.miscutils.getFreeSocketPort()
        if not self.port:
            raise RuntimeError("No free local port")
        cmd = [scene.binary("sumo-gui" if self.gui else "sumo"), "-c", scene.CONFIG,
               "-n", net, "-r", ",".join(map(str, [*scene.type_files(self.cfg), schedule])),
               "--seed", str(self.cfg["seed"]), "--remote-port", str(self.port),
               "--no-step-log", "--start", "--delay", "0", "--quit-on-end"]
        if self.statistics:
            cmd += ["--statistic-output", Path(self.statistics).resolve()]
        if self.output_dir:
            out = Path(self.output_dir).resolve()
            out.mkdir(parents=True, exist_ok=True)
            cmd += ["--tripinfo-output", out / "trips.xml", "--tripinfo-output.write-unfinished",
                    "--summary-output", out / "summary.xml", "--fcd-output", out / "tracks.xml",
                    "--precision", "6"]
        # Keep console Ctrl+C in the parent so it can complete the TraCI close handshake.
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        self.proc = subprocess.Popen(cmd, cwd=root, env=scene.ENV, creationflags=flags)
        watchdog = Timer(self.timeout, self.proc.kill)
        watchdog.start()
        try:
            self.conn = traci.connect(self.port, host="127.0.0.1", proc=self.proc,
                                      numRetries=20, waitBetweenRetries=0.1)
            c = self.conn
            self.dt = c.simulation.getDeltaT()
            self.time = c.simulation.getTime()
            self.done = c.simulation.getMinExpectedNumber() == 0 and not len(routes)
            self.observation = self.visual = self.metrics = None
            self.analytics = None
            self.analytics_ms = 0.0
            self.observation_ms = self.visual_ms = 0.0
            events = [tc.VAR_TIME, tc.VAR_MIN_EXPECTED_VEHICLES]
            if self.mode != "simulation":
                events += [tc.VAR_DEPARTED_VEHICLES_IDS, tc.VAR_ARRIVED_VEHICLES_IDS,
                           tc.VAR_PENDING_VEHICLES, tc.VAR_TELEPORT_STARTING_VEHICLES_NUMBER,
                           tc.VAR_COLLISIONS]
                variables = [tc.VAR_LANE_ID, tc.VAR_LANEPOSITION, tc.VAR_SPEED,
                             tc.VAR_WAITING_TIME, tc.VAR_LENGTH]
                if self.mode == "visual":
                    self.palette = {v.get("id"): tuple(map(int, v.get("color").split(","))) + (255,)
                                    for path in scene.type_files(self.cfg) for v in ET.parse(path).getroot()}
                    variables += [tc.VAR_POSITION, tc.VAR_TYPE, tc.VAR_ANGLE,
                                  tc.VAR_WIDTH, tc.VAR_ROAD_ID]
                c.junction.subscribeContext("center", tc.CMD_GET_VEHICLE_VARIABLE, 1000, variables)
                signal_vars = [tc.TL_RED_YELLOW_GREEN_STATE, tc.TL_SPENT_DURATION, tc.TL_NEXT_SWITCH]
                c.trafficlight.subscribe("center", signal_vars)
                self.observer = Observer(lengths, self.distance, self.window, self.threshold)
                if self.controller_factory is not None:
                    self.control = Controlled(self, self.controller_factory(), self.timing)
                initial = self._lights()
                self.metrics = Episode(routes, lengths, self.window, self.threshold, initial)
                self.observation = self.observer.sample(0, {}, initial)
                if self.detail:
                    self.analytics = Analytics(self, routes, self.detail)
                if self.mode == "visual":
                    self.visual = self._visual({})
            c.simulation.subscribe(events)
            self.runtime = Runtime(self, routes, self.events) if self.rolling else None
        finally:
            watchdog.cancel()
            watchdog.join()
        self.origin = time.perf_counter()

    def _lights(self):
        data = self.conn.trafficlight.getSubscriptionResults("center")
        if self.control:
            actual = data[tc.TL_RED_YELLOW_GREEN_STATE]
            self.control.verify(actual)
            return signal(actual, self.time - self.control.engine.since, self.mapping)
        return signal(data[tc.TL_RED_YELLOW_GREEN_STATE], data[tc.TL_SPENT_DURATION], self.mapping)

    def _visual(self, rows):
        data = self.conn.trafficlight.getSubscriptionResults("center")
        if self.control:
            e = self.control.engine
            return dict(snapshot(self.time, rows, self.palette), signal=asdict(self.observation.signal),
                        remaining_s=None, mandatory_remaining_s=e.mandatory,
                        next_interval_colors=e.colors, stage=e.stage)
        return dict(snapshot(self.time, rows, self.palette), signal=asdict(self.observation.signal),
                    remaining_s=max(0, data[tc.TL_NEXT_SWITCH] - self.time))

    @property
    def geometry(self):
        if self._geometry is None:
            self._geometry = geometry(self.net)
        return self._geometry

    def step(self, count: int = 1, *, external=False):
        if not self.conn:
            raise RuntimeError("Start the runner first")
        if self.awaiting_action:
            raise RuntimeError("Resume the pending boundary first")
        if external and (count != 1 or not self.control):
            raise ValueError("External stepping requires one controlled tick")
        if not isinstance(count, int) or count < 1:
            raise ValueError("Expected a positive step count")
        try:
            for _ in range(count):
                if self.speed:
                    target = self.origin + (self.time + self.dt) / self.speed
                    time.sleep(max(0, target - time.perf_counter()))
                if self.runtime:
                    self.runtime.submit()
                if self.control:
                    self.control.verify(self.conn.trafficlight.getRedYellowGreenState("center"))
                self.conn.simulationStep()
                events = self.conn.simulation.getSubscriptionResults()
                self.time = events[tc.VAR_TIME]
                self.done = (self.time > self.last_departure
                             and events[tc.VAR_MIN_EXPECTED_VEHICLES] == 0)
                if self.metrics is not None:
                    start = time.perf_counter()
                    subscribed = self.conn.junction.getContextSubscriptionResults("center")
                    rows = subscribed or {}
                    lights = self._lights()
                    self.observation = self.observer.sample(self.time, rows, lights)
                    self.observation_ms = 1000 * (time.perf_counter() - start)
                    self.metrics.update(self.time, self.dt, events, rows, lights)
                    if (external and self.observation.signal.green and
                            self.observation.signal.green_s >= self.timing.minimum and
                            self.time % self.timing.interval == 0 and subscribed is not None):
                        self._pending = (subscribed, rows, lights)
                    else:
                        self._finish_sample(subscribed, rows, lights)
            return self.observation
        except BaseException:
            self.close()
            raise

    def resume(self, proposal=AUTO):
        """Finish a deferred proposal before any further SUMO motion."""
        if not self.conn or self._pending is None:
            raise RuntimeError("No pending decision")
        sample, self._pending = self._pending, None
        try:
            self._finish_sample(*sample, proposal)
        except BaseException:
            self.close()
            raise

    @property
    def awaiting_action(self):
        return self._pending is not None

    def _finish_sample(self, subscribed, rows, lights, proposal=AUTO):
        if self.control:
            self.green_ended = self.control.advance(self, subscribed, proposal)
        elif self.analytics:
            switch = self.conn.trafficlight.getSubscriptionResults("center")[tc.TL_NEXT_SWITCH]
            self.green_ended = lights.green is not None and switch == self.time
        if self.analytics:
            start = time.perf_counter()
            self.analytics.update(rows)
            self.analytics_ms = 1000 * (time.perf_counter() - start)
        if self.mode == "visual":
            start = time.perf_counter()
            self.visual = self._visual(rows)
            self.visual_ms = 1000 * (time.perf_counter() - start)

    def _event(self, *args, **kwargs):
        if not self.conn or not self.runtime:
            raise RuntimeError("Start with runtime=True for live demand")
        return self.runtime.record(*args, **kwargs)

    def set_arrival_rate(self, approach, vehicles_per_hour):
        return self._event("rate", approach, vehicles_per_hour)

    def pause_arrivals(self, approach):
        return self._event("pause", approach, 0)

    def resume_arrivals(self, approach):
        return self._event("resume", approach, 0)

    def trigger_surge(self, approach, multiplier, duration_s):
        return self._event("surge", approach, multiplier, duration_s=duration_s)

    def inject_vehicles(self, approach, count):
        return self._event("inject", approach, count)

    def reset(self, seed=None, *, scenario=None, routes=None, **overrides):
        if seed is not None:
            overrides["seed"] = seed
        replace_routes = scenario is not None or routes is not None
        if isinstance(scenario, Path):
            scenario = json.loads(scenario.read_text(encoding="utf-8"))
        old = self.cfg.get("network", "legacy")
        explicit = scenario if isinstance(scenario, dict) else {}
        network = overrides.pop("network", explicit.get("network", old))
        if scenario is None:
            scenario = self.cfg.copy()
            if network != old:
                for key in ("turns", "turns_by_side", "eligible", "mix", "all_red"):
                    scenario.pop(key, None)
        if network == old:
            for key in ("green", "yellow", "all_red", "eligible"):
                if key in self.cfg and key not in explicit:
                    overrides.setdefault(key, self.cfg[key])
        cfg = load(scenario, network=network, **overrides)
        self.close()
        self.cfg = cfg
        if replace_routes:
            self.routes = routes
        return self.start()

    def close(self):
        self._pending = None
        if not self.tmp:
            return
        try:
            if self.conn:
                watchdog = Timer(4, self.proc.kill)
                watchdog.start()
                try:
                    self.conn.close(wait=False)
                finally:
                    watchdog.cancel()
                    watchdog.join()
        finally:
            try:
                if self.proc:
                    try:
                        self.proc.wait(timeout=4 if self.conn else 0)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait()
            finally:
                self.tmp.cleanup()
                self.conn = self.tmp = None

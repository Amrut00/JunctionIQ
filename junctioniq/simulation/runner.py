"""One SUMO child and one unlabelled TraCI connection per runner."""

import math
from copy import deepcopy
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

from . import four_way as scene
from .demand import load
from .metrics import Episode
from .observations import Observer, signal
from .visualization import geometry, snapshot


@lru_cache(maxsize=4)
def _network(green, yellow, all_red, sources):
    """Cache immutable output by timings and plain XML content."""
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "cross.net.xml"
        cfg = dict(scene.settings(), green=green, yellow=yellow, all_red=all_red)
        scene.build_network(cfg, path)
        return path.read_bytes()


class Runner:
    def __init__(self, seed=None, *, gui=False, speed=None, mode="observe",
                 distance=100.0, window=30.0, threshold=0.1, routes=None,
                 output_dir=None, startup_timeout=15.0, scenario="balanced",
                 statistics=None, **overrides):
        if mode not in ("simulation", "observe", "visual"):
            raise ValueError("Unknown runner mode")
        for value in (distance, window, threshold, startup_timeout, speed if speed is not None else 1):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("Expected finite positive parameters")
        if seed is not None:
            overrides["seed"] = seed
        self.cfg = load(scenario, **overrides)
        self.statistics = statistics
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
        root = Path(self.tmp.name)
        net = root / "cross.net.xml"
        files = sorted((scene.SCENE / "network").glob("cross.*.xml"))
        net.write_bytes(_network(self.cfg["green"], self.cfg["yellow"], self.cfg["all_red"],
                                 tuple(p.read_bytes() for p in files)))
        self.net = ET.parse(net).getroot()
        self._geometry = None
        self.mapping = scene.links(self.net)
        lengths = {l.get("id"): float(l.get("length")) for l in self.net.findall("edge/lane")
                   if "_in_" in l.get("id")}
        routes = scene.demand(self.cfg) if self.routes is None else deepcopy(self.routes)
        self.last_departure = max((float(v.get("depart")) for v in routes), default=-1)
        schedule = root / "schedule.rou.xml"
        scene.write_xml(routes, schedule)
        self.port = sumolib.miscutils.getFreeSocketPort()
        if not self.port:
            raise RuntimeError("No free local port")
        cmd = [scene.binary("sumo-gui" if self.gui else "sumo"), "-c", scene.CONFIG,
               "-n", net, "-r", f"{scene.SCENE / 'types.rou.xml'},{schedule}",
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
                                    for v in ET.parse(scene.SCENE / "types.rou.xml").getroot()}
                    variables += [tc.VAR_POSITION, tc.VAR_TYPE, tc.VAR_ANGLE,
                                  tc.VAR_WIDTH, tc.VAR_ROAD_ID]
                c.junction.subscribeContext("center", tc.CMD_GET_VEHICLE_VARIABLE, 1000, variables)
                c.trafficlight.subscribe("center", [tc.TL_RED_YELLOW_GREEN_STATE, tc.TL_SPENT_DURATION])
                self.observer = Observer(lengths, self.distance, self.window, self.threshold)
                initial = self._lights()
                self.metrics = Episode(routes, lengths, self.window, self.threshold, initial)
                self.observation = self.observer.sample(0, {}, initial)
                if self.mode == "visual":
                    self.visual = snapshot(0, {}, self.palette)
            c.simulation.subscribe(events)
        finally:
            watchdog.cancel()
            watchdog.join()
        self.origin = time.perf_counter()

    def _lights(self):
        data = self.conn.trafficlight.getSubscriptionResults("center")
        return signal(data[tc.TL_RED_YELLOW_GREEN_STATE], data[tc.TL_SPENT_DURATION], self.mapping)

    @property
    def geometry(self):
        if self._geometry is None:
            self._geometry = geometry(self.net)
        return self._geometry

    def step(self, count: int = 1):
        if not self.conn:
            raise RuntimeError("Start the runner first")
        if not isinstance(count, int) or count < 1:
            raise ValueError("Expected a positive step count")
        try:
            for _ in range(count):
                if self.speed:
                    target = self.origin + (self.time + self.dt) / self.speed
                    time.sleep(max(0, target - time.perf_counter()))
                self.conn.simulationStep()
                events = self.conn.simulation.getSubscriptionResults()
                self.time = events[tc.VAR_TIME]
                self.done = (self.time > self.last_departure
                             and events[tc.VAR_MIN_EXPECTED_VEHICLES] == 0)
                if self.metrics is not None:
                    start = time.perf_counter()
                    rows = self.conn.junction.getContextSubscriptionResults("center") or {}
                    lights = self._lights()
                    self.observation = self.observer.sample(self.time, rows, lights)
                    self.observation_ms = 1000 * (time.perf_counter() - start)
                    self.metrics.update(self.time, self.dt, events, rows, lights)
                    if self.mode == "visual":
                        start = time.perf_counter()
                        self.visual = snapshot(self.time, rows, self.palette)
                        self.visual_ms = 1000 * (time.perf_counter() - start)
            return self.observation
        except BaseException:
            self.close()
            raise

    def reset(self, seed=None, *, scenario=None, routes=None, **overrides):
        if seed is not None:
            overrides["seed"] = seed
        cfg = load(self.cfg if scenario is None else scenario, **overrides)
        self.close()
        self.cfg = cfg
        if scenario is not None or routes is not None:
            self.routes = routes
        return self.start()

    def close(self):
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

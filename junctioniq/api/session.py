"""Single owner for the simulation. Only JSON strings cross the worker boundary."""
import asyncio
from concurrent.futures import Future
from dataclasses import asdict
import json
import logging
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic

from junctioniq.simulation.runner import Runner
from junctioniq.simulation.demand import load, presets
from junctioniq.simulation.actuated import PROFILES, profile
from . import qualified
from .diagnostics import Decisions, fleet, timing

SCENARIOS = PROFILES
SPEEDS = (0.5, 1, 2, 5, 10, 20)


def encode(value) -> str:
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


class Problem(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def configuration(scenario="balanced", seed=42, duration=900, network="extended"):
    if scenario not in SCENARIOS:
        raise Problem(422, "Unknown scenario")
    if scenario not in presets() and scenario != "uturn_heavy":
        if network != "extended":
            raise Problem(422, "Synthetic profiles require the extended network")
        return profile(scenario, seed, duration)[0]
    if scenario == "uturn_heavy":
        if network != "extended":
            raise Problem(422, "U-turn stress requires the extended network")
        return load(network=network, seed=seed, duration=duration, rate_per_hour=420,
                    name=scenario, turns=dict(left=.1, straight=.15, right=.25, uturn=.5))
    return load(scenario, network=network, seed=seed, duration=duration)


class Session:
    def __init__(self):
        self.commands = Queue(maxsize=64)
        self.closing = Event()
        self.thread = Thread(target=self.run, name="junctioniq-sumo")
        self.latest = ()
        self.loop = asyncio.get_running_loop()
        self.changed = asyncio.Event()
        self.pending_notice = Event()
        self.runner = None
        self.generation = self.seq = self.frame = 0
        self.state = "stopped"
        self.error = None
        self.speed = 1
        self.time = 0
        self.cfg = configuration()
        self.controller = "native"
        self.decisions = Decisions()
        self.archive = None
        self.deadline = 0

    async def call(self, name: str, **args) -> str:
        result = Future()
        if self.closing.is_set():
            raise Problem(503, "Shutting down")
        try:
            self.commands.put_nowait((name, args, result))
        except Full:
            raise Problem(503, "Command queue full") from None
        return await asyncio.wrap_future(result)

    def status(self):
        return dict(controller=self.controller, generation=self.generation, time_s=self.time, state=self.state,
                    speed=self.speed, scenario=self.cfg["name"], seed=self.cfg["seed"],
                    duration=self.cfg["duration"], network=self.cfg["network"], error=self.error)

    def message(self, kind, data):
        self.seq += 1
        return self.seq, encode(dict(version="2.1", kind=kind, seq=self.seq,
                                     generation=self.generation, time_s=self.time, data=data))

    def analytics(self):
        r = self.runner
        data = r.analytics.dashboard()
        for key in ("vehicles", "signal", "selected", "remaining_s"):
            data.pop(key)
        records = r.analytics.records
        data.update(controller=self.controller, decisions=self.decisions.state(r), peak=r.metrics.peaks["total"], warnings=len(records.equity.alerts),
                    longest=max(records.longest.values(), key=lambda x: x["seconds"], default=None),
                    maximum=records.equity.maximum, record_id=records.equity.record_id,
                    detection_zone=asdict(r.observation)["approaches"],
                    incoming={s: asdict(a) for s, a in r.metrics.full.items()},
                    fairness=r.analytics.fairness(), pending=len(r.metrics.pending))
        return data

    def publish(self, *, fresh=False, detail=False):
        self.snapshot(fresh, detail)
        if not self.pending_notice.is_set():
            self.pending_notice.set()
            self.loop.call_soon_threadsafe(self.notify)

    def notify(self):
        self.pending_notice.clear()
        self.changed.set()
        self.changed.clear()

    def snapshot(self, fresh, detail):
        r = self.runner
        if not r:
            self.latest = (self.message("status", self.status()),)
            return
        if fresh:
            static = self.message("static", dict(config=dict(self.cfg, controller=self.controller), geometry=r.geometry,
                                                 signals=r.geometry["stop_segments"]))
        else:
            static = self.latest[0]
        analytics = self.message("analytics", self.analytics()) if fresh or detail else self.latest[1]
        vehicles = fleet(r)
        self.frame += 1
        frame = self.message("frame", dict(self.status(), frame=self.frame, vehicles=vehicles,
                             signal=r.visual["signal"], timing=timing(r), remaining_s=r.visual["remaining_s"]))
        self.latest = (static, analytics, frame)

    def release(self):
        r, self.runner = self.runner, None
        if r:
            try:
                r.close()
            except Exception:
                logging.exception("SUMO close failed")

    def initialize(self, cfg, running, controller):
        spec = qualified.CONTROLLERS.get(controller)
        if not spec or not spec.live or spec.factory and cfg["network"] != "extended":
            raise Problem(422, "Unsupported controller or network")
        if controller == qualified.KEY:
            try:
                qualified.weights()
            except qualified.Unavailable as exc:
                raise Problem(422, str(exc)) from exc
        self.controller = controller
        self.decisions = Decisions()
        self.release()
        self.generation += 1
        self.time = self.frame = 0
        self.archive = None
        self.cfg, self.error = cfg, None
        routes = profile(cfg["name"], cfg["seed"], cfg["duration"])[1] if cfg["name"] == "isolated" else None
        self.runner = Runner(scenario=cfg, routes=routes, mode="visual", analytics=True, runtime=True,
                             controller_factory=spec.factory, timing=spec.timing).start()
        self.decisions.sample(self.runner)
        self.runner.runtime.max_rate = 6000
        self.state = "running" if running else "paused"
        self.publish(fresh=True)
        self.deadline = monotonic() + .5 / self.speed

    def advance(self):
        qualified.advance(self.runner)
        self.time = self.runner.time
        self.decisions.sample(self.runner)
        if self.time >= self.cfg["duration"]:
            self.state = "finished"
        self.publish(detail=self.state != "running" or self.time % 2 == 0
                     or bool(self.decisions.rows and self.decisions.rows[-1]["time_s"] == self.time))

    def execute(self, name, args):
        if args.pop("generation", self.generation) != self.generation:
            raise Problem(409, "Stale generation. Refresh status.")
        if name == "status":
            return self.status()
        if name == "config":
            return dict(self.cfg, controller=self.controller)
        if name == "decisions":
            return dict(self.decisions.page(**args), generation=self.generation, controller=self.controller)
        if name in ("initialize", "reset", "restart"):
            controller = args.pop("controller", "native" if name == "initialize" else self.controller)
            cfg = configuration(**args) if name == "initialize" else self.cfg
            self.initialize(cfg, name == "restart", controller)
            return self.status()
        if name in ("report", "series", "view"):
            a = self.runner.analytics if self.runner else self.archive
            if a is None:
                raise Problem(409, "No episode available")
            if name == "view":
                return dict(a.records.view(a, **args), generation=self.generation)
            if name == "report":
                return dict(a.records.report(a), generation=self.generation, controller_id=self.controller,
                            badges=qualified.live_badges(self.controller))
            return dict(generation=self.generation, samples=[
                point for point in a.records.series if point["time_s"] > args["after"]])
        if name == "stop":
            if self.runner:
                self.archive = self.runner.analytics
            self.release()
            self.state, self.error = "stopped", None
            self.publish()
            return self.status()
        r = self.runner
        if not r:
            raise Problem(409, "Initialize or reset the simulation first")
        if name == "analytics":
            return self.analytics()
        if name == "summary":
            return r.metrics.summary()
        if name == "history":
            return r.analytics.charts()
        if name == "events":
            return r.runtime.log
        if name == "group":
            if args.get("type") == "auto" and self.cfg["network"] == "legacy":
                raise Problem(422, "Auto requires the extended network")
            return r.analytics.group(**args)
        if name == "vehicle":
            value = r.analytics.inspect(args["vehicle_id"])
            if value is None:
                raise Problem(404, "Vehicle unavailable")
            return value
        if self.state == "finished":
            raise Problem(409, "Horizon reached. Reset or restart.")
        if name == "event":
            if len(r.runtime.log) >= 100:
                raise Problem(409, "Event limit reached for this generation")
            try:
                return r.runtime.record(**args)
            except ValueError as exc:
                raise Problem(422, str(exc)) from exc
        if name == "step":
            if self.state != "paused":
                raise Problem(409, "Pause before single stepping")
            self.advance()
            return self.status()
        if name == "speed":
            if self.speed == args["speed"]:
                return self.status()
            self.speed = args["speed"]
        elif name in ("start", "resume", "pause"):
            target = "paused" if name == "pause" else "running"
            if self.state == target:
                return self.status()
            self.state = target
        else:
            raise Problem(404, "Unknown command")
        self.deadline = monotonic() + .5 / self.speed
        self.publish(detail=self.state == "paused")
        return self.status()

    def run(self):
        try:
            while not self.closing.is_set():
                result = None
                try:
                    if self.runner and self.runner.proc.poll() is not None:
                        raise RuntimeError("SUMO exited unexpectedly")
                    delay = self.deadline - monotonic() if self.state == "running" else .2
                    if delay <= 0:
                        self.advance()
                        self.deadline = max(self.deadline + .5 / self.speed, monotonic() + .001)
                        continue
                    name, args, result = self.commands.get(timeout=min(.2, delay))
                    if result.set_running_or_notify_cancel():
                        result.set_result(encode(self.execute(name, args)))
                except Empty:
                    continue
                except Problem as exc:
                    result.set_exception(exc)
                except Exception as exc:
                    logging.exception("Simulation failure")
                    if self.runner:
                        self.archive = self.runner.analytics
                    self.release()
                    self.state = "error"
                    fault = self.archive.r.control.engine.fault if self.archive and self.archive.r.control else None
                    message = fault.replace("_", " ").lower() if fault else type(exc).__name__
                    self.error = f"SUMO failure ({message}). Check server log and reset."
                    self.publish()
                    if result and not result.done():
                        result.set_exception(Problem(503, self.error))
        finally:
            self.release()
            while not self.commands.empty():
                _, _, result = self.commands.get_nowait()
                if result.set_running_or_notify_cancel():
                    result.set_exception(Problem(503, "Shutting down"))

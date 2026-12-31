"""Local REST controls and read-only WebSocket snapshots."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging

from junctioniq.common.catalog import validation
from . import qualified
from .research import Pair, results
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Literal

from fastapi import FastAPI, Query, Response, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .session import Problem, SCENARIOS, SPEEDS, Session

ORIGINS = [f"http://{host}:{port}" for host in ("127.0.0.1", "localhost")
           for port in (5173, 8000)]
Side = Literal["north", "east", "south", "west"]
Generation = Annotated[int, Query(ge=1)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Setup(Body):
    scenario: str = Field(default="balanced", max_length=40)
    seed: int = Field(default=42, ge=0, lt=2**31)
    duration: float = Field(default=900, ge=.5, le=3600, multiple_of=.5)
    network: Literal["extended", "legacy"] = "extended"


class LiveSetup(Setup):
    controller: str = "native"


class Comparison(Setup):
    network: Literal["extended"] = "extended"
    a: str
    b: str


class Playback(Body):
    speed: float

    @model_validator(mode="after")
    def supported(self):
        if self.speed not in SPEEDS:
            raise ValueError(f"Choose a playback speed from {SPEEDS}")
        return self


class Demand(Body):
    op: Literal["rate", "inject", "surge", "pause", "resume"]
    approach: Side
    value: int | float = Field(default=0, ge=0, le=6000)
    time_s: float | None = Field(default=None, ge=0, lt=3600, multiple_of=.5)
    duration_s: float | None = Field(default=None, gt=0, le=3600, multiple_of=.5)

    @model_validator(mode="after")
    def limits(self):
        if self.op == "inject" and (type(self.value) is not int or not 1 <= self.value <= 100):
            raise ValueError("Inject 1 to 100 whole vehicles")
        if self.op == "surge" and not 1 < self.value <= 10:
            raise ValueError("Surge multiplier must exceed 1 and be at most 10")
        if (self.duration_s is not None) != (self.op == "surge"):
            raise ValueError("Provide duration_s only and always for surges")
        if self.op == "rate" and "value" not in self.model_fields_set:
            raise ValueError("Provide vehicles per hour as value")
        if self.op in ("pause", "resume") and self.value:
            raise ValueError("Pause and resume take no rate")
        return self


@asynccontextmanager
async def lifespan(app: FastAPI):
    session = app.state.session = Session()
    session.thread.start()
    app.state.pairs = asyncio.Semaphore(2)
    try:
        # Remain accessible for diagnostics and recovery after a startup failure.
        with suppress(Problem):
            await session.call("initialize")
        yield
    finally:
        session.closing.set()
        await asyncio.to_thread(session.thread.join)


app = FastAPI(title="JunctionIQ", version="2.1", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def restrict_origin(request, call_next):
    if request.headers.get("origin") not in (None, *ORIGINS):
        return JSONResponse({"error": "Development origin denied"}, 403)
    return await call_next(request)


@app.exception_handler(Problem)
async def command_error(request, exc):
    return JSONResponse({"error": str(exc)}, exc.status)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"error": "Invalid request", "fields": [
        {"field": e["loc"], "message": e["msg"]} for e in exc.errors()]}, 422)


async def dispatch(command, **args):
    content = await app.state.session.call(command, **args)
    return Response(content, media_type="application/json", headers={"Cache-Control": "no-store"})


@app.get("/health")
async def health():
    session = app.state.session
    ok = session.thread.is_alive() and not session.closing.is_set()
    return JSONResponse({"worker_alive": ok, "version": "2.1"}, 200 if ok else 503)


@app.get("/scenarios")
def scenarios():
    return dict(scenarios=SCENARIOS, validation=validation(),
                controllers=qualified.catalog(), speeds=SPEEDS, networks=["extended", "legacy"], step_s=.5)


@app.get("/simulation/{resource}")
async def simulation(resource: Literal["status", "config", "events"]):
    return await dispatch(resource)


@app.post("/simulation/initialize")
async def initialize(generation: Generation, body: LiveSetup):
    return await dispatch("initialize", generation=generation, **body.model_dump())


@app.post("/simulation/speed")
async def speed(generation: Generation, body: Playback):
    return await dispatch("speed", generation=generation, speed=body.speed)


@app.post("/simulation/events")
async def demand(generation: Generation, body: Demand):
    return await dispatch("event", generation=generation, **body.model_dump())


@app.post("/simulation/{action}")
async def control(generation: Generation, action: Literal[
        "start", "pause", "resume", "step", "reset", "restart", "stop"]):
    return await dispatch(action, generation=generation)


@app.get("/analytics/group")
async def group(generation: int | None = None, approach: Side | None = None,
                lane: Annotated[str | None, Query(pattern=r"^(north|east|south|west)_in_[012]$")] = None,
                movement: Literal["left", "straight", "right", "uturn"] | None = None,
                type: Literal["car", "motorcycle", "auto", "bus", "truck"] | None = None):
    if lane and approach and not lane.startswith(approach):
        raise Problem(422, "Lane and approach disagree")
    filters = dict(approach=approach, lane=lane, movement=movement, type=type)
    filters["generation"] = generation
    return await dispatch("group", **{k: v for k, v in filters.items() if v is not None})


@app.get("/analytics")
async def analytics():
    return await dispatch("analytics")


@app.get("/analytics/view")
async def view(generation: Generation, dimension: Literal["approach", "lane", "movement", "type", "fairness"]):
    return await dispatch("view", generation=generation, dimension=dimension)


@app.get("/analytics/report")
async def report(generation: Generation):
    return await dispatch("report", generation=generation)


@app.get("/analytics/series")
async def series(generation: Generation, after: Annotated[float, Query(ge=0, le=3600)] = 0):
    return await dispatch("series", generation=generation, after=after)


@app.get("/analytics/decisions")
async def decisions(generation: Generation, kind: Literal[
        "all", "changes", "extensions", "fairness", "safety", "sensor"] = "all",
        before: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 30):
    return await dispatch("decisions", generation=generation, kind=kind, before=before, limit=limit)


@app.get("/benchmarks")
def benchmarks():
    try:
        return dict(results(), qualification=qualified.QUALIFICATION)
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return dict(rows=[], qualification=qualified.QUALIFICATION, error="Full matched results unavailable or invalid.")


@app.get("/analytics/{resource}")
async def metrics(resource: Literal["summary", "history"]):
    return await dispatch(resource)


@app.get("/vehicles/{vehicle_id}")
async def inspect(vehicle_id: str, generation: int | None = None):
    if generation is not None:
        return await dispatch("vehicle", vehicle_id=vehicle_id, generation=generation)
    return await dispatch("vehicle", vehicle_id=vehicle_id)


async def stream(socket: WebSocket, session: Session):
    # The shared latest tuple is a single-slot mailbox. A blocked send holds
    # at most one additional immutable batch, with no per-client backlog.
    cursor = 0
    while True:
        for seq, text in session.latest:
            if seq > cursor:
                await asyncio.wait_for(socket.send_text(text), timeout=5)
                cursor = seq
        if not session.latest or session.latest[-1][0] == cursor:
            await session.changed.wait()


@app.websocket("/ws")
async def live(socket: WebSocket):
    if socket.headers.get("origin") not in (None, *ORIGINS):
        await socket.close(code=1008)
        return
    await socket.accept()
    sender = asyncio.create_task(stream(socket, app.state.session))
    receiver = asyncio.create_task(socket.receive())
    try:
        done, _ = await asyncio.wait([sender, receiver], return_when=asyncio.FIRST_COMPLETED)
        if sender in done:
            await sender
        elif receiver.result()["type"] != "websocket.disconnect":
            await socket.close(code=1008, reason="Read-only stream")
    except (WebSocketDisconnect, OSError, TimeoutError):
        pass
    finally:
        sender.cancel()
        receiver.cancel()
        await asyncio.gather(sender, receiver, return_exceptions=True)


@app.websocket("/compare")
async def compare(socket: WebSocket):
    if socket.headers.get("origin") not in (None, *ORIGINS) or app.state.pairs.locked():
        await socket.close(code=1008)
        return
    async with app.state.pairs:
        await socket.accept()
        pair = Pair()
        worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="matched")
        submit = asyncio.get_running_loop().run_in_executor
        try:
            args = Comparison.model_validate(await asyncio.wait_for(socket.receive_json(), 15))
            frame = await submit(worker, pair.start, args.scenario, args.seed, args.duration, args.a, args.b)
            while True:
                await asyncio.wait_for(socket.send_text(frame), 5)
                if (pair.seq-1)*.5 >= args.duration:
                    await socket.close()
                    return
                if await asyncio.wait_for(socket.receive_text(), 600) != "step":
                    raise ValueError("Expected step")
                frame = await submit(worker, pair.snapshot)
        except (WebSocketDisconnect, OSError):
            pass
        except qualified.Unavailable as exc:
            with suppress(RuntimeError, OSError):
                await socket.close(code=1008, reason=str(exc))
        except (TimeoutError, ValueError):
            with suppress(RuntimeError, OSError):
                await socket.close(code=1008, reason="Invalid comparison or idle timeout")
        except Exception:
            logging.exception("Comparison failed")
            with suppress(RuntimeError, OSError):
                await socket.close(code=1011, reason="Comparison failed")
        finally:
            try:
                await asyncio.shield(submit(worker, pair.close))
            finally:
                worker.shutdown(wait=False)

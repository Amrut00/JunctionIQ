"""Real loopback benchmark with one uncompressed WebSocket reader."""
from collections import defaultdict
from contextlib import contextmanager
import json
import socket
from statistics import mean
from threading import Thread
from time import monotonic, sleep
from urllib.request import build_opener, ProxyHandler, Request

import uvicorn
from websockets.sync.client import connect

from junctioniq.api.main import app
from junctioniq.api.session import configuration
from junctioniq.simulation.runner import Runner


class Client:
    def __init__(self, port):
        self.host = f"127.0.0.1:{port}"

    def request(self, path, body=None, generation=None, headers=None):
        url = f"http://{self.host}/{path}"
        if generation is not None:
            url += f"?generation={generation}"
        request = Request(url, data=None if body is None else json.dumps(body).encode(),
                          headers={"Content-Type": "application/json", **(headers or {})},
                          method="GET" if generation is None else "POST")
        with build_opener(ProxyHandler({})).open(request, timeout=30) as response:
            return json.load(response)

    def post(self, action, generation, **body):
        return self.request("simulation/" + action, body or None, generation)

    def connect(self, **kwargs):
        return connect(f"ws://{self.host}/ws", compression=None, proxy=None, **kwargs)


@contextmanager
def server():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        client = Client(sock.getsockname()[1])
        config = uvicorn.Config(app, log_level="warning", ws="websockets-sansio",
                                timeout_graceful_shutdown=5)
        service = uvicorn.Server(config)
        thread = Thread(target=service.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            deadline = monotonic() + 45
            while not service.started:
                if not thread.is_alive() or monotonic() > deadline:
                    raise RuntimeError("Uvicorn startup failed")
                sleep(.01)
            yield client
        finally:
            service.should_exit = True
            thread.join(45)
            if thread.is_alive():
                raise RuntimeError("Uvicorn did not shut down")


def measure(client, scenario, duration=180, speed=20):
    options = dict(scenario=scenario, seed=42, duration=duration)
    with Runner(scenario=configuration(**options)) as direct:
        direct.step(int(duration * 2))
        expected = direct.metrics.summary()
    previous = client.request("simulation/status")["generation"]
    gen = client.post("initialize", previous, **options)["generation"]
    client.post("speed", gen, speed=speed)
    sizes = defaultdict(list)
    with client.connect() as ws:
        for kind in ("static", "analytics", "frame"):
            raw = ws.recv(timeout=5)
            msg = json.loads(raw)
            assert msg["kind"] == kind and msg["generation"] == gen
            if kind == "static":
                sizes[kind].append(len(raw.encode()))
        last = msg["data"]["frame"]
        begin = monotonic()
        client.post("start", gen)
        dropped = 0
        while True:
            raw = ws.recv(timeout=5)
            msg = json.loads(raw)
            kind, data = msg["kind"], msg["data"]
            sizes[kind].append(len(raw.encode()))
            if kind == "frame":
                dropped += data["frame"] - last - 1
                last = data["frame"]
                if data["state"] == "finished":
                    break
            elif kind != "analytics":
                raise RuntimeError(data)
        wall = monotonic() - begin
    actual = client.request("analytics/summary")
    if actual != expected:
        raise AssertionError((actual, expected))
    return dict(scenario=scenario, duration=duration, target=speed, wall_s=round(wall, 3),
                achieved=round(duration / wall, 3), dropped=dropped, crossed=actual["crossed"],
                bytes_mean={k:round(mean(v)) for k,v in sizes.items()},
                count={k:len(v) for k,v in sizes.items()},
                hz={k:round(len(sizes[k])/wall, 2) for k in ("frame", "analytics")})


if __name__ == "__main__":
    with server() as client:
        for scenario in ("balanced", "heavy", "uturn_heavy"):
            print(json.dumps(measure(client, scenario)), flush=True)

"""Scenario presets and explicit diagnostic demand for live sessions and pairs."""
from .demand import load, presets
from .four_way import demand, vehicle

PROFILES = (*presets(), "uturn_heavy", "single", "isolated", "reversal")


def profile(name: str, seed: int, duration: float):
    if name not in PROFILES:
        raise ValueError(name)
    options = dict(network="extended", seed=seed, duration=duration, name=name)
    if name == "uturn_heavy":
        options.update(rate_per_hour=420, turns=dict(left=.1, straight=.15, right=.25, uturn=.5))
    if name in ("single", "isolated"):
        options.update(rate_per_hour=0, rates={"north": 1500})
    if name == "reversal":
        options.update(rate_per_hour=0, segments=[
            dict(side=s, start=a, end=min(b, duration), rate=1200)
            for s, a, b in [("north", 0, 450), ("south", 450, duration)] if duration > a])
    cfg = load(name if name in presets() else "balanced", **options)
    routes = demand(cfg)
    if name == "isolated":
        for t in range(60, int(duration)+1, 120):
            if t < duration:
                routes.append(vehicle("west", 1, "car", t, f"isolated_{t}"))
        routes[:] = sorted(routes, key=lambda v: float(v.get("depart")))
    return cfg, routes

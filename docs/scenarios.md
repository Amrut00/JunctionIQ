# Synthetic demand and fixed-time measurements

This guide describes legacy replay. All nine presets also accept [extended configuration](extended.md) with a separate 116 s program, five vehicle types and four turn weights. Keep [extended measurements](extended-results.md) separate from the baseline below.

These are development experiments on one simulated left-hand intersection. No parameters were fitted to Indian traffic counts. The static 104 s cycle, lanes, 0.5 s step and vehicle definitions remain unchanged.

## Presets

[Preset overrides](../scenarios/four_way/presets.json) extend [balanced defaults](../scenarios/four_way/balanced.json). Rates are vehicles per hour per approach. The default seed is 42 and duration is 900 s.

| Name | Rates and direction |
|---|---|
| low | 80 each |
| balanced | 300 each |
| heavy | 960 each |
| directional_imbalance | North 900, others 180 |
| morning_rush | North 360, 900, 360 in consecutive 300 s blocks, others 240 |
| evening_rush | South 360, 900, 360 in consecutive 300 s blocks, others 240 |
| sudden_surge | 300 each, north at 1,200 during [300, 600) s |
| near_saturation | 560 each |
| mixed_traffic | 300 each with 35% cars, 40% motorcycles, 10% buses and 15% trucks |

The other presets use 55%, 30%, 5%, 10% respectively. Default left, straight and right probabilities are 20%, 60%, 20%. Rush presets have equal expected network demand. Random realized counts can differ. The dominant direction is configurable for the four asymmetric presets.

## Configuration and replay

Use a preset name, a Python dictionary or a pathlib.Path to a JSON object. For example, save this synthetic configuration in outputs/custom.json and pass `--config outputs/custom.json` to the live command.

```json
{
  "name": "custom",
  "duration": 900,
  "seed": 123,
  "multiplier": 1.1,
  "rate_per_hour": 250,
  "rates": {"north": 520, "west": 0},
  "turns_by_side": {"north": {"left": 0.1, "straight": 0.7, "right": 0.2}},
  "segments": [{"side": "east", "start": 120, "end": 240, "rate": 650}]
}
```

A named preset resolves dominant aliases before validation. Its time blocks clip to a shorter horizon and revert to base rates after their final end. Custom blocks must fit within the duration. Top-level overrides replace fields. Directional rates override the common base, and a segment replaces the directional rate for its half-open interval. The global multiplier applies last. Zero is valid for rates and multiplier. Blocks on one side cannot overlap. Duration and boundaries must lie on the half-second grid. Seeds are integers in [0, 2³¹). Supply complete probability maps for turns, each turns_by_side entry and mix. Rates, multiplier and probabilities must be finite and nonnegative.

```python
from junctioniq.simulation.demand import load
from junctioniq.simulation.four_way import demand
from junctioniq.simulation.runner import Runner

cfg = load("sudden_surge", dominant="west", seed=123)
schedule = demand(cfg)
with Runner(scenario=cfg, routes=schedule) as a, Runner(scenario=cfg, routes=schedule) as b:
    a.step(200)
    b.step(200)
    assert a.observation == b.observation
    a.reset(scenario="heavy", seed=777)
```

Explicit routes take precedence and are copied for each run. A seed-only reset keeps explicit routes and changes SUMO's seed. Selecting a new preset clears those routes and uses that preset's defaults unless overridden. The simulation can continue past demand end to drain. Completion checks include the last requested departure, even when no vehicles are currently present. The controller receives only the current observation.

Each constant-rate segment restarts exponential interarrival sampling with mean 3,600/rate seconds. Zero-rate segments generate no arrivals. Continuous event times are floored once to the half-second grid. Equal timestamps are allowed. SUMO controls actual insertion. Schedules are sorted before launch.

For constant 300 vph approaches up to 900 s the generator replays the original 900 s random draws in clockwise order and retains the requested prefix. It advances the same reference draws for every side even when that side is overridden. This preserves unaffected IDs and the original balanced schedules. For other profiles each side uses a separate Python random stream keyed by seed and direction. Changing a profile can change its own earlier draws. Mixed traffic and balanced share IDs, departure times and turning lanes. The five 900 s balanced XML schedules matched their Phase 1.2 hashes.

## Capacity experiment

Run `python -m benchmarks.capacity` using the project interpreter. The temporary calibration uses seeds 71, 83 and 97, 1,500 vph on each approach, equal movement shares and the standard vehicle mix. Two warm-up cycles precede eight measured cycles per seed. The 96 approach services cover four directions. The output in outputs/capacity.json records each approach at its own green start, at green end and after the six seconds of yellow and clearance.

Count exits onto outgoing lanes. A vehicle entering late in green may only exit during clearance. The table selects movement services with a halted queue at both green boundaries. This is a proxy for persistent backlog. Other services can have moving traffic and are excluded from this estimate. No calibration lane was empty at green end.

| Movement | Selected / 96 | Exits during 20 s green | Exits including clearance | Effective veh/h |
|---|---:|---:|---:|---:|
| Left | 82 | 8.110 | 9.646 | 333.91 |
| Straight | 81 | 7.346 | 9.914 | 343.16 |
| Right | 72 | 7.542 | 9.889 | 342.31 |

Effective rates multiply mean exits per service by 3,600/104. All-service throughput including all lanes was 1,031.25 north, 1,019.71 east, 1,035.58 south and 1,003.85 west, averaging 1,022.60 vph per approach. Mean queue at green start rose from 53.42 to 117 vehicles per approach between measured cycles 3 and 10. Mean pending rose from 0.25 to 43.

The original preliminary generator gave 341.94 straight vph. The final independent streams gave 343.16. With a dedicated straight lane taking 60% of demand, 343.16 / 0.60 suggests about 572 vph per approach before that lane saturates. At 560 the expected straight load is 336 vph. At 960 it is 576 vph while each turn receives 192 vph. Turns can therefore be demand-limited while the straight queue spills back. The equal-share aggregate is not a general capacity guarantee.

## Development baseline

Run `python -m benchmarks.baseline --workers 3` with the project interpreter. Each case starts empty at time zero. The 45 runs use seeds 42, 123, 2026, 777 and 999. Keep other unseen seeds for final evaluation. The fixed-time program is the only controller. No inference about adaptive policy performance is possible.

Per-run JSON in outputs/baseline includes resolved inputs, totals, direction records, separate drainage and times. The [primary CSV](fixed-time.csv) reports unweighted means and sample standard deviations across the five runs of each preset. Within each run, waits use all inserted vehicles and travel times use completed trips. Percentiles are computed within runs before averaging. See [metric definitions](runner.md). Wall time covers stepping and intermediate checks, excluding startup, shutdown and the native replay. Three concurrent workers shared the machine.

| Scenario | Mean crossings/h | Mean queue | Mean stopped s/inserted | Inclusive s/due ± sample SD | Mean pending |
|---|---:|---:|---:|---:|---:|
| low | 283.2 | 2.41 | 28.90 | 28.91 ± 3.28 | 0 |
| balanced | 1119.2 | 10.22 | 30.68 | 30.76 ± 1.81 | 0 |
| heavy | 2690.4 | 82.82 | 87.14 | 99.42 ± 7.85 | 94.8 |
| directional_imbalance | 1136.0 | 23.95 | 63.74 | 73.06 ± 7.72 | 16.4 |
| morning_rush | 1126.4 | 13.78 | 40.44 | 40.56 ± 3.94 | 0 |
| evening_rush | 1127.2 | 13.65 | 39.87 | 39.95 ± 4.30 | 0.2 |
| sudden_surge | 1330.4 | 20.10 | 49.51 | 50.11 ± 7.72 | 0 |
| near_saturation | 1993.6 | 24.43 | 39.94 | 40.10 ± 2.57 | 0.2 |
| mixed_traffic | 1117.6 | 10.37 | 31.15 | 31.22 ± 1.79 | 0.2 |

Conservation was checked every 100 s and against a native SUMO replay at 900 s. All primary and replay runs recorded zero collisions, teleports and emergency braking. Network queues cover the whole incoming road, while a controller sees only the nearest 100 m. Pending vehicles are outside both. In heavy traffic the mean realized insertion delay total was 11,525 vehicle-seconds and the waiting-to-insert population had accrued another 8,523.7 vehicle-seconds.

### Separate drainage

The native replay uses the same schedule with no further demand after 900 s. [Drainage CSV](drainage.csv) reports the 1,200 s endpoint. All five heavy runs retained vehicles, averaging 125.2 active and 11.8 pending. Directional imbalance retained 25.2 active and 1.2 pending on average. One surge run retained five active vehicles. The other six presets cleared in all runs. These are bounded observations, not estimates of eventual trip times.

### Performance and limits

In a separate serial check over 900 s with balanced seeds 42, 123 and 2026, simulation-only stepping averaged 0.1922 wall seconds and observation plus metrics averaged 0.8939 seconds. Startup and file export were excluded. These timings include the existing TraCI instrumentation. They do not isolate the incremental cost of the new demand code. Timing varies with machine load. These short synthetic experiments cannot establish real-world traffic capacity.

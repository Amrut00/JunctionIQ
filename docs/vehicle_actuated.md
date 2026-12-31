# Phase 3.2 · V3 — Traffic Responsive

The three-second policy reduced mean delay per due vehicle on 10 of 13 profiles compared with native fixed time. Heavy, near-saturation and U-turn-heavy demand got worse. These are development measurements on a synthetic junction. Select Vehicle Actuated in the [dashboard](dashboard.md) to run this policy.

See the [Phase 3.3 comparison](adaptive_controller.md) for a replay of the three main arms against pressure and delay control.

## Reproduction

Run from the repository root with the [local environment](../README.md). The GUI run prints policy and supervisor reasons and 30-second summaries. Omit `--gui` for headless operation. Speed is a playback multiplier.

```powershell
.\.venv\Scripts\python.exe -m junctioniq.simulation.actuated --gui --scenario isolated --seed 42 --duration 120 --speed 20 --gap 3
.\.venv\Scripts\python.exe -m benchmarks.actuated --workers 3
.\.venv\Scripts\python.exe -m benchmarks.safety
```

The benchmark replaces three local tables in `outputs/actuated/`. Adding `--scenario balanced` limits all three to that profile. Keep these generated files out of Git.

| Table | Contents for a full run |
| --- | --- |
| metrics.csv | 470 rows with demand hash and all measurements by profile, seed, controller and side (total, north, east, south, west) |
| differences.csv | 13,328 matched metric comparisons with native, measured value, signed difference and percentage |
| comparison.csv | 2,548 scenario, side and metric combinations with equal-weight seed means for every available arm and changes from native |

For each change use measured minus native, divided by native times 100 for percentages. Summary percentages use the two means before rounding. An undefined metric, missing arm or absent seed value leaves that comparison blank. A zero baseline still permits absolute differences. Latency, stage changes and global safety events apply to the junction. Native has no Python policy, supervisor latency or override count.

## What the controller sees

The [observer](../junctioniq/simulation/observations.py) samples each 0.5 s across all three lanes of each 279.5 m approach. Distance uses the front of a vehicle relative to the incoming lane end. The public 100 m zone supplies counts, lane counts and queues, speed, queue extent, observed waits and arrival rates. A nonzero count registers a call. The optional aggregate `Approach.detection` adds two shorter zones.

- Within 40 m, a newly observed entry updates the last passage timestamp. The observer compares membership against the previous sample across lanes. Remaining inside or changing lane does not renew the pulse. At 50 km/h, 40 m takes about 2.9 s to traverse.
- Within 15 m, every sample updates near presence and, when occupied, the last near timestamp. This covers about 1.1 s of free travel and also detects stopped fronts.

A missing timestamp means no such activity yet. Coverage shorter than 40 m leaves detection unavailable. Only the observer uses identities. The policy cannot see future demand, identities, destinations or turn choices. The 30 s arrival rate never stands in for occupancy. Queue length helps explain holds. Lane and speed fields remain available without weighting the phase choice.

## Decisions and execution

A fresh [VehicleActuated](../junctioniq/controllers/actuated.py) is created by the runner factory on each start or reset. Every five seconds it reads the actual green and elapsed time. It never writes to TraCI.

1. Hold through transitions. With no other call, rest on the current green even if empty. This avoids paying at least nine seconds for an unnecessary change.
2. With competition, hold until 10 s of green have elapsed. Hold while near presence continues or the latest near or passage sample since green began is less than the configured gap ago. With no such sample, measure from green onset.
3. At gap expiry request the first occupied successor in circular north, east, south, west order. For example, north goes directly to south when east and west are empty. A distant vehicle can call a phase but cannot perpetually renew its green.
4. The [independent supervisor](controller_design.md) handles rejection, the 45 s competing limit, 90 s observed demand-bearing red target, 3 s yellow, at least 6 s all-red and rear clearance. It can intervene between decisions. Missing or inconsistent detector data triggers sensor fallback. The next proposal follows observed execution, including any extensions or overrides.

The gap defaults to 3 s and must be positive and aligned to the simulation step. With five-second decisions, expiry can precede the next proposal by up to 4.5 s on this grid. Intervening activity can renew the timer. A gap is never a guaranteed switch time.

The policy retains its latest explanation. The engine keeps up to 4,096 events. Policy details include time, actual approach, elapsed green, demand, competitors, skipped directions, near count, activity time, gap, request, reason and text. The enclosing event distinguishes execution, stage, override and supervisor reason. Interventions can occur without a proposal.

## Matched experiment

SUMO, TraCI and sumolib 1.29.0, extended network, seeds 42 and 123, 900 s (1,800 steps), no warm-up or drain. Each of 26 cases generates one route XML with types, routes and departure times before any run. Each arm receives a fresh parse of the same bytes with the same simulation settings and seed. The harness checks schedule integrity and SHA-256 matching. Actual insertion can depend on congestion. Unseen seeds remain reserved for Phase 5.

- V1 — Fixed Timer runs the unchanged 20/3/6 s program in fixed order.
- V2 — Smart Cyclic requests the next occupied direction at the first decision at or after 20 s of green when competition exists. It shares the interlocks, skipping and rest behavior with actuation. Comparing these two arms helps isolate green timing. The cyclic versus native difference also includes skipping and decision cadence.
- V3 — Traffic Responsive uses one 3 s setting everywhere. Additional 2 s and 4 s arms cover four profiles, giving 94 runs overall.

The nine [presets](scenarios.md) are supplemented by U-turn heavy (420 vehicles/h per approach with 50% U-turns), single (1,500/h north), isolated (same plus one west straight car every 120 s starting at 60 s), and reversal (1,200/h north until 450 s, then south at the same rate).

### Delay and completed crossings

N, C and A denote V1 — Fixed Timer, V2 — Smart Cyclic and V3 — Traffic Responsive. Delay in seconds per due vehicle is (cumulative stopped vehicle-seconds across all inserted vehicles + pending vehicle-seconds) / due. The pending integral includes realized insertion delay and the elapsed delay of still-pending vehicles exactly once. Moving time loss is excluded. Counts are averages across two runs. Changes compare A with N.

| Profile | N delay | C delay | A delay | Δ s | Δ delay | N crossed | C crossed | A crossed | Δ crossed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Low | 37.54 | 27.15 | 17.40 | −20.14 | −53.66% | 66.5 | 66.5 | 68.5 | +3.01% |
| Balanced | 36.63 | 35.17 | 33.39 | −3.24 | −8.85% | 285.5 | 288 | 290 | +1.58% |
| Heavy | 111.28 | 117.03 | 116.41 | +5.13 | +4.61% | 632.5 | 628 | 626.5 | −0.95% |
| Directional imbalance | 89.21 | 73.75 | 32.92 | −56.29 | −63.09% | 274 | 288.5 | 333.5 | +21.72% |
| Morning rush | 44.97 | 42.87 | 31.78 | −13.19 | −29.34% | 259 | 263 | 266 | +2.70% |
| Evening rush | 45.68 | 44.82 | 30.97 | −14.71 | −32.21% | 272.5 | 274 | 281.5 | +3.30% |
| Sudden surge | 53.02 | 57.14 | 38.29 | −14.73 | −27.78% | 319 | 321 | 332 | +4.08% |
| Near saturation | 51.53 | 50.37 | 56.69 | +5.15 | +10.00% | 470 | 472.5 | 468 | −0.43% |
| Mixed traffic | 36.79 | 35.91 | 33.51 | −3.28 | −8.92% | 285.5 | 286 | 287.5 | +0.70% |
| U-turn heavy | 81.53 | 86.35 | 84.61 | +3.07 | +3.77% | 310 | 306 | 306 | −1.29% |
| Single | 202.39 | 0.39 | 0.39 | −202.00 | −99.81% | 190.5 | 356 | 356 | +86.88% |
| Isolated | 196.09 | 5.82 | 2.97 | −193.13 | −98.49% | 196 | 363 | 363 | +85.20% |
| Reversal | 114.72 | 1.47 | 0.94 | −113.78 | −99.18% | 240 | 299 | 299 | +24.58% |

### What changed

Low traffic used less empty green (339 to 297.25 s), yet stage changes rose from 93 to 109.5 and yellow plus clearance grew from 279 to 328.5 s. With only north demand both supervised arms eliminated all 93 changes. Skipping and resting account for much of the benefit in the synthetic extremes.

In directional imbalance the north delay fell from 117.49 to 30.06 s and west from 38.38 to 34.61 s. East rose from 40.16 to 42.96 s and south from 31.20 to 37.46 s. In the isolated case all seven west cars per seed crossed in each main arm. West maximum observed red averaged 12.5 s under native and 9 s under actuation.

Heavy demand left 80 pending instead of 77. Pending vehicle-seconds rose from 15,646 to 17,104 and south delay from 92.50 to 117.71 s. Vehicles missing at least two greens increased from 178.5 to 204.5 under heavy demand and 53 to 66.5 under U-turn-heavy demand. Zone misses increased from 50.5 to 101 near saturation. An approach can receive timely green while individual vehicles remain blocked.

| Delay per due vehicle | 2 s | 3 s | 4 s |
| --- | ---: | ---: | ---: |
| Low | 17.370 | 17.395 | 17.438 |
| Balanced | 31.218 | 33.388 | 34.151 |
| Heavy | 115.729 | 116.412 | 116.412 |
| Directional imbalance | 32.328 | 32.923 | 33.645 |

The shorter gap gave the lowest mean in this small subset. The shared 3 s starting point remains unchanged. Two development seeds and a quantized decision clock give limited evidence for generalization.

### Reading the full tables

See [metrics](metrics.md) and [runner populations](runner.md). Departed means inserted. Unfinished includes pending and all active vehicles. Throughput scales crossings to vehicles per hour. Wait statistics include active vehicles. Threshold counts use strict exceedance. Maximum insertion delay covers actual insertions. Queue integrals cover full incoming lanes. Misses count green opportunities, zone misses restrict the starting cohort to detector coverage and repeated misses count distinct vehicles. Residence includes censored approaches. Green utilization uses observed traffic presence as a proxy for use. Completed green duration excludes unfinished phases. Changes count stage edges and transition seconds belong to the outgoing approach.

### Safety and limits

Across 94 runs there were no collisions, teleports, uncleared handovers or unaccounted vehicles. No supervised run fell back or exceeded 90 s of continuous observed demand-bearing red. The main actuated arm recorded 295 fairness overrides and supervised cyclic 382. Native reached 93 s with 459 excursions above the experimental target. The same observer counts each excursion once. Full-approach demand red is reported separately from the 100 m service clock.

The [Phase 3.1 matrix](safety_validation.md) again verified 81 releases and 256 changes across 22 runs with minimum timings of 10/3/6 s and no target misses. Native seed 42 retained 259 balanced, 649 heavy, 265 directional imbalance and 309 U-turn-heavy crossings.

Mean policy time was 13.90 µs per call for actuation and 2.43 µs for cyclic. Engine time including policy and logging averaged 61.30 and 59.05 µs per tick respectively, excluding TraCI. Three local workers shared CPU resources. Timings vary by machine and load.

Queues beyond 100 m are invisible to the policy. Stop-and-go motion, slow vehicles between zones and saturation can obscure useful gaps. Persistent presence does not prove discharge. The aggregate cannot distinguish a blocked shared right/U-turn lane or locate the rear of a bus. Independent clearance and service checks remain essential. These experiments provide no field validation.

## Research basis

- [FHWA Signal Timing Manual, chapter 5](https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter5.htm) describes minimum green, passage time and maximum green.
- [IIT Bombay, Vehicle Actuated Signals](https://www.civil.iitb.ac.in/tvm/nptel/576_VAS.html) provides background on detection and extension.
- [SUMO traffic lights](https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html) and [TraCI signal changes](https://sumo.dlr.de/docs/TraCI/Change_Traffic_Lights_State.html) describe program and phase control. JunctionIQ uses its own supervised proposals. Detector positions and timings are experimental choices.

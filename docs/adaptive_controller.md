# Phase 3.3 · V4 — Adaptive Priority

[V4 — Adaptive Priority](../junctioniq/controllers/adaptive.py) is an offline, deterministic, pressure-inspired heuristic. It compares occupied approaches even when every approach has continuous traffic. The runner and [dashboard](dashboard.md) default to native fixed time. Choose Pressure & Delay Adaptive to inspect this policy live.

## Reproduce

Use the [project environment](../README.md). The GUI prints executed changes and a traffic summary every 30 simulated seconds. Add `--trace` for JSON records or omit `--gui` for headless playback.

```powershell
.\.venv\Scripts\python.exe -m junctioniq.simulation.adaptive --gui --scenario heavy --seed 42 --duration 120 --speed 20 --trace
.\.venv\Scripts\python.exe -m benchmarks.adaptive --workers 4
.\.venv\Scripts\python.exe -m benchmarks.safety
```

## Research and scope

- [Varaiya, Max pressure control of a network of signalized intersections](https://www.sciencedirect.com/science/article/pii/S0968090X13001782) scores stages using movement service rates and differential queues. A typical weight subtracts the turn-weighted downstream queues from the upstream movement queue. Here we lack movement demand, downstream receiving capacity and calibrated movement service rates. We use incoming lane and approach queues only. Classical Max-Pressure stability and throughput guarantees do not transfer.
- [Wu et al., Delay-Based Traffic Signal Control](https://escholarship.org/uc/item/2bz462g4) examine the delay of traffic that receives little priority under queue scheduling. We combine observed waiting and unserved presence. These aggregate samples cannot reconstruct individual cumulative delays or the paper's vehicle-level rule.
- [Throughput-Optimal Scheduling for Multi-Hop Networked Transportation Systems With Switch-Over Delay](https://arxiv.org/abs/1701.03991) motivates a bias towards the current schedule. We use a bounded switching threshold and a clearance recovery interval. Neither reproduces the paper's proof or scheduling process.
- [FHWA Signal Timing Manual, chapter 5](https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter5.htm) motivates separating minimum service, detector activity and maximum competing green. Our numbers are experimental settings for this junction.

## Detector contract

The [observer](../junctioniq/simulation/observations.py) updates optional [Flow](../junctioniq/common/observations.py) fields every 0.5 s using simulation timestamps. Each new runner gets fresh histories. The controller sees aggregates only, including the existing [100 m coverage, 40 m passage and 15 m presence](vehicle_actuated.md). It never receives identities, route or turn information, future departures, pending insertion counts, seeds or profile names.

- **Discharge.** Match a front within 15 m on the preceding sample to an internal junction lane on this sample inside the observer. Count once on entry. A disappearing detection, lane change or shrinking queue alone gives no credit. The trailing 10 s count divided by min(10, elapsed simulation time) gives vehicles/s. Age is null before first discharge. A front crossing does not establish rear clearance or successful exit. Missed samples can hide a crossing.
- **Productivity.** During actual green, count the duration of a run starting with a crossing sample, continuing while successive gaps stay below 5 s. Reset off green or when that gap expires. Independently accumulate uninterrupted near presence during green without a crossing. Flow takes precedence, then possible blockage at 15 s idle, startup before 10 s, otherwise pause if near or open. These describe evidence. Slow vehicles can pause, a shared lane can be blocked, and neither a particular vehicle type nor a turn can be inferred. No blockage deduction is applied.
- **Saturation.** Flag any stopped queue whose estimated rear extent reaches 90% of coverage. Track consecutive flagged duration and clear on loss of evidence. Even a single long vehicle near the boundary can trigger it. Counts are limited to visible traffic, with no extrapolation beyond the boundary.
- **Age.** Demand age accumulates across consecutive occupied samples, regardless of movement. Time since service resets on green. Demand-bearing red accumulates while presence persists on red, resetting on absence or non-red. This local estimate supports priority. The supervisor maintains its own authoritative clock.

## Exact rule

Let C(x) clamp to [0,1]. Times below are seconds, distances metres, speed m/s and counts vehicles. Use the frozen, validated AdaptiveConfig defaults in every profile. All numerical scales are engineering starting points.

1. **Pressure.** For stopped count q and maximum stopped lane count l, B = 0.75 C(q/18) + 0.25 C(l/9). P = B + (1−B) 0.15 C(saturation duration/10). The 18-vehicle reference corresponds to six per lane, with a smaller allowance for concentration around nine in a single lane. These are scales, not capacities. A sustained boundary flag can use at most 15% of the remaining headroom.
2. **Urgency.** U = C(max(0.4 mean wait + 0.6 maximum wait, min(time since service, demand age))/90). Wait samples are current observed stopping times. The maximum gives extra weight to long waits. The second term survives creeping and caps deprivation by observed presence. Taking the larger signal avoids adding two estimates of the same delay.
3. **Short horizon.** H = 10 (configurable from 5 to 15). Let M = (visible count − q) C(mean speed × H / coverage). A = min(entries in trailing 30 s, measured vehicles/hour × H / 3600). G = H × change in q per second over the last 10 s or available shorter history. R = 1 if a 40 m passage occurred within 3 s and there is moving traffic, otherwise 0. F = C(max(M,A,G,R)/6) for occupied approaches, zero otherwise. Six vehicles represent a small platoon. These competing indicators provide a bounded trend estimate. They are never summed into the measured queue. The same vehicles can affect multiple signals. Stop-and-go waves and startup bias limit predictive value.
4. **Score.** S = 0.55 P + 0.35 U + 0.10 F. Queue pressure carries the largest share, urgency can outweigh a modest queue advantage, and the uncertain forecast is limited to one tenth. Empty directions cannot win. Score ties follow circular north, east, south, west order after the actual green.
5. **Slack.** For each rival, remaining time = 90 − observed demand-bearing red. Let L be the smallest remaining time minus the 9 s normal intergreen. When L ≤ 19 (one other 10 s minimum plus intergreen), prioritize that earliest rival. At L ≤ 5 request it before another decision interval elapses. This estimates the earliest normal release and cannot predict clearance extensions or resolve every competing deadline.
6. **Switching.** With traffic on the green, D = C(discharge rate / 0.6) while flowing and zero otherwise. The scale corresponds to three observed fronts in one decision interval. Start with T = (0.25 + 0.25 D) × 9/(9+5). While elapsed green is below 2 × 9 s and there is flow or near presence, set T = 1. Multiply T by C(L/19). This protects a starting platoon for up to two clearance costs while allowing deadline pressure to remove the bias. An empty current approach has zero penalty. Recovery is a preference and adds no mandatory timing.

```text
every 5 s, using the executed signal and current observations
    reject missing or invalid detector data into supervisor fallback
    compute all four scores and record their components
    hold during transitions, minimum green or absence of competing demand
    choose highest occupied rival, subject to the earliest deadline rule
    request rival if due, current empty, or rival score − current score > T
    otherwise hold
```

Only the [safety engine](controller_design.md) authorizes actions. It independently applies 10 s minimum green, 45 s competing cap, 3 s yellow, 6 s minimum all-red, verified clearance and service reservations. Proposals do not update assumed phase state. The latest policy detail and the engine's bounded 4,096-event history separate scores, explanation, proposed action, actual execution, reservations and overrides.

## Experiment design

Use the [unchanged Phase 3.2 profiles, input generation and measurements](vehicle_actuated.md). SUMO, TraCI and sumolib 1.29.0, extended network, seeds 42 and 123, 900 s each, no warm-up or drain. The [benchmark](../benchmarks/adaptive.py) parses a fresh copy of the same serialized route XML per arm and checks its SHA-256. No Phase 5 seeds were used.

V1 — Fixed Timer, V2 — Smart Cyclic, V3 — Traffic Responsive, V4 — Adaptive Priority and the initial adaptive design run on all 13 profiles. Three component removals run on five profiles. Each shares the supervisor except native. The final matrix contains 160 runs. An earlier 134-run matrix identified the short-green problem. The final matrix repeats those arms, so observations from the two matrices are never pooled.

The benchmark overwrites five local tables in `outputs/adaptive/`. A single-profile run with `--scenario heavy` replaces them with a subset.

| File | Content |
| --- | --- |
| metrics.csv | Per-seed measurements, hashes and all arms for total and each direction |
| comparison_native.csv and comparison_actuated.csv | Every metric and direction by profile, means and changes from the named reference |
| differences_native.csv and differences_actuated.csv | Per-seed matched values and changes from the named reference |

Changes are measured minus reference and 100 times that difference divided by reference. Zero reference leaves percentage blank. Unavailable measurements stay blank. Summary percentages use equal-seed means before rounding. Worst-direction delay is the maximum defined directional inclusive delay **within each run**, then averaged. Transition seconds sum yellow and clearance. Safety overrides count supervisor safety interventions separately from fairness reservations. See [metric definitions](metrics.md) for populations and opportunity counts.

## Component removal and revision

| Arm | P / U / F weights | Static bias | Flow bias | Saturation boost | Recovery |
| --- | --- | ---: | ---: | ---: | ---: |
| A queue | 1 / 0 / 0 | 0 | 0 | 0 | 0 |
| B delay | .65 / .35 / 0 | 0 | 0 | 0 | 0 |
| C bias | .65 / .35 / 0 | .25 | 0 | 0 | 0 |
| Initial | .55 / .35 / .10 | .25 | .25 | .15 | 0 |
| D final | .55 / .35 / .10 | .25 | .25 | .15 | 18 s |

A disables proactive deadline preference. B adds it alongside waiting urgency. All arms still obey supervisor interventions. Recovery is inactive when the flow bias is disabled. C to initial tests a bundle of changes and cannot isolate forecast quality.

In the initial experiment heavy green averaged 12.09 s and transitions used 380.5 s versus 279 s under native. The trace showed recently moving platoons dropping out of the stationary count despite continued front crossings. Near saturation, vehicles missing two or more greens rose from 13 to 141 on average. We tested one structural revision across all profiles, protecting early occupied or discharging green for two clearance costs subject to slack. No search over seeds, profiles or weight combinations was performed.

## Two-seed results

Delay includes stopped time for all inserted vehicles and pending vehicle-seconds, divided by due demand. Negative changes favor adaptive for delay. Positive changes favor adaptive for crossings. Crossings and throughput have identical percentage changes at a fixed horizon.

### Delay per due vehicle (s)

| Profile | V1 — Fixed Timer | V2 — Smart Cyclic | V3 — Traffic Responsive | V4 — Adaptive Priority | vs native | vs actuated |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Low | 37.54 | 27.15 | 17.40 | 15.17 | -59.57% | -12.77% |
| Balanced | 36.63 | 35.17 | 33.39 | 27.76 | -24.23% | -16.87% |
| Heavy | 111.28 | 117.03 | 116.41 | 125.12 | +12.43% | +7.48% |
| Directional imbalance | 89.21 | 73.75 | 32.92 | 35.16 | -60.58% | +6.81% |
| Morning rush | 44.97 | 42.87 | 31.78 | 26.87 | -40.24% | -15.44% |
| Evening rush | 45.68 | 44.82 | 30.97 | 30.67 | -32.86% | -0.97% |
| Sudden surge | 53.02 | 57.14 | 38.29 | 37.07 | -30.08% | -3.18% |
| Near saturation | 51.53 | 50.37 | 56.69 | 58.56 | +13.64% | +3.31% |
| Mixed traffic | 36.79 | 35.91 | 33.51 | 28.84 | -21.59% | -13.92% |
| U-turn heavy | 81.53 | 86.35 | 84.61 | 84.48 | +3.62% | -0.15% |
| Single | 202.39 | 0.39 | 0.39 | 0.39 | -99.81% | +0.00% |
| Isolated | 196.09 | 5.82 | 2.97 | 2.97 | -98.49% | +0.00% |
| Reversal | 114.72 | 1.47 | 0.94 | 0.95 | -99.17% | +1.50% |

### Completed crossings

| Profile | V1 — Fixed Timer | V2 — Smart Cyclic | V3 — Traffic Responsive | V4 — Adaptive Priority | vs native | vs actuated |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Low | 66.50 | 66.50 | 68.50 | 68.50 | +3.01% | +0.00% |
| Balanced | 285.50 | 288.00 | 290.00 | 290.50 | +1.75% | +0.17% |
| Heavy | 632.50 | 628.00 | 626.50 | 603.00 | -4.66% | -3.75% |
| Directional imbalance | 274.00 | 288.50 | 333.50 | 326.50 | +19.16% | -2.10% |
| Morning rush | 259.00 | 263.00 | 266.00 | 268.50 | +3.67% | +0.94% |
| Evening rush | 272.50 | 274.00 | 281.50 | 280.50 | +2.94% | -0.36% |
| Sudden surge | 319.00 | 321.00 | 332.00 | 330.50 | +3.61% | -0.45% |
| Near saturation | 470.00 | 472.50 | 468.00 | 456.00 | -2.98% | -2.56% |
| Mixed traffic | 285.50 | 286.00 | 287.50 | 288.00 | +0.88% | +0.17% |
| U-turn heavy | 310.00 | 306.00 | 306.00 | 300.00 | -3.23% | -1.96% |
| Single | 190.50 | 356.00 | 356.00 | 356.00 | +86.88% | +0.00% |
| Isolated | 196.00 | 363.00 | 363.00 | 363.00 | +85.20% | +0.00% |
| Reversal | 240.00 | 299.00 | 299.00 | 299.00 | +24.58% | +0.00% |

### Ablation delay (s)

| Profile | A queue | B delay | C bias | Initial | D final |
| --- | ---: | ---: | ---: | ---: | ---: |
| Balanced | 26.83 | 27.73 | 29.77 | 29.86 | 27.76 |
| Heavy | 141.41 | 138.96 | 136.96 | 136.81 | 125.12 |
| Directional imbalance | 45.31 | 52.43 | 50.99 | 37.85 | 35.16 |
| Near saturation | 72.04 | 73.20 | 73.68 | 74.06 | 58.56 |
| U-turn heavy | 100.62 | 98.77 | 98.98 | 98.23 | 84.48 |

### Adaptive delay by direction in seconds (change from native / change from actuated)

| Profile | North | East | South | West |
| --- | ---: | ---: | ---: | ---: |
| Low | 18.56 (-24.86 / -3.68) | 15.08 (-19.25 / -4.46) | 17.18 (-21.17 / -2.14) | 12.97 (-23.46 / +2.54) |
| Balanced | 27.75 (-9.54 / -1.55) | 28.30 (-7.28 / -8.98) | 26.33 (-9.80 / -4.45) | 29.57 (-7.33 / -7.61) |
| Heavy | 150.74 (+17.40 / +24.89) | 126.69 (+16.67 / +20.15) | 107.17 (+14.67 / -10.54) | 112.94 (+7.76 / +1.76) |
| Directional imbalance | 35.16 (-82.33 / +5.10) | 36.85 (-3.31 / -6.11) | 36.25 (+5.05 / -1.22) | 31.98 (-6.40 / -2.64) |
| Morning rush | 23.92 (-35.94 / -9.11) | 29.81 (-5.45 / -0.47) | 26.13 (-8.12 / -6.66) | 30.47 (-6.96 / +1.00) |
| Evening rush | 36.23 (+2.54 / +4.47) | 27.30 (-7.14 / -3.05) | 30.87 (-29.32 / -1.57) | 27.86 (-9.82 / +0.19) |
| Sudden surge | 47.03 (-36.12 / +2.86) | 30.20 (-4.54 / -10.36) | 32.69 (-2.71 / -0.69) | 30.50 (-7.11 / -1.06) |
| Near saturation | 63.64 (+8.52 / -6.71) | 52.82 (+9.49 / +3.37) | 50.09 (-5.95 / +0.16) | 65.35 (+16.49 / +11.56) |
| Mixed traffic | 29.63 (-8.22 / +1.27) | 30.70 (-4.64 / -4.75) | 26.59 (-10.96 / -8.52) | 29.54 (-6.09 / -6.40) |
| U-turn heavy | 88.65 (-4.12 / -16.20) | 74.22 (+12.40 / +10.43) | 87.40 (+4.23 / +8.62) | 85.71 (+1.56 / -0.90) |
| Single | 0.39 (-202.00 / +0.00) | n/a | n/a | n/a |
| Isolated | 3.02 (-196.79 / +0.00) | n/a | n/a | 0.14 (-0.36 / +0.00) |
| Reversal | 1.03 (-159.39 / +0.02) | n/a | 0.87 (-63.04 / +0.01) | n/a |

### Adaptive outcomes including the unfinished population

| Profile | Mean wait s | P95 s | Peak queue | Pending veh-s | Unfinished | Missed twice or more | Worst direction s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Low | 15.14 | 40.65 | 4.50 | 2.25 | 7.00 | 0.00 | 23.06 |
| Balanced | 27.71 | 71.00 | 22.00 | 13.50 | 27.00 | 0.00 | 32.68 |
| Heavy | 113.41 | 311.25 | 179.50 | 22419.00 | 342.50 | 278.00 | 150.74 |
| Directional imbalance | 34.96 | 86.39 | 34.50 | 73.25 | 42.50 | 9.50 | 44.29 |
| Morning rush | 26.75 | 71.64 | 22.00 | 34.75 | 20.50 | 0.00 | 32.04 |
| Evening rush | 30.53 | 72.79 | 28.50 | 43.00 | 26.00 | 0.00 | 36.23 |
| Sudden surge | 36.93 | 100.57 | 39.50 | 51.00 | 32.00 | 12.50 | 47.03 |
| Near saturation | 58.36 | 145.69 | 68.00 | 108.25 | 101.00 | 48.00 | 73.08 |
| Mixed traffic | 28.80 | 71.34 | 23.00 | 13.00 | 29.00 | 0.00 | 32.44 |
| U-turn heavy | 84.28 | 223.07 | 80.00 | 81.00 | 112.50 | 97.50 | 103.26 |
| Single | 0.00 | 0.00 | 0.00 | 142.50 | 21.00 | 0.00 | 0.39 |
| Isolated | 2.52 | 17.89 | 14.50 | 167.25 | 20.50 | 0.00 | 3.02 |
| Reversal | 0.64 | 0.00 | 6.00 | 94.75 | 16.50 | 0.00 | 1.07 |

## Interpretation and limits

Across the 13 profiles, adaptive delay was lower than native on 10 and higher on three. Against actuation the split was seven lower, four higher and two tied. There is no pooled improvement estimate. Two development seeds do not establish statistical significance, especially for the 0.15% U-turn-heavy difference.

- **Ablation.** Adding urgency to A lowered delay on heavy and U-turn-heavy traffic, but raised it on the other three. The static bias helped heavy and directional imbalance and hurt the others. Adding forecast, saturation and flow bias together had mixed effects. The recovery revision lowered delay against the initial design on all five ablation profiles, while low traffic rose from 14.25 to 15.17 s and evening rush from 29.54 to 30.67 s. Queue alone remained best on balanced among the variants.
- **Congestion.** Recovery increased mean completed heavy green from 12.09 to 16.40 s and cut transition time from 380.5 to 317.5 s. Native still spent only 279 s transitioning. Heavy pending time reached 22,419 vehicle-seconds against 15,646 native and 17,104 actuated. Average counts of vehicles missing at least two greens were 278 versus 178.5 and 204.5. Near saturation those counts were 48 versus 13 and 18.5. The detector cannot quantify a backlog beyond 100 m. Frequent service can be expensive even when maximum uninterrupted waiting falls.
- **Fairness.** All seven isolated west cars crossed per seed. Directional imbalance cut north delay by 82.33 s against native but added 5.05 s on south. Heavy north was 24.89 s worse than actuated. U-turn-heavy worst-direction delay improved from 109.59 to 103.26 s against actuation while east deteriorated by 10.43 s and crossings fell by six. The aggregate indicators cannot distinguish lane intentions or guarantee individual service.
- **Regression.** All 390 shared Phase 3.2 rows matched every common non-timing field, including demand hashes. All 670 first-experiment rows reproduced in the final matrix apart from timing and the initial arm's label. Seed 42 native crossings were balanced 259, heavy 649, directional imbalance 265 and U-turn heavy 309. The five tables contain 800 measurements, 2,743 rows per summary and 28,274 rows per paired difference file.

### Safety and computation

All 160 runs had zero collisions, teleports, uncleared handovers and unaccounted vehicles. All supervised variants stayed within the 90 s observed demand target without fallback. Native had 459 excursions above the experimental target with maximum 93 s. Counts below cover 26 runs per main supervised arm. Arithmetic means of run-level latencies were measured with four local workers. Engine time includes policy and event logging per tick. Policy time excludes the observation copy. Both exclude TraCI and vary with machine load.

| Arm | Fairness overrides | Safety overrides | Policy µs/call | Engine µs/tick |
| --- | ---: | ---: | ---: | ---: |
| V2 — Smart Cyclic | 382 | 18 | 2.04 | 66.40 |
| V3 — Traffic Responsive | 295 | 25 | 14.29 | 69.83 |
| V4 — Adaptive Priority | 12 | 21 | 81.72 | 79.32 |

The [22-case safety matrix](safety_validation.md) matched all prior non-latency results including 256 changes, 81 verified releases and minimum green/yellow/all-red of 10/3/6 s. In a separate deterministic four-way stress test we deliberately withheld clearance for an additional 0.5 s at a tight reservation. One unavoidable red interval reached 90.5 s. Its unblocked counterpart met the target. Both had zero avoidable misses. Clearance always takes precedence. These are simulated observations only.

## Follow-up

[Phase 3.5](saturation_research.md) reproduces these baselines and measures threshold taper, cadence and sensing separately. The experimental controller has its own registry ID. The original adaptive weights and timing remain unchanged.

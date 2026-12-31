# Phase 3.5 · Saturation research

## Protocol recorded before running alternatives

Primary endpoint is mean inclusive stopped plus insertion delay per due vehicle at 900 s. Examine crossings, lost transition seconds, repeated misses, worst direction, pending demand and safety separately. Use the 13 unchanged profiles and seeds 42 and 123. Match one serialized XML per case by SHA-256. No warm-up or drain. Use 100 m unless explicitly varying sensing. Fixed time, supervised cyclic, vehicle actuation and Phase 3.3 adaptive remain the four references. Verify seed 42 reports before implementing a new policy.

1. Diagnose whether stationary queue counts fall while fronts still cross. Count early terminations, including the subset with more than one decision interval of slack, and near ties within 0.05 score units. Quantify saturation, startup before first discharge, lane discharge and forecast errors.
2. On heavy and near saturation at both seeds, change one Phase 3.3 element at a time. Test protection through 27 s (three intergreens), an additional 0.10 score margin, an untapered early guard until the last decision opportunity, five-second green-relative proposals, one-second global proposals, and a 50% lane share of base pressure. Also compare 180 m and actual incoming lane length with 100 m. Wider sensors could reveal more backlog or start the service clock too early.
3. Replay heavy seed 42 with a single HOLD proposal at 815 s and separately at the first earlier flowing switch with residual demand, elapsed under 18 s and slack above five seconds. Compare the next 60 s and the rest of the episode. A supervisor intervention takes precedence.
4. Evaluate one experimental policy across all 13 profiles. Hypothesis: a persistent congestion mode with a feasible service budget and lane residual evidence can reduce early exits without erasing asymmetric service. Remove lane memory, productive protection and fine timing separately on balanced, heavy, near saturation, directional imbalance and U-turn heavy at both seeds. No grid search, scenario-specific parameters or evaluation seeds. Record regressions even if the hypotheses fail.

### Decision rule fixed after diagnosis, before the primary runs

Use a 1 s proposal clock and 15 s decaying evidence. Enter congestion with at least three loaded directions, leave with fewer than two. Load starts at eight queued, five on one lane or a five seconds of approach saturation or an instantaneous lane boundary flag. Use a 19 s budget for a productive queue, capped by rival slack. Test a two-second lane recovery allowance only where slack permits. Keep Phase 3.3 decisions at global five-second epochs outside congestion. No tuning after seeing the primary matrix.

## Reproduction and mechanism

Python 3.13.2, SUMO and TraCI 1.29.0, extended network, 0.5 s steps. Run from the repository root. The first command supplies the regression archive if absent.

```powershell
.\.venv\Scripts\python.exe -m benchmarks.adaptive --workers 4
.\.venv\Scripts\python.exe -m benchmarks.congestion
.\.venv\Scripts\python.exe -m benchmarks.saturation --contrasts
.\.venv\Scripts\python.exe -m benchmarks.saturation --workers 5
.\.venv\Scripts\python.exe -m benchmarks.safety
```

Eight diagnostic runs reproduced the seed 42 observations at the reported precision. These are fixed time followed by Phase 3.3.

| Heavy, 900 s | V1 — Fixed Timer | V4 — Adaptive Priority |
| --- | ---: | ---: |
| Delay per due vehicle (s) | 109.612 | 123.567 |
| Crossings / peak queue | 649 / 163 | 618 / 177 |
| Pending / pending vehicle-seconds | 65 / 15135.5 | 98 / 22752.5 |
| Misses / vehicles missing at least two / three | 713 / 169 / 59 | 1028 / 287 / 135 |
| Maximum cumulative wait (s) / above 300 s | 431 / 28 | 450.5 / 44 |
| Completed greens per 15 min / transition seconds | 31 / 279 | 36 / 320 |
| Mean seconds to first front / mean fronts in first 5 s | 1.613 / 5.645 | 1.361 / 5.389 |
| End queue within 100 m / full approach, mean | 0.419 / 4.032 | 0.889 / 8.917 |
| Saturated approach-seconds | 1849.5 | 2056.5 |

Fixed finished 31 greens of 20 s. Adaptive finished eight of 11 s, one of 15 s, eighteen of 16 s and nine of 21 s. All 36 were voluntary. A switch at a multiple of five followed by nine seconds of clearance starts green one second before a grid point. The first eligible proposal after the 10 s minimum is at elapsed 11, then 16, then 21. The initial green starts at zero. Each additional complete transition consumes nine seconds. The horizon truncates the final one. Startup summed to about 50 s per run for either arm, counting elapsed time through the first observed entry or the entire green if none. This includes empty starts and sampling delay. It cannot be interpreted as recoverable lost time.

Of 36 adaptive switches, 35 had recent productive flow, 21 had flow and vehicles before 18 s with slack above five, and 30 saw saturation somewhere. Mean slack was 13.222 s. Mean score lead minus threshold was 0.261 and nine absolute margins were within 0.05. The [original rule](adaptive_controller.md) raises protection to 1 before 18 s with flow or near presence, then multiplies by clipped slack/19. This permits an early change even with another legal proposal ahead. At 815 s West had 11 s green, 18 visible vehicles, three stopped (22 full approach), seven recent fronts and 1.5 s since the last. North led by 0.477314 against 9/19 = 0.473684. Moving queues and hidden backlog can coincide with low stationary pressure. Neither a near tie nor a boundary flag establishes that holding would improve the result.

Near saturation, delay was 50.941 / 58.789 s, transitions 279 / 333 s and misses 116 / 280. Adaptive made 36 accepted changes and one forced fairness change. First-five discharge fell from 5.258 to 4.892. Directional imbalance instead improved from 103.888 to 44.103 s. In U-turn heavy, lane indices 0/1/2 recorded 43/64/203 and 41/65/198 fronts. Corresponding inserted-vehicle mean stops were 31.03/50.77/111.06 and 29.45/43.66/103.85 s. Lane 2 carries more traffic and shared movements. Aggregate observations cannot attribute the delay to intended turns.

The adaptive rate-based arrival estimate missed by 1.612 vehicles on heavy and 1.207 near saturation (mean absolute error). At scored five-second epochs compare the arrivals term to first zone entries over the following complete 10 s across all approaches. The bounded composite forecast is a priority feature. Only the evaluator looks ahead.

## Controlled changes

Two-seed mean delay in seconds. Each row changes only the stated part of Phase 3.3. The guard and extra margin require remaining vehicles and slack above five. Relative and one-second probes retain the original scoring constants including its five-second urgency horizon.

| Variant | Heavy | Near saturation |
| --- | ---: | ---: |
| Original 100 m | 125.119 | 58.562 |
| Protect through 27 s with taper | 121.715 | 59.570 |
| Add 0.10 switching margin | 120.003 | 56.730 |
| Keep early guard at 1 | 117.106 | 57.735 |
| Every fifth second of green | 126.408 | 58.097 |
| Every global second | 124.163 | 57.065 |
| Half of base pressure from peak lane | 125.044 | 58.547 |
| Experimental 180 m | 123.938 | 61.521 |
| Experimental full incoming 279.5 m | 123.914 | 60.393 |

Removing early taper helped heavy more than extending tapered protection. Faster proposals alone had modest effects. Wider sensing changed pressure, arrival detection and service clocks together, slightly helping heavy and hurting near saturation. The observer checks lane lengths. No extra coverage was used in the primary study.

### Single-decision interventions

Each replay starts at zero with identical XML, verifies preceding switch times and cumulative traffic at the intervention, then proposes HOLD once. Misses at the boundary belong to the intervention, so the reference count comes from the previous half-step. Both extensions legally lasted five seconds. Deltas below subtract the original path. Delay includes insertion time in vehicle-seconds. Front entries and completed crossings occur at different points.

| Decision | Through | Delay | Fronts | Crossings | Misses |
| --- | --- | ---: | ---: | ---: | ---: |
| 145 | 205 | -131.5 | +2 | +2 | 0 |
| 145 | 900 | -5248.5 | +17 | +13 | -40 |
| 815 | 875 | +73.5 | -2 | -2 | +1 |
| 815 | 900 | +191 | -2 | -2 | +1 |

Full delays were 117.924 and 123.773 s against 123.567. No replay had a fairness override or deadline breach. This identifies effects for these deterministic paths including later decisions. It refutes a blanket claim that extending every productive green helps.

## V5 — Congestion Aware

The registry ID is `saturation`. Use its factory **and** its one-second timing when constructing a runner. The safety engine still checks every 0.5 s. Other controllers retain their settings. V1 — Fixed Timer stays the default.

- At each proposal, retain evidence for 15 s inclusive after eight stopped vehicles, five seconds of approach saturation, five stopped on a lane or a stopped lane tail reaching 90% of coverage. Enter with three loaded directions, stay with two, exit below two. Otherwise classify fewer than five vehicles as low, at least 60% on one direction as concentrated and the remainder as moderate. These three labels share the unchanged five-second adaptive proposal logic. Short bursts can activate the memory.
- During sustained congestion use the earliest occupied rival by remaining demand-bearing red time, breaking ties in successor order. For equal greens of length g, nominal red is 3g + 3×3 + 4×6. Setting this to 90 gives 19 s. Four-way service has no spare clearance at that boundary. A global five-second grid after nine seconds cannot reliably land on 19.
- Add two seconds of budget if one lane has at least two vehicles, a front in the last ten seconds and either recent lane load or two successive observed service ends with at least two stopped on it. Retain the last sampled green queue when green disappears, clear the streak on empty. Counts cannot establish that the same vehicles remained. The simulator associates a front within 15 m with its incoming lane on entry to the junction. Only counts and boundary flags reach the policy.
- Keep minimum green 10 s and rest without rivals. With competition, request service if remaining red allowance minus nine seconds is below the proposal interval or the current approach empties. Otherwise protect recent crossing activity with vehicles until budget, even if none are stationary. Request a change at budget, on possible blockage (15 s occupied idle) or during a discharge gap without near presence. For a short pause with near presence use the original score. A blockage flag is a proxy. No downstream information, pending demand, vehicle identity or future route data enters the controller.
- The supervisor independently checks the entire feasible order, the 45 s competing cap, yellow, rear clearance and service deadlines. Extra budget is never guaranteed. With the new policy 40 of 64 completed heavy greens were exactly 19 s. Tight feasibility makes results sensitive to clearance extensions.

## Matched results

Delay per due vehicle in seconds, equal weight per development seed. See the [controller catalog](../README.md#controller-catalog) for the mapping between CSV identifiers and these names.

| Profile | V1 — Fixed Timer | V2 — Smart Cyclic | V3 — Traffic Responsive | V4 — Adaptive Priority | V5 — Congestion Aware |
| --- | --- | --- | --- | --- | --- |
| low | 37.537 | 27.155 | 17.395 | 15.175 | 15.175 |
| balanced | 36.631 | 35.168 | 33.388 | 27.755 | 27.755 |
| heavy | 111.284 | 117.026 | 116.412 | 125.119 | 110.952 |
| directional_imbalance | 89.208 | 73.751 | 32.923 | 35.165 | 35.165 |
| morning_rush | 44.966 | 42.871 | 31.775 | 26.87 | 26.87 |
| evening_rush | 45.681 | 44.821 | 30.968 | 30.668 | 30.661 |
| sudden_surge | 53.019 | 57.136 | 38.29 | 37.072 | 35.393 |
| near_saturation | 51.532 | 50.369 | 56.686 | 58.562 | 50.922 |
| mixed_traffic | 36.787 | 35.911 | 33.507 | 28.843 | 28.821 |
| uturn_heavy | 81.534 | 86.351 | 84.606 | 84.483 | 83.54 |
| single | 202.39 | 0.387 | 0.387 | 0.387 | 0.387 |
| isolated | 196.092 | 5.821 | 2.966 | 2.966 | 2.966 |
| reversal | 114.717 | 1.47 | 0.936 | 0.95 | 0.95 |

### Per-seed delay (s)

| Profile | Seed | V1 — Fixed Timer | V2 — Smart Cyclic | V3 — Traffic Responsive | V4 — Adaptive Priority | V5 — Congestion Aware |
| --- | --- | --- | --- | --- | --- | --- |
| low | 42 | 39.346 | 21.723 | 12.815 | 10.892 | 10.892 |
| low | 123 | 35.728 | 32.586 | 21.975 | 19.457 | 19.457 |
| balanced | 42 | 35.289 | 35.782 | 32.84 | 27.887 | 27.887 |
| balanced | 123 | 37.973 | 34.554 | 33.937 | 27.623 | 27.623 |
| heavy | 42 | 109.612 | 115.4 | 113.006 | 123.567 | 109.828 |
| heavy | 123 | 112.957 | 118.652 | 119.819 | 126.67 | 112.076 |
| directional_imbalance | 42 | 103.888 | 94.863 | 35.036 | 44.103 | 44.103 |
| directional_imbalance | 123 | 74.529 | 52.639 | 30.811 | 26.227 | 26.227 |
| morning_rush | 42 | 45.076 | 47.438 | 33.477 | 28.377 | 28.377 |
| morning_rush | 123 | 44.856 | 38.304 | 30.073 | 25.364 | 25.364 |
| evening_rush | 42 | 47.692 | 51.189 | 32.97 | 31.302 | 31.287 |
| evening_rush | 123 | 43.669 | 38.453 | 28.966 | 30.035 | 30.035 |
| sudden_surge | 42 | 54.062 | 56.392 | 39.241 | 41.441 | 39.089 |
| sudden_surge | 123 | 51.977 | 57.88 | 37.339 | 32.702 | 31.696 |
| near_saturation | 42 | 50.941 | 51.353 | 57.418 | 58.789 | 52.427 |
| near_saturation | 123 | 52.124 | 49.384 | 55.954 | 58.336 | 49.418 |
| mixed_traffic | 42 | 35.183 | 35.85 | 32.546 | 30.648 | 30.602 |
| mixed_traffic | 123 | 38.391 | 35.972 | 34.469 | 27.039 | 27.039 |
| uturn_heavy | 42 | 91.603 | 89.678 | 92.832 | 84.364 | 85.506 |
| uturn_heavy | 123 | 71.466 | 83.024 | 76.381 | 84.602 | 81.575 |
| single | 42 | 215.129 | 0.41 | 0.41 | 0.41 | 0.41 |
| single | 123 | 189.652 | 0.363 | 0.363 | 0.363 | 0.363 |
| isolated | 42 | 206.037 | 5.996 | 3.088 | 3.088 | 3.088 |
| isolated | 123 | 186.148 | 5.646 | 2.844 | 2.844 | 2.844 |
| reversal | 42 | 129.351 | 0.934 | 0.674 | 0.702 | 0.702 |
| reversal | 123 | 100.084 | 2.006 | 1.197 | 1.197 | 1.197 |


### Congestion and distribution

Two-seed means of episode metrics, including counts and within-run percentiles. Productive percentage counts green samples with current-green discharge activity in the preceding five seconds. Saturated time sums across directions and can exceed 900 s. See [metric populations](vehicle_actuated.md).

| Profile | Arm | crossed | throughput_vph | unfinished | pending | pending_vehicle_s | transition_s | productive_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| heavy | V1 — Fixed Timer | 632.5 | 2530.0 | 316.5 | 77.0 | 15646.0 | 279.0 | 93.8 |
| heavy | V2 — Smart Cyclic | 628.0 | 2512.0 | 322.0 | 89.0 | 18884.5 | 288.0 | 93.832 |
| heavy | V3 — Traffic Responsive | 626.5 | 2506.0 | 323.5 | 80.0 | 17104.0 | 279.0 | 93.68 |
| heavy | V4 — Adaptive Priority | 603.0 | 2412.0 | 342.5 | 101.5 | 22419.0 | 317.5 | 93.564 |
| heavy | V5 — Congestion Aware | 637.5 | 2550.0 | 311.0 | 85.0 | 17675.25 | 286.0 | 94.259 |
| near_saturation | V1 — Fixed Timer | 470.0 | 1880.0 | 86.5 | 0.0 | 95.75 | 279.0 | 91.667 |
| near_saturation | V2 — Smart Cyclic | 472.5 | 1890.0 | 87.0 | 0.0 | 97.5 | 286.5 | 91.85 |
| near_saturation | V3 — Traffic Responsive | 468.0 | 1872.0 | 89.0 | 0.0 | 99.25 | 285.0 | 92.327 |
| near_saturation | V4 — Adaptive Priority | 456.0 | 1824.0 | 101.0 | 0.0 | 108.25 | 331.0 | 92.092 |
| near_saturation | V5 — Congestion Aware | 473.0 | 1892.0 | 81.0 | 0.0 | 103.25 | 292.5 | 93.295 |
| uturn_heavy | V1 — Fixed Timer | 310.0 | 1240.0 | 102.0 | 0.0 | 84.5 | 279.0 | 91.385 |
| uturn_heavy | V2 — Smart Cyclic | 306.0 | 1224.0 | 107.5 | 0.0 | 85.25 | 288.0 | 91.258 |
| uturn_heavy | V3 — Traffic Responsive | 306.0 | 1224.0 | 106.0 | 0.0 | 82.75 | 286.5 | 93.433 |
| uturn_heavy | V4 — Adaptive Priority | 300.0 | 1200.0 | 112.5 | 0.0 | 81.0 | 324.0 | 91.667 |
| uturn_heavy | V5 — Congestion Aware | 309.5 | 1238.0 | 103.0 | 0.0 | 84.0 | 292.5 | 92.271 |


| Profile | Arm | mean_wait_s | p95_wait_s | max_wait_s | over_120 | over_180 | over_300 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| heavy | V1 — Fixed Timer | 103.034 | 284.05 | 434.5 | 285.5 | 140.5 | 36.0 |
| heavy | V2 — Smart Cyclic | 106.991 | 294.55 | 422.25 | 294.0 | 154.0 | 42.5 |
| heavy | V3 — Traffic Responsive | 107.317 | 282.75 | 399.75 | 309.5 | 151.5 | 30.5 |
| heavy | V4 — Adaptive Priority | 113.411 | 311.25 | 432.5 | 314.5 | 191.0 | 50.0 |
| heavy | V5 — Congestion Aware | 101.212 | 291.125 | 415.5 | 275.0 | 150.5 | 37.5 |
| near_saturation | V1 — Fixed Timer | 51.356 | 137.075 | 207.0 | 35.0 | 5.0 | 0.0 |
| near_saturation | V2 — Smart Cyclic | 50.189 | 124.262 | 207.0 | 30.0 | 4.0 | 0.0 |
| near_saturation | V3 — Traffic Responsive | 56.503 | 149.037 | 230.75 | 48.0 | 9.0 | 0.0 |
| near_saturation | V4 — Adaptive Priority | 58.363 | 145.688 | 204.25 | 72.0 | 8.5 | 0.0 |
| near_saturation | V5 — Congestion Aware | 50.732 | 139.3 | 205.75 | 34.5 | 8.0 | 0.0 |
| uturn_heavy | V1 — Fixed Timer | 81.325 | 208.05 | 302.0 | 107.0 | 34.5 | 4.0 |
| uturn_heavy | V2 — Smart Cyclic | 86.14 | 214.275 | 325.0 | 115.0 | 42.0 | 3.0 |
| uturn_heavy | V3 — Traffic Responsive | 84.401 | 215.45 | 292.25 | 113.5 | 40.5 | 4.5 |
| uturn_heavy | V4 — Adaptive Priority | 84.282 | 223.075 | 288.0 | 124.0 | 49.0 | 0.5 |
| uturn_heavy | V5 — Congestion Aware | 83.332 | 206.062 | 298.75 | 106.0 | 43.0 | 1.5 |


| Profile | Arm | missed | zone_missed | missed_two | missed_three | peak_queue | queue_vehicle_s | worst_direction_s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| heavy | V1 — Fixed Timer | 736.0 | 237.5 | 178.5 | 76.5 | 170.5 | 88010.0 | 136.274 |
| heavy | V2 — Smart Cyclic | 790.0 | 286.0 | 195.0 | 95.0 | 168.0 | 90115.75 | 151.821 |
| heavy | V3 — Traffic Responsive | 809.0 | 297.0 | 204.5 | 84.5 | 183.0 | 91332.75 | 146.246 |
| heavy | V4 — Adaptive Priority | 1035.0 | 404.0 | 278.0 | 140.5 | 179.5 | 94118.0 | 150.745 |
| heavy | V5 — Congestion Aware | 769.5 | 258.5 | 196.5 | 86.5 | 160.0 | 85670.25 | 141.15 |
| near_saturation | V1 — Fixed Timer | 127.5 | 50.5 | 13.0 | 0.0 | 57.5 | 27875.75 | 71.793 |
| near_saturation | V2 — Smart Cyclic | 124.5 | 62.5 | 6.0 | 0.0 | 63.0 | 27246.75 | 66.609 |
| near_saturation | V3 — Traffic Responsive | 180.0 | 101.0 | 18.5 | 1.5 | 62.5 | 30669.25 | 76.552 |
| near_saturation | V4 — Adaptive Priority | 273.0 | 150.0 | 48.0 | 3.0 | 68.0 | 31676.0 | 73.083 |
| near_saturation | V5 — Congestion Aware | 149.0 | 71.0 | 14.0 | 1.5 | 59.0 | 27542.75 | 74.029 |
| uturn_heavy | V1 — Fixed Timer | 235.0 | 147.0 | 53.0 | 11.5 | 73.5 | 32941.75 | 110.65 |
| uturn_heavy | V2 — Smart Cyclic | 272.0 | 169.0 | 68.5 | 10.5 | 81.5 | 34823.75 | 110.78 |
| uturn_heavy | V3 — Traffic Responsive | 265.5 | 165.5 | 66.5 | 10.5 | 81.0 | 34167.5 | 109.592 |
| uturn_heavy | V4 — Adaptive Priority | 340.0 | 219.0 | 97.5 | 29.0 | 80.0 | 34040.25 | 103.259 |
| uturn_heavy | V5 — Congestion Aware | 260.0 | 163.5 | 62.5 | 13.5 | 79.5 | 33677.75 | 112.613 |

### Directional delay per due vehicle (s)

| Profile | Arm | north | east | south | west |
| --- | --- | --- | --- | --- | --- |
| heavy | V1 — Fixed Timer | 133.343 | 110.018 | 92.502 | 105.176 |
| heavy | V2 — Smart Cyclic | 136.445 | 116.346 | 106.047 | 104.331 |
| heavy | V3 — Traffic Responsive | 125.85 | 106.54 | 117.714 | 111.176 |
| heavy | V4 — Adaptive Priority | 150.745 | 126.69 | 107.17 | 112.94 |
| heavy | V5 — Congestion Aware | 133.312 | 102.71 | 100.02 | 103.747 |
| near_saturation | V1 — Fixed Timer | 55.126 | 43.328 | 56.041 | 48.858 |
| near_saturation | V2 — Smart Cyclic | 58.335 | 42.384 | 51.325 | 46.801 |
| near_saturation | V3 — Traffic Responsive | 70.352 | 49.449 | 49.936 | 53.793 |
| near_saturation | V4 — Adaptive Priority | 63.641 | 52.817 | 50.094 | 65.351 |
| near_saturation | V5 — Congestion Aware | 58.72 | 42.046 | 53.783 | 45.929 |
| uturn_heavy | V1 — Fixed Timer | 92.773 | 61.824 | 83.17 | 84.155 |
| uturn_heavy | V2 — Smart Cyclic | 99.231 | 67.306 | 93.786 | 80.773 |
| uturn_heavy | V3 — Traffic Responsive | 104.855 | 63.794 | 78.783 | 86.612 |
| uturn_heavy | V4 — Adaptive Priority | 88.654 | 74.221 | 87.402 | 85.714 |
| uturn_heavy | V5 — Congestion Aware | 91.697 | 69.104 | 94.364 | 75.998 |


Heavy delay fell 11.3% from Phase 3.3 and near saturation fell 13.0%. Both seeds improved on both profiles. Heavy gained 34.5 crossings and saved 31.5 transition seconds. Pending time fell by 4743.75 vehicle-seconds. Near saturation gained 17 crossings and saved 38.5 transition seconds. All four heavy directions improved against adaptive. Near saturation shifted delay onto South and the mean of each run's worst direction increased by 0.946 s. A mean of maxima can exceed every directional mean.

Against fixed time, heavy and near-saturation advantages were only 0.33 and 0.61 s. Both reversed on seed 42. Heavy still had 2029.25 more pending vehicle-seconds, more repeated misses and higher P95 wait. Cyclic had lower near-saturation delay and fewer misses. Actuation beat the experimental arm on directional imbalance and reversal, and had fewer heavy waits above 300 s. Low and imbalance matched Phase 3.3. U-turn heavy improved slightly on average against adaptive but worsened on seed 42, with higher two-seed worst-direction delay, more waits over 300 s and a loss against fixed time overall.

### Removing one component

Mean delay in seconds. No lane removes extra lane load and recovery, retaining the original pressure feature. No protection returns to adaptive scoring each congested second, removing both budget and earliest-rival dispatch. Coarse samples every five seconds including the memory updates.

| Profile | V5 — Congestion Aware | no_lane | no_protection | coarse |
| --- | --- | --- | --- | --- |
| balanced | 27.755 | 27.755 | 27.755 | 27.755 |
| heavy | 110.952 | 111.725 | 125.716 | 115.594 |
| directional_imbalance | 35.165 | 35.165 | 35.165 | 35.165 |
| near_saturation | 50.922 | 53.957 | 60.043 | 58.796 |
| uturn_heavy | 83.54 | 79.693 | 86.961 | 82.282 |


Removing protected scheduling cost 14.764 s on heavy and 9.121 s near saturation. Coarse timing cost 4.642 and 7.874 s. Removing lane evidence cost 0.773 and 3.035 s but saved 3.847 s on U-turn heavy. Coarse timing also helped there. These contrasts measure bundles within this design. They do not identify independent additive effects or a universally optimal budget.

### Safety and computation

Totals over 26 episodes per main arm. Time is the mean of episode averages in microseconds per policy call or engine tick on this host with concurrent workers. Native has no supervised computation. More frequent calls increase total work.

| Arm | Red intervals exceeding 90 s | Fairness overrides | Safety overrides | Maximum demand red (s) | Policy us | Engine us |
| --- | --- | --- | --- | --- | --- | --- |
| V1 — Fixed Timer | 459 | - | - | 93.0 | - | - |
| V2 — Smart Cyclic | 0 | 382 | 18 | 90.0 | 2.971 | 91.524 |
| V3 — Traffic Responsive | 0 | 295 | 25 | 90.0 | 19.016 | 94.976 |
| V4 — Adaptive Priority | 0 | 12 | 21 | 86.5 | 111.683 | 107.154 |
| V5 — Congestion Aware | 0 | 12 | 21 | 90.0 | 117.823 | 276.536 |

The unsupervised fixed cycle has 3×20 + 3×3 + 4×6 = 93 s of red under continuous demand. Its 459 crossings of the 90 s threshold are expected under that schedule. No supervised primary or removal run exceeded the target. Of 747 experimental green endings, 577 were voluntary, 147 were deadline-critical (137 proposals agreed and ten required overrides), two changed destination for fairness and 21 were maximum-green interventions. The common runner rejects faults, fallbacks, avoidable service violations, collisions, teleports, uncleared handovers and accounting gaps. None occurred in the completed experiments. All 22 safety cases matched the previous phase except computation time. The 520 shared baseline rows matched the archived matrix on every common non-timing field.

## Full evidence and limitations

The commands above write local CSVs under `outputs/saturation/`. Generated traffic data stays out of Git.

- `primary_metrics.csv` contains 800 rows across 130 main and 30 removal episodes, each with total and four direction rows. It retains hashes, all [existing measures](vehicle_actuated.md), sensor coverage, saturation, productive time and arrival error. Empty fields indicate unavailable measures.
- `comparison_native.csv`, `comparison_actuated.csv` and `comparison_adaptive.csv` give means, signed changes and percentage changes per metric and direction. The corresponding `differences_*.csv` files compare each seed directly. Percentages use the reference denominator and stay empty at zero.
- The `diagnosis`, `contrasts` and `primary` prefixes each include metrics, individual completed switches and lane tables. Inspect cause and override together. `replays.csv` contains both measurement windows for each intervention.
- Lane discharge counts include observed front entries during clearance. The startup and flow proxies do not measure passenger delay, downstream supply or causal lost capacity. Green service does not guarantee that an individual clears. Pending and unfinished counts remain in the report, with unfinished including active and pending vehicles. Results stop at 900 s without measuring eventual drain.
- Two development seeds at one intersection cannot demonstrate generalization. Keep the existing controllers available. A future RL study should retain the independent supervisor, represent phase age, remaining service time and partial observability, account for elapsed time across transitions, and evaluate pending demand and tail waits alongside throughput. Keep evaluator-only information outside policy inputs and reserve unseen seeds for Phase 5. No training was performed.

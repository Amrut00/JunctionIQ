# Phase 3.1 validation results

Windows, CPython 3.13.2, SUMO, TraCI and sumolib 1.29.0. See [design, assumptions, sources and commands](controller_design.md). All tests use the offline extended junction, 0.5 s steps, no warm-up or drainage. No evaluation seeds were used.

## Native baseline

Four 900 s episodes at seed 42. Compared every emitted outcome in benchmarks.preliminary with the retained Phase 2.2.3 run. Only the wall and query timing fields changed. The instrumented runtime also agreed with direct static replay on all episode summary fields. See [definitions and previous measurements](metrics.md).

|Case|Crossed|Mean / P95 stopped s|Max cumulative / continuous s|Missed ≥2 / ≥3|Peak pending|Pending vehicle-s|Wait incidents >60/90/120 s|Red incidents >90 s|
|---|---:|---|---|---|---:|---:|---|---:|
|Balanced|259|35.24 / 85.925|92.5 / 92.5|0 / 0|2|13.5|75 / 6 / 0|6|
|Heavy|649|100.35 / 264.2|431 / 95|169 / 59|68|15,135.5|828 / 72 / 0|26|
|Directional imbalance|265|88.99 / 307.6|413.5 / 100|60 / 30|30|7,750|286 / 18 / 0|6|
|U-turn heavy|309|91.40 / 236.6|333.5 / 98.5|70 / 18|3|85|349 / 61 / 0|22|

The native incident monitor uses stopped traffic on the full approach. The controlled supervisor separately tracks observed presence in the detector. Direct comparisons of incident counts across these definitions would be misleading.

## Controlled script matrix

Each row covers 180 simulated seconds with a fresh runner. These are integration probes, not controller performance rankings. The 22 episodes span 7,920 engine ticks. Scripted proposals arrive every five seconds except rapid, which cycles directions at every step. Balanced, heavy, directional imbalance and U-turn heavy use existing presets. Directional imbalance and minor always request north. Long requests east. All other non-rapid tests hold.

- Empty has no routes. Single has north only at 1,500 vehicles/hour. Minor adds one west request at 10 s and verifies its crossing.
- Surge multiplies south demand by five from 40 to 100 s. Long inserts an east competitor and launches a truck and bus from north at 9 s near the stop line. Both enter on yellow.
- Simultaneous places one straight car per side per second for the first 60 s, starting 95 m upstream subject to SUMO insertion. Both seeds exercise tied service deadlines.

Changes count state transitions. Releases count verified green starts after all red. Accepted and rejected count policy calls including those during locked stages. Safety counts enforced maximum-green overrides, separate from rejected unsafe proposals. Fair counts service-order overrides and early terminations. Green range is for completed greens. Competition measures the longest continuous portion with competing demand known at interval start. Red is maximum continuous demand-bearing red. A dash denotes no applicable interval. Times are simulated seconds except the final column. Latency is the mean local controller plus supervisor tick cost including decision logging, excluding TraCI, observation construction and reporting.

|Case|Seed|Changes|Releases|Accepted|Rejected|Safety|Fair|Green range|Competition|Red|µs/tick|
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
|balanced|42|14|4|26|10|1|4|10–45|36|90|69.73|
|heavy|42|15|5|26|10|1|4|10–45|30.5|90|73.72|
|directional_imbalance|42|18|6|18|18|1|3|11–45|35|90|71.76|
|uturn_heavy|42|14|4|27|9|1|4|10–45|39|90|80.82|
|empty|42|0|0|36|0|0|0|—|—|0|66.67|
|single|42|0|0|36|0|0|0|—|—|0|54.99|
|surge|42|14|4|26|10|1|4|10–45|36|90|63.42|
|minor|42|6|2|31|5|1|0|11–45|20.5|29.5|81.74|
|long|42|3|1|34|2|0|0|10–10|9.5|18.5|69.84|
|rapid|42|27|9|56|304|0|2|10–15.5|10|80|214.9|
|simultaneous|42|18|6|25|11|0|6|10–43.5|43|90|84.84|
|balanced|123|14|4|26|10|1|4|10–45|37|90|76.55|
|heavy|123|15|5|26|10|1|4|10–45|29.5|90|95.65|
|directional_imbalance|123|17|5|19|17|1|3|10–45|42|90|71.21|
|uturn_heavy|123|13|4|27|9|1|4|10–45|39.5|90|90.27|
|empty|123|0|0|36|0|0|0|—|—|0|66.0|
|single|123|0|0|36|0|0|0|—|—|0|66.91|
|surge|123|14|4|26|10|1|4|10–45|37|90|76.2|
|minor|123|6|2|31|5|1|0|11–45|19.5|28.5|71.27|
|long|123|3|1|34|2|0|0|10–10|9.5|18.5|71.58|
|rapid|123|27|9|55|305|0|3|10–17.5|10|82|271.43|
|simultaneous|123|18|6|25|11|0|6|10–43.5|43|90|87.88|

Totals were 256 changes, 81 releases, 682 accepted and 758 rejected proposals, 12 maximum-green and 55 fairness overrides. Every case with a transition recorded minimum yellow 3 s and minimum all-red 6 s. The shortest completed green was 10 s. The longest completed green was 45 s. Empty and single rested for all 180 s. Mean processing latency across equal-length runs was 89.88 µs/tick. Timing varies with host load.

All 22 rows recorded zero additional clearance time, avoidable violations, unavoidable violations, collisions, teleports, uncleared releases and unaccounted vehicles. These observations apply only to this matrix.

## Separate fault and boundary probes

With the long fixture at seed 42, a test-only speed command stopped the bus after internal entry. Yellow began at 10 s, all red at 13 s and extended waiting at 19 s. Normal bus motion resumed at 21 s. Rear clearance allowed east at 28.5 s, adding 9.5 s with no collision. The automated test also checks outgoing lane position against physical length. Separate deterministic tests keep clearance false or unknown through a two-second extension budget and verify latched fault and no release. A longer synthetic blockage deliberately forces missed targets. A signal mismatch test changes the indication between steps and verifies shutdown before time advances.

The randomized test replays 6,000 half-second proposals twice with seed 87, comparing the bounded logs and counts. Tests also cover empty and disappearing demand, moving queues, partial and completed greens, invalid inputs and a 63 s tight service target with a 7.5 s decision interval. No result establishes field safety, robustness to arbitrary telemetry corruption or fairness for individual road users.

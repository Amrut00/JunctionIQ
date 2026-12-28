# Extended simulation measurements

[Commands, inputs and definitions](extended.md) · [Legacy benchmark](scenarios.md)

## Trajectory audit

Each row sums seeds 42, 123 and 2026. No warm-up. Demand runs for 900 s followed by a separate 300 s drainage window. L/S/R/U counts scheduled movements. U entries and completions use the first internal and verified outgoing lane respectively through 1,200 s. C/M/A counts completed U-turns by car, motorcycle and auto. Active and pending together are unfinished trips, including vehicles already past the junction.

|Scenario|Scheduled|L/S/R/U|U entered/completed|C/M/A|Active/pending 900 s|Active/pending 1200 s|
|---|---:|---|---|---|---|---|
|low|238|45/137/51/5|5/5|0/4/1|22/0|0/0|
|balanced|895|182/487/176/50|50/50|27/15/8|98/0|0/0|
|heavy|2815|572/1567/553/123|123/123|54/54/15|730/238|380/35|
|directional_imbalance|1085|230/596/220/39|39/39|12/20/7|205/62|102/3|
|morning_rush|916|175/523/186/32|32/32|15/11/6|106/0|0/0|
|evening_rush|937|183/535/188/31|31/31|12/12/7|134/0|5/0|
|sudden_surge|1091|225/605/207/54|54/54|34/12/8|138/0|0/0|
|near_saturation|1637|325/925/317/70|70/70|28/31/11|258/1|0/0|
|mixed_traffic|895|182/493/173/47|47/47|18/21/8|100/0|0/0|
|Nine presets|10509|2119/5868/2071/451|451/451|200/180/71|1791/301|487/38|
|Separate U-turn stress|1227|135/219/356/517|492/490|260/163/67|314/0|51/0|

Realized preset shares were 20.16%, 55.84%, 19.71% and 4.29%. By 900 s, 10,208 inserted, 8,651 crossed including 398 U-turns and 8,417 arrived. By 1,200 s, 10,020 crossed and 9,984 arrived. The 525 outstanding trips concentrate in heavy, directional and evening traffic.

Stress used 420 vehicles/hour per approach and weights .10/.15/.25/.50. At 900 s, 942 crossed including 363 U-turns and 913 arrived. At 1,200 s, 1,176 arrived. Of the 51 unfinished trips, 25 U-turns had yet to enter and two were in progress.

All 30 final runs conserved scheduled = arrived + active + pending at both checkpoints. SUMO statistics showed zero collisions, teleports and emergency braking. Half-second trajectory checks found zero first internal observations under red and zero vehicles still internal or partly on the junction at handover. These sampled checks cover the tested schedules only. Per-run results go to outputs/extended/runs.csv.

The separate extended capacity probe used seeds 71, 83 and 97, 1,500 vehicles/hour per approach, left and straight weights 1/3 each, U-turn .10 and the remainder right. After two warm-up cycles, eight cycles per seed yielded 870.58 vehicles/hour per approach (N 859.91, E 876.72, S 881.90, W 863.79). Left, straight, right and U-turn service averaged 302.91, 308.41, 186.21 and 73.06. For lanes queued at both measurement boundaries, rates were 303.60, 307.46 and 258.74 for lanes 0–2. Cycle, mix and turn weights differ from legacy, so the difference cannot be attributed to U-turns alone.

## Matched performance

Serial runs on Windows, extended seed 42, 1,800 steps each, no warm-up. Observation, visual, full (visual plus analytics and history) and runtime (observation plus rolling insertion without edits) had matching schedules and episode summaries within each scenario. Times exclude final queries, serialization and shutdown. Step latency includes simulation and subscriptions. Bytes measure the last compact JSON observation, visual frame or dashboard. RSS is the Python working set at the end of each run. It excludes SUMO and can include allocator carryover from earlier runs.

|Demand|Mode|Startup s|Wall s|Sim s/s|Step mean/P95 ms|RSS MiB|Bytes|Wall ratio|
|---|---|---:|---:|---:|---|---:|---:|---:|
|Balanced|Observe|0.7085|0.9474|950.00|0.526/0.754|42.31|1110|1.000|
|Balanced|Visual|0.5276|1.4412|624.47|0.800/1.059|42.66|7200|1.521|
|Balanced|Full|0.5505|1.8158|495.64|1.008/1.323|43.59|18383|1.917|
|Balanced|Runtime|0.5250|0.9793|919.00|0.544/0.765|44.39|1110|1.034|
|Heavy|Observe|0.5408|3.9594|227.31|2.199/3.014|45.13|1129|1.000|
|Heavy|Visual|0.5344|7.0044|128.49|3.891/5.881|45.35|47609|1.769|
|Heavy|Full|0.5529|7.5851|118.65|4.213/5.966|46.15|59342|1.916|
|Heavy|Runtime|0.5404|4.1701|215.82|2.316/3.322|48.15|1129|1.053|

Full analytics updates averaged 0.1133 ms (P95 0.1758) balanced and 0.3298 ms (P95 0.6368) heavy. Each retained 300 samples. Chart payloads were 189,889 and 215,110 bytes respectively. Geometry was 26,029 bytes. Results are single-run measurements. On-demand group percentiles scan trip records and should be requested at the display cadence.

## Analytics at 900 seconds

|Demand|Inserted|Crossed|Queue|Stops|Cumulative wait mean/P95/max s|Unique ≥90 s continuous|Incidents|Exposure vehicle-s|Approach mean gap s|
|---|---:|---:|---:|---:|---|---|---:|---:|---:|
|Balanced|284|259|12|218|35.24/85.925/92.5|7 (2.46%)|7|11.5|4.69|
|Heavy|865|649|155|1489|100.35/264.20/431|85 (9.83%)|85|200.5|65.37|

Heavy had 229 active, 214 incoming, 388 with multiple stops, 1.596 stops per crossed vehicle, 86,804 stopped vehicle-seconds and median cumulative wait 84 s. Approach P95/max seconds were N 353.62/431, E 258.52/317, S 161.12/214 and W 239.15/313. Neither run recorded 120 or 180 s continuous waits. Several shorter waits can yield large cumulative times. On north_in_1, 35 halted vehicles reached 277.84 of 279.5 m with 69.23% occupancy, 21.5 s of continuous near-boundary blockage and 37 pending insertions. The classification was severe.

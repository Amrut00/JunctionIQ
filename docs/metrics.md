# Episode metrics and fixed-time measurements

The [pressure and delay comparison](adaptive_controller.md) extends the same tables with worst-direction delay, transition time and safety overrides. It computes paired changes against both native and vehicle-actuated control.

The [vehicle-actuated comparison](vehicle_actuated.md) applies these definitions across matched runs and adds observed service, green duration, transition and computation measurements.

All times are simulated seconds unless labelled otherwise. Each update covers one 0.5 s step, timestamped at its end. Pausing, client count and WebSocket sampling do not affect accumulation.

## Populations and existing calculations

- Episode counters in simulation/metrics.py track the full schedule, due demand, safe insertions (departed), insertion delays, pending demand, network arrivals, collisions and teleports. Active includes incoming, internal and outgoing vehicles. Unfinished means due minus arrived, including pending and vehicles still leaving the network. Crossed counts distinct vehicles reaching the outgoing edge. Throughput is 3,600 × crossed / elapsed seconds.
- Queue counts incoming vehicles below 0.1 m/s across full lanes. The detection zone covers only the last 100 m. Average queue is the integral of the sampled count divided by elapsed time, including empty steps. Peak is the largest simultaneous count for that group. The junction uses the sum at each step before taking the maximum. Directional peaks can occur at different times.
- Current waits come from TraCI uninterrupted waiting time. Current mean and maximum use all active vehicles in scope, including moving vehicles with zero wait. Speed averages active vehicles in m/s, displayed in km/h. Cumulative stopped time sums intervals below 0.1 m/s across a trip, excluding the insertion sample and insertion delay. Total stopped vehicle-seconds sums those times. Report mean, median, linear P95 and maximum include every inserted trip, including zero, active and arrived trips. Active waits are incomplete at the horizon. Crossing-only statistics freeze at exit.
- Existing analytics supply vehicle inspection, movement verification, grouping, occupancy and stop events. A stop requires at least 1 s below the threshold after reaching 1 m/s. Reaching 1 m/s rearms counting. Whole-lane occupancy is occupied length divided by lane length capped at 1. It is unavailable for movement or class subsets. Missing group statistics are null (dash in the dashboard). Legacy episode summary fields use zero for empty populations.
- Filters intersect origin, latest incoming lane, intended movement and vehicle type. The new group arrival rate counts insertions in the last 30 s scaled to vehicles/hour. History uses full-approach first entries and verified crossings for rolling arrival and discharge rates. Queue growth is the signed change over the same window in vehicles/minute. The window uses elapsed time during startup.

## New records and fairness

simulation/records.py keeps the first timestamp of each peak (0 for a queue that never formed), per-trip continuous and cumulative records with identity and incoming lane metadata, rolling counts and a half-second chart series. Records survive departures. Charts show active continuous waits, cumulative crossings, stage and cumulative green seconds. Report peaks span the entire episode.

Red duration includes red signal intervals even if empty. Time since green is zero during green and unavailable before the first green. Demand means at least one queued vehicle. Waiting for green with demand includes yellow. Demand-bearing red requires simultaneous red and demand. Both reset on loss of demand. The longest current waiter uses positive active continuous waits by origin. Historical continuous records and cumulative P95 remain available by origin in groups.approach.

Green counts include partial phases already started. Allocation divides each side's green seconds by all green seconds, excluding transitions. Vehicles per green counts first entries to internal lanes during that side's green divided by greens started. A green step is unused if no incoming vehicle is present anywhere on the approach and none entered the junction from it in that step. Utilization is 100 × (green seconds − unused seconds) / green seconds, aggregated by time. Upstream traffic can count as use even with no stop-line discharge. This measures presence and cannot establish saturation throughput.

Configure Python runs with `Runner(analytics=Settings(wait_limits_s=(60, 90, 120), red_limit_s=90), ...)` using Settings from junctioniq.simulation.analytics. These defaults only monitor. Each strict exceedance starts at the first over-limit sample, ends at the first sample out of exceedance, and counts once per vehicle or approach per threshold until cleared. Duration is end minus start, or current time minus start for open records with null end. A repeat after clearing counts again. Absent count keys mean zero. The older inclusive 90/120/180 s exposure counters remain separate.

## Preliminary fixed-time benchmark

Run `.\.venv\Scripts\python.exe -m benchmarks.preliminary` from the repository root. SUMO 1.29.0, extended presets with unchanged demand, seed 42, 900 s, 1,800 steps, no edits, warm-up or drainage. Fixed order N/E/S/W with 20 s green, 3 s yellow and 6 s all-red per side. Each visual runtime run matched the direct runner's episode summary exactly. All had zero collisions, teleports and unaccounted demand.

|Preset|Crossed|Mean s|P95 s|Max cumulative s|Max continuous s|Peak queue|Peaks N/E/S/W|Unfinished|Pending|
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|
|Balanced|259|35.24|85.925|92.5|92.5|25|8/11/13/9|33|0|
|Heavy|649|100.35|264.2|431|95|163|71/67/47/51|294|65|
|Directional imbalance|265|88.99|307.6|413.5|100|70|62/8/8/9|106|26|
|U-turn heavy|309|91.40|236.6|333.5|98.5|90|50/23/22/25|112|0|

|Preset|Wait incidents >60/90/120 s|Demand red >90 s|Max demand red s|Green utilization|Unpaced wall s|
|---|---|---:|---:|---:|---:|
|Balanced|75/6/0|6|92.5|96.62%|1.97|
|Heavy|828/72/0|26|93|96.78%|8.51|
|Directional imbalance|286/18/0|6|93|82.53%|3.54|
|U-turn heavy|349/61/0|22|93|96.78%|4.13|

Thresholds overlap. Do not sum columns or interpret incidents as distinct vehicles. Wall times measure the instrumented step loop only, excluding startup, reporting and browser work. One seed is preliminary. Compare matched horizons, demand edits and seeds and always include pending demand alongside wait statistics.

## Phase 2.2.3 fairness and incomplete observations

All new results live under equity in the report. Counts start over on a new episode. Settings in junctioniq.simulation.analytics control monitoring independently of the signal program. The following are defaults.

- **Cumulative wait** counts an inserted ID once per strict threshold above 120, 180 or 300 stopped seconds. Movement resets continuous waiting but preserves cumulative time. first_exceedances records the first over-limit step with ID, approach, latest incoming lane, movement and class. A single vehicle can appear in all three counts.
- **Missed green** requires presence on the relevant incoming approach immediately before its green and on every sample through the end of that complete fixed-time green. An arrival during green is excluded. An entry on the last green step is served. A partial final green adds nothing. A green that ends at the horizon counts. Two and three are overlapping counts of vehicles missing at least that many greens, maximum is per vehicle. Zone and upstream count missed opportunities, classified by the front bumper at green onset within or beyond the detector (default 100 m). A distant vehicle may still be travelling freely. These counts alone cannot establish avoidable starvation.
- **Approach residence** measures insertion to first observed internal lane, falling back to the first outgoing sample if internal observation was skipped. Zone residence starts at the first in-range incoming sample. Both include moving time. Insertion uses SUMO departure time at step start, detection and entry use sample ends, with up to one step of sampling uncertainty. trips includes elapsed residence, first timestamps, incomplete flags and per-ID missed greens. residence includes ongoing durations through the snapshot. completed_residence and completed_zone use only observed entries, excluding missing zone observations for the latter. Each distribution reports count, mean, linear P95 and maximum. Incomplete observations are lower bounds.
- **Pending** tracks current and maximum simultaneous SUMO insertion backlog, including individual approaches. vehicle_s integrates the count at every step times step length. This includes realized insertion delays plus elapsed delay of still pending requests. insertion summarizes realized delays for inserted IDs including zeros. pending_trips lists uninserted IDs and elapsed delay separately. Never add pending a second time to unfinished. Pending requests have no approach residence yet.
- **Active warnings** retain a single onset timestamp per condition, origin and affected ID where applicable. Defaults are continuous wait over 60 s, cumulative wait over 120 s, at least two missed greens while incoming, any lane at least 75% occupied, a backlog growing to at least five pending requests per approach, and demand red over 90 s. Backlog warnings persist until below threshold. Occupancy is a storage proxy. Cumulative alerts retire on departure, historical exceedances remain. Configure wait_limits_s, cumulative_s, missed_limit, storage_ratio, pending_limit and red_limit_s in Python. Warnings do not change signal decisions.

### Matched validation

Same four inputs and procedure as above. No edits, warm-up or drainage. Each instrumented episode summary matched its direct run. All four crossing totals also matched Phase 2.2.2. All safety and reconciliation counters remained zero.

|Scenario|Crossed|Unique >120/180/300 s|Missed ≥2 / ≥3|Max missed|Max residence s|Max realized insertion s|Peak pending|Pending vehicle-s|
|---|---:|---|---|---:|---:|---:|---:|---:|
|Balanced|259|0/0/0|0/0|1|122.5|4|2|13.5|
|Heavy|649|287/128/28|169/59|5|565|253.5|68|15,135.5|
|Directional imbalance|265|86/47/18|60/30|4|529.5|225|30|7,750|
|U-turn heavy|309|131/50/8|70/18|3|430.5|4.5|3|85|

Heavy traffic had 9,104.5 realized insertion-delay seconds and another 6,031 seconds accrued by 65 pending vehicles. Average insertion delay for inserted vehicles alone was 10.53 s. A low completed-only mean can hide an unresolved backlog.

## Phase 3.1 executed intervals

Missed-green accounting now closes a cohort on the worker's last executed green sample. Native programs use SUMO's next switch. Scripted runs use the authorized green-to-yellow boundary. A held green stays one opportunity regardless of duration. A vehicle entering the junction on the last green sample is excluded. The [supervisor ledger](controller_design.md) uses presence in the configured observation zone. The original full-lane stopped-demand measures above remain independent. See [native regression and scripted results](safety_validation.md).

## Controller boundary

Future policies may consume the common Observation only. Respect source, timestamp, validity and missing directions. Available inputs include the 100 m zone's counts, halted queues, extent, mean speed, current mean and maximum wait, entries and rolling rates, lane counts and queues, plus signal stage, colors, green side, timing and transition state.

Keep full-network truth, vehicle identities, hidden route intentions, future schedules, pending plans, runtime event logs, privileged trip histories, reports and outcomes outside policy inputs. Evaluation runs can use these to score decisions. The controller and observation interface are unchanged.

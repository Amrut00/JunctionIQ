# Phase 1.4 simulation guide

## Run from the repository root in PowerShell

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m junctioniq.simulation.live --extended --gui --speed 10 --duration 232
& $py -m junctioniq.simulation.live --uturn-heavy --gui --speed 30 --duration 116 --interval 116 --group movement
& $py -m junctioniq.simulation.live --extended --scenario heavy --group lane
& $py -m junctioniq.simulation.live --extended --group movement
& $py -m junctioniq.simulation.live --extended --group type
& $py -m junctioniq.simulation.live --extended --duration 120 --interval 30 --surge north --events outputs/log14.json --group type
& $py scripts/check_environment.py
& $py -m pip check
& $py -m pytest -q
& $py -m junctioniq.simulation.validate
& $py -m benchmarks.baseline --workers 3
& $py -m benchmarks.extended
& $py -m benchmarks.capacity --extended
& $py -m benchmarks.dashboard
```

The GUI closes at the horizon. All performance and trajectory experiments below used SUMO 1.29.0, CPython 3.13.2 and 0.5 s steps. Keep generated reports in ignored outputs. See [legacy inputs and results](scenarios.md).

## Physical layout and signals

Use `load("balanced", network="extended")` or set `"network": "extended"` in custom JSON. Default legacy builds retain 12 movements, four types, original random draws, static route replay and 20/3/3 s timings. Both builds disable automatic turnarounds. Only extended builds include [explicit central connections](../scenarios/four_way/network/uturn.con.xml). The network cache distinguishes variants. Rebuild from plain XML with netconvert.

Each cell gives destination and observed SUMO link index. Columns give incoming and outgoing lane numbers. The stable identifier includes both edge and lane pairs, e.g. `north_in_2->north_out_0`. Read linkIndex from each build. Compatible movements can share an index. Conflicting origins cannot.

|Origin|Left 0→0|Straight 1→1|Right 2→2|U-turn 2→0|
|---|---|---|---|---|
|North|East 8|South 9|West 10|North 11|
|East|South 4|West 5|North 6|East 7|
|South|West 0|North 1|East 2|South 3|
|West|North 12|East 13|South 14|West 15|

On the 279.5 m approaches the 3.5 m lanes sit 8.75, 5.25 and 1.75 m left of the road axis in travel order from outer to inner lane. Turning from the median lane to the outer lane spans 10.5 m between centerlines. The north path starts at (301.75, 320.50), passes (297.45, 315.43) and ends at (291.25, 320.50) in metres. The two internal parts measure 6.78 and 8.73 m. All four rotations stay within the central 41 m square. The nominal connection speed is 3.5 m/s. With speed factors the largest sampled U-turn speed was 4.53669 m/s.

North, east, south and west run exclusively in sequence. Right and U-turn traffic queue together and diverge under the same stage. A 60-vehicle test ran left and through traffic alongside both turns on all arms. All arrived, including eight U-turns each for cars, motorcycles and autos. The 30-run trial with 3 s all-red found 16 vehicle observations with uncleared rears at handover. For example, at 806 s in heavy seed 42 a car had advanced only 3.47135 m onto its exit. Extended mode therefore defaults to 20 s green, 3 s yellow and 6 s all-red per origin (116 s cycle). The repeated audit found zero residuals. Custom timings require fresh checks.

## Synthetic movement and vehicle assumptions

Extended demand draws type first and then movement. Set `turns` or replace a direction in `turns_by_side` with a complete object like `{"left":0.2,"straight":0.55,"right":0.2,"uturn":0.05}`. Use zero U-turn weight to disable it and redistribute the balance. The eligible list can narrow car, motorcycle and auto. Other types draw from the first three weights divided by their sum. A positive U-turn share needs eligible traffic and an all-U-turn distribution needs exclusively eligible traffic. Bus and truck U-turns are prohibited. The realized overall share varies with the mix and random draws.

|Mix (%)|Car|Motorcycle|Auto|Bus|Truck|
|---|---:|---:|---:|---:|---:|
|Legacy balanced|55|30|0|5|10|
|Extended default|45|30|10|5|10|
|Extended mixed_traffic|25|40|10|10|15|

[Auto-rickshaw](../scenarios/four_way/auto.rou.xml) uses passenger class with passenger/hatchback shape and RGB (195,230,25). Length × width is 2.7 × 1.4 m, minimum gap 1.8 m, acceleration 1.8 m/s², deceleration 4 m/s² and maximum speed 11.11 m/s. Desired speed factor is 1 with zero deviation. These experimental settings retain lane-based driving without filtering or empirical calibration.

## Dashboard contract 1.4

```python
import json
from junctioniq.simulation.analytics import Settings
from junctioniq.simulation.runner import Runner

with Runner(scenario="heavy", network="extended", seed=42, mode="visual",
            analytics=Settings(sample_s=1, retain_s=300)) as r:
    geometry = r.geometry
    r.step(300)
    a = r.analytics
    print(a.group(approach="east", movement="straight", type="auto"))
    print(a.group(lane="north_in_2", movement="uturn"))
    print(a.inspect("east_00008"))
    print(a.fairness())
    json.dumps([geometry, r.visual, a.dashboard("east_00008"), a.charts()], allow_nan=False)
```

- Fetch geometry once per network. It supplies bounds, junction polygons, road_boundaries, lane shapes, widths, boundaries, direction vectors, permitted movement IDs, stop_segments and movement records with ordered internal lane references. Follow those references for turn polylines.
- Visual snapshots contain time_s, signal, remaining_s and vehicle records described in [runner](runner.md). Native remaining duration uses the fixed program's next switch. In [controlled tests](controller_design.md), remaining_s is null and mandatory_remaining_s identifies the known minimum time for the next interval. Dashboard adds lanes, intersection, approaches, movements, types and optional selected vehicle. In observe mode vehicles and remaining_s are null. Charts and geometry are separate. Controller observations stay unchanged and exclude route intentions and future demand.
- Enable analytics with True or Settings in observe or visual mode. Query group() for the intersection, filter by any combination of approach, lane, movement and type, or call groups(dimension). Metadata survives arrival. Lane follows the last incoming lane. Movement denotes route intent. A crossing counts once upon confirmed exit from the correct origin to the planned outgoing edge. Crossing wait and stops freeze there. Internal and departing vehicles remain active.
- Active speed, current continuous wait, moving and halted cover all active rows. Queue counts incoming vehicles below 0.1 m/s. Extent is the largest stopped rear distance from a stop line, clipped to lane length. Throughput uses crossed vehicles per elapsed episode hour. Cumulative stopped vehicle-seconds, median, P95 and maximum include every inserted vehicle so far, excluding insertion delay. Empty means and quantiles are null. Congestion belongs only to whole lanes.
- inspect(id) returns null for unknown or future IDs. Pending, arrived and missing records retain known timing and trip facts without live coordinates. Active records add current lane, edge, position, clockwise heading from north, speed, dimensions, distance, current wait and travel so far. Status is approaching, queued, crossing or departing. Expensive details are fetched on selection. At 150 s in heavy seed 42, east_00008 was an auto crossing :center_5_0 at (303.71, 294.75), 270°, 6.391 m/s, with one stop and 89 s stopped.
- charts() returns samples and phase_changes. The default deque keeps 300 one-second samples. Simulation time drives sampling and reset clears history. Queue, pending, active wait, congestion counts and active type and movement counts are instantaneous. Arrivals (insertions), crossings and hourly throughput cover the last sample interval. Crossed is cumulative. Directional records include incoming queues and waits, cumulative crossings and rolling entry data. Stream samples externally for longer retention. Per-trip counters grow with episode demand.

### Congestion, stops and fairness

Lane occupancy estimates the fraction covered by vehicle bodies clipped at entry. Storage estimates remaining slots as floor(length / 7 m) less current count, floored at zero. Relative speed uses the lane limit. Raw queue_ratio uses the furthest stopped rear. A separate connected chain bridges at most 10 m between stopped vehicles starting at the stop line. At least two stopped vehicles and 85% connected coverage indicate proximity to the boundary. Five continuous seconds trigger spillback. Pending insertions remain separate.

Score is the larger of connected coverage and occupancy times the fractional speed deficit (clamped at zero). The experimental free, light, moderate, heavy and severe bands start at 0, .05, .25, .55 and .85. Settings controls thresholds, gap, persistence and storage.

A vehicle must reach 1 m/s to arm each stop, then stay below the halt threshold for 1 s. Stationary insertion alone contributes no stop. Continuous waits reaching 90, 120 and 180 s trigger warning, severe and critical incidents once per uninterrupted threshold excursion. Exposure sums sampled vehicle-seconds at or above the threshold. Percentages count unique IDs among inserted vehicles. Approach P95 and max use cumulative stopped time. Mean disparity spans nonempty approaches and is null with fewer than two.

## Runtime replay

```python
with Runner(network="extended", runtime=True, seed=42) as r:
    r.step(60)
    r.trigger_surge("north", 2.5, 60)
    r.set_arrival_rate("east", 600)
    r.pause_arrivals("south")
    r.inject_vehicles("west", 15)
    log = json.loads(json.dumps(r.runtime.log))
    routes = r.runtime.replay_routes()
with Runner(network="extended", seed=42, runtime=True, events=log) as replay:
    replay.step(1800)
```

Use the same scenario, seed, step, versions and ordered log. Save interactive changes before reset, which starts from constructor inputs. Python holds future routes and sends only departures due now via TraCI route.add and vehicle.add before advancing SUMO. Active and already submitted pending vehicles remain untouched. This adds per-departure calls and regenerates the edited future schedule on changes.

Events use op, approach, value, time_s and duration_s on the step grid. Immediate edits can precede already scheduled changes. The log sorts by time and preserves submission order at ties. Absolute rates replace subsequent base segments until changed again. Pause suspends arrivals until `resume_arrivals(approach)` or a new absolute rate. Surge multipliers compose by multiplication over half-open intervals within the horizon, then the underlying rate resumes. Reductions thin baseline arrivals and increases superpose seeded exponential gaps. Explicit injections at the event timestamp survive rate changes. Controller state never seeds the schedule. See [backend examples](backend.md).

The 120 s CLI demo applied 2.5× north demand during [30,90) s. Scheduled count rose from 37 to 46. Nine additions fell between 34.5 and 85.5 s. All 46 inserted, 14 crossed, 9 arrived and 37 remained active with none pending.

See [measurements](extended-results.md) for audit results and runtime costs.

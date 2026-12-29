# TraCI runner and measurements

For Phase 1.4 see the [dashboard contract, inspection and rolling replay](extended.md) and [matched mode measurements](extended-results.md). Use `Runner(network="extended", mode="visual", analytics=True)` for all dashboard fields. Runtime insertion is independently opt-in with `runtime=True`. Defaults and the earlier measurements below use legacy static replay.

## Controlled experiments

For [pressure and delay control](adaptive_controller.md) pass `controller_factory=Adaptive` from `junctioniq.controllers.adaptive`. The optional `Approach.flow` field carries ten-second discharge and queue trends, observed service, near occupancy and saturation durations. These aggregates are sampled every step. The existing `Detection` fields are unchanged.

For [vehicle actuation](vehicle_actuated.md), pass `controller_factory=VehicleActuated` from `junctioniq.controllers.actuated`. Keep the default 100 m detector. The optional approach detection field carries 15 m presence and timestamps for near presence and 40 m entry, sampled every step. Insufficient coverage triggers fallback for this policy.

Pass a fresh policy factory through `controller_factory` with `network="extended"` in observe or visual mode. See the [scripted example and safety contract](controller_design.md). The native program remains the default. With controlled analytics enabled, the episode report adds control decisions, service history and transitions. After a fault the runner closes the child process. Inspect `run.control.engine.fault` and the bounded transition log before reset.

## Lifecycle

Switching scenarios with `reset(scenario="heavy")` retains the network variant, eligibility and signal timings unless overridden. Pass `network="legacy"` explicitly to return to twelve movements. The [local backend](backend.md) uses its own dedicated worker and recreates a Runner on initialization.

Run from the repository root with the project interpreter. Localhost TCP must be permitted.

```python
from junctioniq.simulation.runner import Runner

with Runner(seed=42, mode="visual") as sim:
    road = sim.geometry
    sim.step()
    obs = sim.step(163)  # 82 seconds total at 0.5 s per step
    print(obs.to_json())
    print(sim.visual, sim.metrics.summary("north"))
    sim.reset()
    while not sim.done:
        sim.step()
```

Use start() and close() explicitly outside a context manager. Each instance owns its child, port, unlabelled connection and temporary network and schedule. One process caches immutable network bytes by XML content and signal timings. A reset starts a fresh child and clears counters. Pass reset(seed=123) to change the seed. Pass scenario as a preset, dictionary or JSON Path. An explicit routes XML element overrides generated demand. See [scenario configuration](scenarios.md). Use distinct output_dir paths when retaining SUMO trip, summary and trajectory files. A reset with the same output path overwrites those files.

The runner reads dt from SUMO. time is the end of the latest simulation step in seconds. done reports no expected vehicles and is advisory, allowing fixed horizons and empty-road stepping. With speed=None the runner never deliberately sleeps. A positive speed is the target simulated seconds per real second. Slow hosts fall behind without skipping simulation steps. gui=True selects SUMO-GUI independently of data mode. Its internal delay is zero so the runner owns pacing. Ctrl+C in the live command exits through context cleanup. Startup uses a 15 s child watchdog by default, separate from netconvert's 30 s per pass. Closing has a bounded handshake and a process termination fallback.

| Mode | Data |
|---|---|
| simulation | Clock and completion only |
| observe (default) | Adds observation and separate episode metrics |
| visual | Adds per-step visual data. Access geometry once when needed |

One context subscription centered on the junction covers this whole network within 1,000 m. Simulation events and traffic lights use their own subscriptions. No per-vehicle polling is needed. The adapter assumes the existing single intersection, three dedicated lanes and uniform colors across each approach's signal links.

## Controller contract

[Example from seed 42 at 82 seconds](observation.json). JSON keys follow north, east, south, west. Only pass the Observation to policies.

| Field | Meaning |
|---|---|
| time_s, source | End-of-step simulation seconds and source identifier (sumo here) |
| valid, missing | Overall validity and field paths with unavailable data. Complete simulation samples use true and an empty array. Empty roads are valid. |
| approaches | Four direction records defined below |
| signal.stage | Current indication such as north_green, north_yellow or all_red |
| signal.green, colors | Active green direction or null, and each direction's red, yellow or green indication |
| signal.elapsed_s, green_s | SUMO spent duration in seconds, and elapsed green only (zero in transitions) |
| signal.transitioning | True for yellow and all-red |

Signal values describe the interval just simulated. At 20.0 s SUMO still reports north green with 20 s spent. At 20.5 s it reports north yellow with 0.5 s spent. No next-stage timings or vehicle identities are included.

Only incoming vehicle fronts within distance metres of the stop line are visible. Default distance is 100 m, clipped to lane length. The stop line and upstream boundary are inclusive. Empty aggregates return zero.

| Approach field | Meaning |
|---|---|
| vehicles | Count visible, including moving vehicles |
| halting, queue | Same count of speeds strictly below threshold (default 0.1 m/s) |
| extent_m | Largest visible halted rear distance across lanes, clipped at the observation boundary. Front distance equals lane length minus lane position. Add vehicle length for the rear. Isolated stops count including intervening gaps. Empty queues have extent zero. |
| speed_mps | Arithmetic mean speed of all visible vehicles in m/s |
| mean_wait_s, max_wait_s | Mean including zeros and maximum of current continuous TraCI waiting seconds over visible vehicles. SUMO's own waiting threshold remains fixed if the queue threshold changes. |
| entries | First sightings of distinct vehicles on this approach in (time minus window, time]. Default window 30 s. A lane change cannot generate another arrival. |
| rate_vph | Entries times 3,600 divided by the smaller of elapsed seconds and window. Zero at time zero. Short windows can produce high estimates. |
| lane_counts, lane_queues | Vehicle and halted counts in physical left, middle, right order (indices 0, 1, 2) |

## Evaluation only

metrics.full applies the approach contract over full incoming lanes. metrics.summary() reports the episode. Pass a direction to restrict the population to that origin. Empty denominators return zero.

- scheduled includes the whole schedule. due counts requested departure times strictly before the current step end. departed counts actual insertions. pending is SUMO's insertion queue, active is currently visible to the full network subscription, arrived counts destination completions. future counts departures at or after the current step end. outstanding_due and its alias unfinished count due vehicles without arrivals. remaining_scheduled also includes future demand. unaccounted counts due IDs outside pending, active and arrived. Investigate nonzero values including possible temporary teleports.
- crossed counts the first outgoing-lane sighting per ID on this single-junction network. The runner separately flags any missing preceding internal sample in skipped_internal. throughput_vph is crossings times 3,600 divided by elapsed seconds. Check metrics.crossed for the ID set. A final destination arrival is a separate event.
- queue sums full incoming queues. peak_queue is the largest simultaneous count. mean_queue integrates each post-step queue times dt and divides by elapsed simulation seconds.
- metrics.wait stores cumulative stopped seconds per inserted ID on all edges, including unfinished trips. Each low-speed sample contributes dt except the insertion instant, which has no preceding travel interval. stopped_vehicle_s is the sum. mean_wait_s, median_wait_s, p95_wait_s (linear interpolation) and max_wait_s use all inserted IDs including zero waits. No rolling waiting memory is used. The supplied routes have no intentional stops.
- metrics.travel and mean_travel_s use actual arrival minus insertion time for completed trips only. metrics.delay and mean_delay_s use insertion minus scheduled time for all inserted IDs. delayed counts positive delays. pending_delay_s sums elapsed delay for still pending vehicles. These delays are separate from stopped time.
- inserted_delay_s sums realized insertion delays. inclusive_delay_s adds stopped_vehicle_s, inserted_delay_s and pending_delay_s. mean_inclusive_s divides this sum by due (zero for no due demand). This excludes future demand and omits moving time loss. Pending delay stops accruing at insertion and is replaced by the realized value.
- signal_changes counts indication changes including yellow and all-red, excluding initialization. collisions counts SUMO collision records and teleports counts starting teleport events. These three are network-wide only.

## Rendering only

visual contains time_s and vehicles, including internal lanes. Each record has id, type, front-bumper center x and y in local metres (east and north positive), heading in degrees clockwise from north, speed_mps, length and width in metres, lane and edge IDs, current wait_s and configured type color as RGBA bytes. Static geometry is lazily cached per run. bounds is xmin, ymin, xmax, ymax. lanes maps IDs to shape polylines and width in metres, including internal lanes. junctions contains polygon points. stop_lines are incoming lane centerline endpoints. movements carries SUMO connection attributes including from, to, fromLane, toLane, via, tl, linkIndex and dir. XML attributes are strings.

## Performance and verification

Windows, CPython 3.13.2, SUMO 1.29.0. Each unpaced headless run measured 1,800 steps over 900 s without warm-up. Startup includes child launch, subscriptions and the first cold network build. Wall time excludes startup and shutdown. Extraction times are Python-side processing after the subscription response. Network I/O, subscription decoding and evaluation contribute to wall time. Rendering, JSON export and diagnostic XML are excluded. One run per cell, so expect machine-load variation.

| Seed | Mode | Startup s | Wall s | Steps/s | Sim s/s | Obs mean / P95 ms | Visual mean / P95 ms |
|---|---|---:|---:|---:|---:|---|---|
|42|simulation|0.8073|0.2194|8206.0|4103.0|—|—|
|42|observe|0.5280|0.9114|1974.9|987.5|0.0438 / 0.0579|—|
|42|visual|0.5306|1.4279|1260.6|630.3|0.0464 / 0.0599|0.0190 / 0.0253|
|123|simulation|0.5325|0.2109|8535.4|4267.7|—|—|
|123|observe|0.5412|1.0141|1774.9|887.5|0.0470 / 0.0614|—|
|123|visual|0.5423|1.6593|1084.8|542.4|0.0505 / 0.0625|0.0224 / 0.0282|
|2026|simulation|0.5350|0.2174|8280.3|4140.1|—|—|
|2026|observe|0.5408|0.8809|2043.3|1021.7|0.0443 / 0.0566|—|
|2026|visual|0.5273|1.3437|1339.6|669.8|0.0454 / 0.0576|0.0172 / 0.0233|

Nine separate audit runs matched schedule bytes, trip records and six-decimal FCD trajectory bodies across modes for each seed. The 100 s reference test checks visible counts, queues and crossing counts at each step against FCD. FCD uses interval start labels, so compare its 99.5 s frame to the runner at 100 s. Counts and trip times matched exactly at the default threshold. No numerical tolerance was needed for tested samples. Continuous positions near region boundaries can round in exported XML.

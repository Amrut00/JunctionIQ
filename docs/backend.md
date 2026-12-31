# JunctionIQ local backend 2.1

## Qualified local inference

[Restore B-123](dashboard.md#restore-the-qualified-model) for optional AI. GET /scenarios preflights the checkpoint and reports `unavailable` with `live=false` on failure. Initialization rejects unavailable AI with 422 before replacing the current episode. Compare closes invalid selections with 1008. The process caches the digest-verified CPU network in evaluation mode. Each runner owns a new encoder, causal history and counters. No external inference, weight upload or fallback controller is used.

The shared Phase 4.4.6 Independent policy tracks half-second observations and encodes 95 features at eligible whole seconds. Runner pauses for external proposals. The engine supplies the legal mask and validates execution independently, retaining minimum green, competing cap, yellow, verified clearance and fairness. No V5 schedule is consulted. Playback speed changes wall time only.

Analytics exposes the latest event, latest eligible policy and last scored event under `decisions.latest`, `policy` and `neural`. History and report events carry policy reason (review, mandatory or single), model, interval, voluntary switches and neural count. Legal flags follow HOLD, north, east, south, west. Logits insert SWITCH after HOLD and use null for masked scores. Only actual forwards have logits and latency_us, measured through selection. Compare exports the most recent decision per arm. GET /benchmarks adds the published primary qualification means even without local rule-based files.

## Windows quick start

From the repository root in PowerShell with the [local SUMO setup](../README.md) installed, use one server process. Each process would create its own simulation.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --only-binary=:all: -r requirements.txt
& $py -m uvicorn junctioniq.api.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio
```

In a second PowerShell terminal, verify one snapshot. Omit `--once` to watch continuously. Ctrl+C disconnects the watcher. Stop the server with Ctrl+C in its own terminal.

```powershell
.\.venv\Scripts\python.exe scripts/live_client.py --once
```

In another terminal, try the following sequence. The generation returned by initialization replaces the old generation for all clients.

```powershell
$base = 'http://127.0.0.1:8000'
Invoke-RestMethod "$base/health"
$g = (Invoke-RestMethod "$base/simulation/status").generation
$setup = '{"scenario":"heavy","seed":42,"duration":180,"network":"extended","controller":"adaptive"}'
$s = Invoke-RestMethod "$base/simulation/initialize?generation=$g" -Method Post -ContentType application/json -Body $setup
$g = $s.generation
Invoke-RestMethod "$base/simulation/step?generation=$g" -Method Post
Invoke-RestMethod "$base/simulation/speed?generation=$g" -Method Post -ContentType application/json -Body '{"speed":5}'
$surge = '{"op":"surge","approach":"north","value":2.5,"time_s":30,"duration_s":60}'
Invoke-RestMethod "$base/simulation/events?generation=$g" -Method Post -ContentType application/json -Body $surge
Invoke-RestMethod "$base/simulation/events?generation=$g" -Method Post -ContentType application/json -Body '{"op":"inject","approach":"west","value":15}'
Invoke-RestMethod "$base/simulation/start?generation=$g" -Method Post
Start-Sleep -Seconds 3
Invoke-RestMethod "$base/simulation/pause?generation=$g" -Method Post
Invoke-RestMethod "$base/analytics/group?approach=north&lane=north_in_2&movement=uturn&type=car"
Invoke-RestMethod "$base/analytics/summary"
Invoke-RestMethod "$base/simulation/events"
Invoke-RestMethod "$base/simulation/stop?generation=$g" -Method Post
```

## Controller selection and execution

The additive `validation` object on GET /scenarios lists the ranking criterion and published means in seconds. Its rows are presentation metadata. Only entries in `controllers` with `live=true` can initialize a shared session. Only the qualified learner can be live. The `double_dqn_exact` validation key denotes AI V2.1 — Double DQN Exact, which uses the same algorithm identifier as AI V2. Reports retain `controller_id` and use the versioned display name in `controller`. See the [catalog](../README.md#controller-catalog).

GET /scenarios returns controller IDs, names, badges, categories, descriptions, supported networks, default parameters, diagnostic fields, live availability and supervisor timing. Choose `native` (default), `actuated`, `adaptive` `saturation` or available `expert_guided` (one-second proposals) in POST /simulation/initialize. The research-only `cyclic` ID is accepted for comparison. The server rejects unknown IDs and controlled legacy requests before replacing the current runner. Each accepted change creates a fresh generation and retains playback speed. The browser resubmits the scenario, seed and horizon. No endpoint accepts raw actions or changes policy weights.

Status, configuration, static packets, frames and analytics identify the controller. Full reports include `controller_id` and the existing human-readable controller name. Supervised reports include the control ledger. The 2.1 envelope retains its kind, generation, monotone seq and time_s. Reconnecting gets a fresh cursor. A latest-only frame mailbox can skip visual samples. The worker records decisions on every simulated step before publishing.

- Native frames use remaining_s from SUMO. Controlled frames set it to null. signal describes the step just executed. timing contains mandatory seconds left in that indication, the minimum and competing maximum, next evaluation if within the horizon, competing demand, reserved direction and the supervisor stage at the boundary. A reservation can precede the next displayed indication. Waiting means clearance has been extended.
- Analytics includes decisions.latest, meaningful and, when available, the last green policy record, counters and service history. Full logs travel only on request. GET /analytics/decisions?generation=G returns newest records first. Use kind=all, extensions, changes, safety, fairness or sensor. The exclusive before cursor takes the last returned id. Limit defaults to 30 with a maximum of 100. Records are bounded to 4,096 per generation. A stale generation returns 409.
- GET /benchmarks reads outputs/saturation/primary_metrics.csv or, when absent, outputs/adaptive/metrics.csv, validates finite measurements, required columns, unique profile/seed/arm/side coverage, 900 s totals and hashes against regenerated demand. It returns equal-seed means for five primary controllers in Phase 3.5 or four in Phase 3.3. Incomplete or invalid results yield an empty rows array and regeneration guidance in the UI. This checks consistency, not provenance of arbitrary edited values.

## Matched comparison protocol

Open a separate WebSocket at ws://127.0.0.1:8000/compare. Send one JSON setup within 15 s, for example `{"scenario":"heavy","seed":42,"duration":900,"a":"native","b":"adaptive"}`. The connection is the comparison lifetime. The initial seq 0 response includes geometry, SHA-256 hash and both arms at time zero. Each text message `step` returns one paired packet after both clocks advance 0.5 s. Each arm includes its own vehicles, signal, metrics by direction and junction, and latest execution. The browser checks both timestamps and sequence before drawing. Only one step is outstanding. Speed and pause control request pacing. No steps are skipped to catch up.

One dedicated thread per pair owns two headless SUMO processes with distinct TraCI connections and temporary directories. Both parse the same pre-generated route bytes with identical seed, network and duration. The server checks both hashes and uses the Phase 3.2 Trace definitions. There are no live traffic edits in Compare. A maximum of two pairs can coexist alongside the shared live session. End of horizon, disconnect, ten minutes idle, failure or cancellation closes the pair. Reset opens a new connection. A paused or completed pair is local to the tab and cannot be resumed after a refresh.

## Ownership and controls

A dedicated thread owns one headless Runner and every TraCI operation. The ASGI loop awaits futures from a 64-command FIFO. JSON strings cross the thread boundary. The worker uses monotonic deadlines and advances SUMO by 0.5 simulated seconds each step until the configured horizon, including empty periods. Playback changes only the deadline. SUMO remains available for inspection at the horizon. Stop or shutdown releases its process and temporary files.

The service starts paused in extended balanced traffic with seed 42, 900 s horizon and 1× playback. Keep it on loopback. Browser origins are restricted to HTTP localhost or 127.0.0.1 on ports 5173 and 8000. Non-browser clients without Origin are accepted. Anyone with local access can control this session. There is no authentication, persistence or distributed coordination.

Open [interactive API docs](http://127.0.0.1:8000/docs) while running. All POST paths require the current integer `?generation=G` from status. Requests are checked when executed. Concurrent commands are serialized. Refresh after 409. Repeating start, pause, resume, speed or stop in their target states is harmless. Each accepted step or injection is a separate action. Inspect state or the event log before retrying an ambiguous request.

|Method and path|Meaning|
|---|---|
|GET /health|Worker liveness. Check simulation status separately for SUMO errors.|
|GET /scenarios|Controller registry, presets, variants, speeds and step length|
|GET /simulation/status|Generation, state, time_s, speed, scenario, seed, duration, network and error|
|GET /simulation/config|Resolved initial configuration|
|POST /simulation/initialize|Replace session and pause. JSON accepts scenario, seed (0 to 2147483647), duration (0.5 to 3600 s on the grid), network (extended or legacy) and controller. Omitted fields take startup defaults. Use this endpoint to change seed or scenario. U-turn stress requires extended.|
|POST /simulation/start or /simulation/resume|Run from current paused time|
|POST /simulation/pause or /simulation/step|Pause or advance one paused step|
|POST /simulation/reset or /simulation/restart|Recreate the configured session paused or running respectively. Clears live edits and history. These and initialize increment generation and retain playback speed.|
|POST /simulation/speed|JSON `{"speed":10}`. Choices 0.5, 1, 2, 5, 10 and 20|
|POST /simulation/stop|Release SUMO. Reset, restart or initialize to use it again.|
|GET or POST /simulation/events|Read the ordered log or submit an event|
|GET /analytics|Current full dashboard aggregates including fairness, incoming lane heat and detection zone|
|GET /analytics/group|Optional combined approach, lane, movement and type filters. Lane uses full ID such as north_in_2.|
|GET /analytics/summary|Runner episode counters including pending, arrivals and unfinished demand|
|GET /analytics/history|Bounded samples and phase changes, separate from the live stream|
|GET /vehicles/{id}|On-demand trip inspection. Unknown and future IDs return 404.|

Errors use JSON such as `{"error":"Pause before single stepping"}`. Invalid inputs return 422 with field details where available, incompatible state or stale generation 409, denied browser origin 403 and worker failures or overload 503. If SUMO exits or fails to start, status reports error. Check the server log, correct the cause and reset using the current generation.

### Demand events

Use north, east, south or west. Omit time_s for the current simulation boundary. Future timestamps must be on the half-second grid before the horizon. Durations must fit. Examples are independent requests.

```json
{"op":"rate","approach":"east","value":600}
{"op":"inject","approach":"west","value":15}
{"op":"surge","approach":"north","value":2.5,"time_s":30,"duration_s":60}
{"op":"pause","approach":"south"}
{"op":"resume","approach":"south","time_s":120}
```

Rate is absolute vehicles/hour, 0–6000 per approach including composed effects. Injection accepts 1–100 vehicles. Surge multiplier is greater than 1 and at most 10. Overlapping surges multiply. Pause suspends rate-based arrivals until resume or another rate setting. Resume restores the underlying rate and any still-active surges. Explicit injections remain independent. The API limits each generation to 100 events.

Events are sorted by simulated time with acceptance order breaking ties. Earlier edits rebuild the seeded future plan in sorted order. Active and pending departures remain intact. Save GET /simulation/events and GET /simulation/config before resetting. For replay, remove controller from the config dictionary and pass the corresponding registry factory to Runner with runtime=True and events=log. For isolated demand also supply the routes from junctioniq.simulation.actuated.profile so the seven scheduled west calls at 900 s are included. See [demand and analytics definitions](extended.md).

## Read-only WebSocket protocol

Connect to `ws://127.0.0.1:8000/ws`. The server sends UTF-8 JSON text. The client need not send application messages. Every envelope carries version, kind, generation, seq (server-wide monotonically increasing message number), time_s (simulation seconds) and data. Examples below project selected fields.

```json
{"version":"2.1","kind":"static","generation":1,"seq":1,"time_s":0,"data":{"config":{"network":"extended","name":"balanced"}}}
{"version":"2.1","kind":"analytics","generation":1,"seq":2,"time_s":0,"data":{"intersection":{"active":0,"queue":0,"crossed":0}}}
{"version":"2.1","kind":"frame","generation":1,"seq":3,"time_s":0,"data":{"frame":1,"state":"paused","speed":1,"signal":{"stage":"north_green","elapsed_s":0},"remaining_s":20,"vehicles":[]}}
```

- **static** includes config, geometry and signals once upon connection or generation change. Geometry schema 1.4 contains lane and junction shapes, road boundaries, movement IDs, internal paths and linkIndex. Signal locations use stop-line segments keyed by incoming lane. Use the origin's color for its controlled links.
- **frame** contains status fields, a per-generation frame counter, signal stage, approach colors, elapsed and remaining seconds, and vehicles. Fields include id, type, approach, movement (intent), lane, edge, x, y, heading, length, width, speed_mps, wait_s, halted and color. Coordinates are local metres east and north at the front bumper, heading is clockwise degrees from north. Each step and control state change publishes a frame.
- **analytics** updates every two simulation seconds, on recorded decisions and on initialization, single steps, pause and finish. Its timestamp may precede the latest frame. Includes intersection, approaches, lanes, movements, types, fairness, pending, incoming and detection_zone. The nested dashboard contract retains version 1.4.
- **status** replaces the active stream on stop or failure. Discard old scene data on status or generation change. Reconnects receive the latest batch for the current generation. Sequence gaps can include other message kinds. Use gaps in data.frame within a generation to count skipped vehicle frames.

Each reader uses the latest immutable batch. One in-progress batch may finish as a newer one replaces the shared slot. Slow readers skip intermediate updates. Sends time out after five seconds. No chart buffer or full geometry is sent with vehicle updates.

### Measurement scope

Detection_zone counts the last 100 m of incoming lanes. Incoming covers full incoming lanes. Both report first entries over the trailing 30 simulated seconds, scaled to vehicles/hour using the elapsed portion at startup. Empty observation fields follow the original zero defaults. Intersection and group active counts include internal and departing vehicles. Queue counts halted incoming vehicles below 0.1 m/s. Current waits are continuous seconds. Stops, inserted IDs, cumulative stopped seconds and verified crossings accumulate from initialization. Throughput is crossings per elapsed simulation hour. Group means and percentiles without observations are null. Movement counts include intended movements and separately verified crossings. History retains 300 one-second samples. See [metric definitions and limits](extended.md) for fairness and spillback.

## Verification

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py scripts/check_environment.py
& $py -m pip check
& $py -m pytest -q
& $py -m benchmarks.backend
```

The benchmark starts a disposable Uvicorn server on an ephemeral loopback port. One uncompressed client reads an extended seed-42 session for 180 simulated seconds at 20× without warm-up. Timing runs from the start request through receipt of the finished frame. Counts exclude the initial paused snapshots and include the running transition. Payloads are mean UTF-8 JSON bytes without transport headers. All three episode summaries exactly matched direct unpaced static Runner runs.

|Scenario|Wall s|Achieved|Frame Hz|Analytics Hz|Static B|Frame B|Analytics B|Skipped frames|Crossed|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Balanced|9.044|19.902×|39.91|9.95|26902|5993|13439|0|31|
|Heavy|9.032|19.929×|39.97|9.96|26901|16561|14145|0|75|
|U-turn heavy|9.040|19.912×|39.93|9.96|26907|7351|13547|0|36|

Each run delivered 361 frames and 90 analytics updates. These observations apply to one local reader and the measured workload. Larger demand, many clients and expensive queries can reduce achieved speed. The service prioritizes ordered simulation steps over real-time deadlines.

## Detailed analytics in Phase 2.2.2

Read G from GET /simulation/status. Use the current generation to avoid mixing episodes. A stale generation returns HTTP 409. The existing WebSocket messages and 300-sample GET /analytics/history remain available.

- GET /analytics/report?generation=G returns version, generation, controller, config, elapsed time_s, step_s, episode summary, intersection, groups by approach/lane/movement/type, fairness allocation and disparity, thresholds, incident counts and intervals, utilization and runtime events. The summary includes collisions and teleports. Use intersection.stops for total stop events. See [definitions and benchmark](metrics.md).
- GET /analytics/series?generation=G&after=0 returns generation and samples strictly later than the cursor. Use the last time_s on subsequent reads. Start from zero on reload. Each step includes stage, directional and total queues, mean_s and max_s active waits, crossed, arrivals_vph, discharge_vph and cumulative directional green seconds. The one-hour buffer covers all supported horizons.
- GET /vehicles/{id} and GET /analytics/group accept an optional generation guard. Combine filters as in the quick start. Group details now include peak_queue, peak_at_s, mean_queue, max_continuous and max_cumulative records, mean_stopped_s, arrival_vph, growth_vpm and occupancy. Missing records return null.

Report and series remain accessible after completion or explicit stop until initialize, restart, reset or server shutdown. This is in-memory retention. Export before replacing the session. Detailed reads run on demand in the session worker. Poll only the visible view and avoid concurrent report requests.

## Phase 2.2.3 live reads

GET /analytics/view?generation=G&dimension=approach returns generation, time_s and the selected groups only. Other dimensions are lane, movement, type and fairness. The fairness view includes approach statistics, current warnings, cumulative totals, missed-green summaries, all incident counts and the latest 50 continuous/red incidents. GET /analytics/group now includes time_s. The WebSocket analytics packet adds peak, longest, maximum, record_id and warnings (active count) alongside pending. The frame and observation contracts remain unchanged.

Live group and table queries wait 220 ms between reads. Series uses a 300 ms incremental cursor. Only the visible Report panel polls full reports (1.5 s). Pause and finish trigger fresh reads. On generation changes the workspace remounts, cancels reads and rejects old responses. A stale REST generation gets 409. Report version 2.2.3 adds equity, threshold settings, detector distance and halt speed. Both browser exports include the complete nested results. See [measurement scope](metrics.md).

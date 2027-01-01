# Live dashboard · Phase 5

V1 — Fixed Timer is the default Baseline. V5 — Congestion Aware is Best Rule-Based. AI V3.1-B — Expert Guided is the Recommended AI for the extended SUMO network. All other learners stay offline.

## Restore the qualified model

Install the normal dashboard dependencies below first. With the server stopped, use a trusted private backup of the original Phase 4.4.5 file. Substitute its folder for D:\Backup. The project PyTorch build also works on CPU. If installing PyTorch only for this dashboard, the CPU wheel suffices.

```powershell
.\.venv\Scripts\python.exe -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
$dest = 'outputs/imitation445/B-123'
New-Item -ItemType Directory -Force $dest
Copy-Item 'D:\Backup\outputs\imitation445\B-123\best.pt' $dest
Get-FileHash "$dest/best.pt" -Algorithm SHA256
```

Expected SHA-256 is `b01402a2c1fc8de274ccf68f94a610b2298bbdea8b6fd70ecd91877e1469412a` (500565 bytes). Git excludes weights. A fresh clone alone cannot supply them. Without the exact file or compatible PyTorch, AI selection is disabled with a reason. Restart the server and refresh after restoration.

Select AI in Simulation, choose Heavy and play at 20×. Open Decisions after 10 simulated seconds. Check the timestamp of the last neural choice against the current restrictions. The hierarchical heads show uncalibrated HOLD/SWITCH and direction logits. Masked choices have no score. A single legal action bypasses inference. A compulsory switch can still require a neural destination. History exports JSON and Report exports JSON or CSV. Pause, inject traffic or start a surge, resume and reset to clear session state.

In Compare, select AI against V1 or V5, Apply and step both. Check the common demand hash. Benchmarks lists [development qualification](independent_qualification_results.md) separately from historical studies. The selected checkpoint averaged 44.913 s delay and 1341.20 veh/h. The independent two-model mean was 44.609 s. These results cover seeds 20020–20029 and exclude final evaluation.

[AI V3 — Expert Guided](expert_guided_ai.md) is an offline supervised research model. Its A, B and C experiment identifiers stay outside the live registry. The existing Phase 4.4.2 validation panel remains a historical snapshot.

Use two PowerShell terminals at the repository root. The [Windows setup](../README.md) supplies the project virtual environment and SUMO 1.29.0. Development used Node 26.1.0 and npm 11.14.1. Use the committed lockfile. No additional image or font service is needed.

## Start the simulation server

```powershell
Set-Location C:\Users\patha\Desktop\JunctionIQ
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --only-binary=:all: -r requirements.txt
& $py -m uvicorn junctioniq.api.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio --timeout-graceful-shutdown 5
```

## Start the browser client

```powershell
Set-Location C:\Users\patha\Desktop\JunctionIQ\frontend
npm.cmd ci
npm.cmd run dev
```

Open [the dashboard](http://127.0.0.1:5173). Press Ctrl+C in each terminal when finished. The backend owns the shared session. Closing a tab leaves it running. Use one server worker. If an existing backend is already running, connect to it directly.

The dashboard uses HTTP at `http://127.0.0.1:8000` and WebSocket at `ws://127.0.0.1:8000/ws`. Copy `frontend/.env.example` to `frontend/.env.local` to override VITE_API_URL and VITE_WS_URL, then restart Vite. Public Vite variables must never contain credentials. The [backend origin list](backend.md) allows HTTP localhost and 127.0.0.1 on 5173 and 8000. The Vite port is strict to prevent accidental origin changes.

## Simulation sidebar

- **Overview** contains the signal, vehicle counts, approach queues and warning shortcuts.
- **Decisions** groups controller activity, supervision and decision history.
- **Analytics** opens beside the junction. Traffic starts with the last two minutes of queue samples, plotted at roughly five-second intervals plus the latest observation. Open History for the full half-second series. Use the breakdown menu for lanes, movements, vehicle types or custom filters. Warnings are under Fairness.
- **Controls** contains demand edits and scheduled traffic events.

Drag the divider or focus it and press Left or Right. Double-click resets the width for that panel. The browser remembers each width locally when storage is available. Click a vehicle or lane for inspection. Expand a panel for full width. The map stays mounted when the panel changes. On narrower screens panels stack below the map.

## Manual walkthrough

1. Check the green SUMO indicator. The server starts paused with balanced traffic. Single step advances 0.5 simulated seconds. Play, change speed, then pause. The dashboard reports the backend state shared across tabs.
2. Choose Heavy or U-turn heavy. Changing the scenario, seed or duration initializes a fresh paused generation for **all clients**. Apply a number with Enter or by leaving its field. Reset preserves the current configuration. Restart after the horizon starts a new run.
3. Scroll to zoom at the pointer, drag to pan, or use the camera buttons. Reset camera restores the close junction view. Fit network includes the full approach lengths. Fullscreen expands the map. Use Escape to return. Settings toggles the north marker.
4. Open another tab and step from either client. Refresh to rejoin the live session. Stop the backend to verify that the scene clears and the client retries. Restart the backend to receive the new generation. Failed WebSocket connection attempts can appear in the browser console while offline.
5. Switch from V1 — Fixed Timer to V3 — Traffic Responsive, V4 — Adaptive Priority or V5 — Congestion Aware. Each change starts a fresh paused extended-network generation for all viewers, retaining scenario, seed, duration and playback speed. At completion, accept the export prompt to download JSON before replacement. Declining offers a second confirmation to discard. Use Report for CSV.

## Controller names and validation

Version numbers show development order. The live dropdown includes V1, V3, V4, V5 and optional AI V3.1-B. V2 is available in Compare and Benchmarks. The [controller catalog](../README.md#controller-catalog) maps IDs to names. AI V1 — DQN, AI V2 — Double DQN and AI V2.1 — Double DQN Exact appear only in offline results. Compare exports keep the original IDs in config and add names and badges in controllers. Decision and report exports retain IDs alongside display names.

Expand **Phase 4.4.2 · Matched validation ranking** in Benchmarks for the published validation results. Best Overall uses the lowest mean inclusive delay per due vehicle, averaging seeds 20000–20002 and then the ten primary profiles equally. Selected AI checkpoints enter this ranking. The badge stays fixed when filtering the separate development table. Latest denotes development order within each family. Historical badges describe that study.

## Controller decisions

V1 — Fixed Timer shows the scheduled indication, elapsed time and actual countdown. For a supervised green, read the minimum lock, competing cap and next review. The 45 s cap applies under competition. A resting green can last longer. A pending transition can appear on the final step of the old signal. Yellow and all-red show mandatory time, with a separate message while rear clearance is unverified.

Open **Decisions** in the sidebar. Expand Neural scores and timing for the uncalibrated logits. The timestamp on a proposal can differ from the live clock. Compare the request, acceptance, applied action and stage change. An accepted request starts yellow. Release of the next green requires a separate clearance check. The fixed program shows scheduled phases only.

- **V3 — Traffic Responsive** shows the most recent green evaluation, stop-line presence, passage timestamp, gap and threshold, competing directions and next cyclic call.
- **V5 — Congestion Aware** shows the demand mode and, during competing congested service, the proposed budget and lane recovery. Expand Calculation for front counts and residual streaks. Scores explain the underlying adaptive proposal. In congestion, read the service explanation and final supervisor action. In Compare, controller changes restart the pair automatically. Apply updates seed and duration. Use Reset pair to repeat unchanged inputs.
- **V4 — Adaptive Priority** shows all four priorities with served and proposed labels. Expand Calculation to inspect weighted pressure, urgency and forecast, discharge and saturation. These are detector-zone scores, not probabilities. The 100 m sensor can miss upstream backlog. Sidebar queue totals include full incoming lanes.
- **Supervision** shows service clocks, observed calls, overrides and sensor fallbacks. Tight means at most 28 s of the 90 s approach target remains, enough for one minimum green plus two normal transitions at the boundary. It is a warning, not an individual crossing deadline. Faults stop the live worker and surface an error. Reset to recover.
- **History** opens a stable newest-first page. Use Latest to resample, Older decisions to page, and Export JSON to download the filter across the retained 4,096-event window. Pausing freezes the export population.

## Compare

This tab starts two independent local SUMO simulations from identical route bytes. The live session continues separately. Choose A and B, including the optional V2 — Smart Cyclic reference. Changing a dropdown starts a new pair. Apply commits numeric fields. The hash label identifies the shared demand. Play, pause, step, speed and reset operate on the pair. Drag and scroll independently, or select Link cameras. Fit both displays the full approaches. Maximize either view for inspection.

The strip under the maps shows the current mean cumulative wait, queue and crossings with B minus A differences. Rapid changes to the pair are coalesced. The client retries up to four times if the initial connection closes abnormally while the old pair is being released.

**Compare metrics** opens the queue or crossing trend for the most recent 120 simulated seconds, plus a table of current totals or one selected direction. Changes are B minus A and 100 times that difference divided by A. Blank percentages indicate zero or missing references. Arrows show preferred direction. Counts of improved and regressed metrics do not establish an overall winner. Export JSON or CSV for the current timestamp and all directions. At completion the summary opens automatically. Leaving Compare or refreshing releases both runs. The shared session is unaffected.

## Benchmarks

The [Phase 5 panel](final_evaluation.md) uses the checked-in summary. Switch ranking metrics or compare AI against Fixed Timer or V5. The headline cards always show the full primary result. Open Detailed results, confidence intervals and audit to select a profile and approach, then compare throughput, queue, fairness or waiting. Expand Scenario savings for signed AI delay reductions. The distribution uses all approaches for the selected profile. The primary mean gives equal weight to ten profiles. The three diagnostic profiles are separate. Development panels below use different seeds.

Run the full development matrix from the project root when results are missing or invalid.

```powershell
.\.venv\Scripts\python.exe -m benchmarks.saturation --workers 4
```

Reopen Benchmarks. The [backend](backend.md) checks the local metrics CSV against all 13 profiles. Filter by comparison controller, scenario, direction and measurement. Each value averages seeds 42 and 123, each run lasting 900 s. Percentages compare the two means. The safety footer sums the selected profiles' seed means. Results are preliminary. See [Phase 3.5 results and limitations](saturation_research.md). If only the older complete Phase 3.3 file exists, the explorer offers its four arms.

## Phase 3.4 browser measurements

Headless Chrome with WebGL, 1366×768, simulated playback set to 20×. Three-second samples counted distinct animation timestamps containing WebGL draws per map. Heap is the Chrome page's JavaScript heap after garbage collection. It excludes graphics allocations, SUMO and Python. These short samples cannot establish long-term memory stability or sustained display throughput.

| Run | Draw frames/s per map | JS heap MiB |
| --- | ---: | ---: |
| Balanced V4 — Adaptive Priority | 59.5 | 14.5 |
| Heavy V4 — Adaptive Priority | 59.0 | 15.1 |
| Balanced V1 — Fixed Timer vs V4 — Adaptive Priority | 60.0 / 60.3 | 14.0 |
| Same pair with analytics | 56.1 / 56.1 | 14.9 |
| After four pair resets, analytics open | 59.6 / 59.6 | 15.6 |

The browser run covered all three controllers across balanced, heavy, directional imbalance, near saturation, U-turn heavy and isolated demand. It checked the displayed explanations against analytics, refreshed the live connection, exercised paired stepping, camera linking, maximize, fit, exports, filters, completion and reset, then returned at 1920×1080. No browser console errors were recorded. A completed adaptive report survived export before replacement. The comparison JSON and CSV agreed across 667 fields.

## Verify the analytics workspace

After upgrading, restart the backend and reinstall frontend dependencies with the commands above. Start Heavy at seed 42 for 900 seconds in a disposable session. Changes are shared by every connected tab.

1. Run for about 120 simulated seconds and pause. Open Analytics, sort Approaches by peak and compare the current queue with the sidebar. Inspect Lanes, Movements and Vehicle types. Scroll tables sideways for additional columns. Use Traffic → Custom filters to combine North, north_in_2, U-turn and car. Empty groups can have no observed waits.
2. Click an incoming lane or Shift-click it for its approach. Check highlights after zooming, panning and entering fullscreen. Click a vehicle, resume and follow its speed, current wait and cumulative stops through departure. Close the panel to clear selection. Inspecting never sends a control action.
3. In Fairness, compare red and demand-bearing red. Check an open incident while stepping and verify that only its duration grows until it clears. The table shows the latest 50 matching incidents. The export contains them all.
4. In History switch between 60 seconds, five minutes and the full run. Refresh the paused page and reopen History. The same samples and peaks should return. uPlot draws from the bounded half-second series with no downsampling. The client requests only new points while running. The sidebar, scene and panel refresh independently.
5. Open Controls. Select an approach, set a rate, inject 10 or 25, stop and resume arrivals. Check that other approaches keep moving. Leave the timestamp blank for immediate requests or schedule a double-rate 60 s surge at a future half-second boundary inside the horizon. Check the confirmation, event history and final status. A past timestamp should fail. Pending injections must wait for safe insertion.
6. Pause and open Report. Download JSON and CSV and compare summary.crossed, intersection.stops and the event list. CSV uses path,value rows with dotted keys, zero-based array indices and blank nulls. Exports use the displayed snapshot. Let the run finish and refresh to confirm retention. Export before resetting. Reset should clear events, records, selection and charts for all tabs.

See [populations and measurement limits](metrics.md). Traffic controls change demand only and apply to all live controllers.

## Layout and diagnostics

- Select Analytics in the sidebar and choose Expand. Split view restores the map alongside the panel. Verify the same filter or selected vehicle, camera and continuing clock. Closing the panel clears selection. Click an approach bar for its filtered overview. The queue card also links to active warnings.
- Sort with a column heading. Open Columns to customize larger tables. The first column and headings remain visible while scrolling. Blue identifies records and gold flags elevated waits or occupancy. Hover for definitions and precise seconds. Timestamps use minutes and seconds, with half seconds where applicable. A dash indicates unavailable data.
- Open Settings and toggle any combination of the seven diagnostic layers. All start off. Occupancy colors use absolute fractions of whole-lane length, mint below 40%, gold from 40% to below 75%, coral from 75%. The legend includes percentages. Lane tags list the indices in order. Q is the approach queue. Roadside labels skip overlaps and can be clipped outside the viewport. Wait seconds show positive continuous waits. The cyan dashed path uses the selected route geometry. Traffic and signals draw above the diagnostics.
- Compare Warnings with Fairness and the [definitions](metrics.md). Warnings clear as conditions resolve. Check the latest snapshot against the simulated clock at 20×. A lag label appears on detailed tables when the difference exceeds the larger of 2 simulated seconds and 0.35 times the speed multiplier. Pause to synchronize. Expand any history plot and hover for values.
- In Traffic check pending insertion, paused approaches, scheduled events and active surges. At the horizon export Report before choosing Restart simulation. It replaces results for everyone. Check both downloads for equity.trips, pending_trips, missed, first_exceedances and the complete event log.

## Data and rendering

The frontend uses [protocol 2.1](backend.md). It obtains presets and speeds from GET /scenarios on connection. Controls submit POST requests with the current generation. The stream remains authoritative. Duplicate sequence numbers and earlier generations are ignored. A fresh cursor on reconnect allows a restarted server to begin at generation 1. Retries start at 500 ms and back off to 10 seconds. The dashboard never generates traffic or starts SUMO.

The static canvas combines the SUMO junction polygon, road boundary endpoints, lane polylines, permitted movement arrows and stop segments. It redraws on scene, camera or size changes. Roof, foliage and asphalt textures are procedural. PixiJS displays pooled vehicle sprites and signals over this layer, using WebGL with Canvas fallback. The device pixel ratio is capped at 2. The four approach signals use controlled origins and outside stop-segment endpoints.

SUMO reports the front bumper in metres east and north, with clockwise degrees from north. Sprites use top-centre anchors and inverted world Y. A buffer of up to six snapshots interpolates approximately one step behind received time, using the playback speed and a smoothed arrival clock. Curves use distances along the route's incoming, internal and outgoing lane shapes. Headings follow the shortest angular distance. Motion stops at the latest known pose. Pausing or changing generation clears interpolation. A large frame gap can cause a visible jump. The displayed signal uses the same source frame as the animation. The remaining time and progress use reported phase timing.

The sidebar consumes separate analytics snapshots, normally every two simulated seconds. Values may differ momentarily from the interpolated scene. Active includes all vehicles in the network, including internal and departing traffic. Mean wait is current continuous waiting time across those active vehicles in seconds. A dash means unavailable. Crossed counts verified crossings since initialization. Queued and the four approach bars use halted incoming vehicles below 0.1 m/s across full lane lengths. Bars scale to the largest directional queue. The 100 m detection zone is separate and unused here.

## Verification

```powershell
Set-Location C:\Users\patha\Desktop\JunctionIQ\frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run build
Set-Location ..
.\.venv\Scripts\python.exe scripts/check_environment.py
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

The frontend tests use Node's built-in TypeScript support. Browser review used local headless Chrome with a disposable Vite server and real Uvicorn, TraCI and SUMO. Screenshots, local automation dependencies and build outputs stay outside Git.

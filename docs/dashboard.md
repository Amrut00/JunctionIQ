# Live dashboard · Phase 2.2.3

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

## Manual walkthrough

1. Check the green SUMO indicator. The server starts paused with balanced traffic. Single step advances 0.5 simulated seconds. Play, change speed, then pause. The dashboard reports the backend state shared across tabs.
2. Choose Heavy or U-turn heavy. Changing the scenario, seed or duration initializes a fresh paused generation for **all clients**. Apply a number with Enter or by leaving its field. Reset preserves the current configuration. Restart after the horizon starts a new run.
3. Scroll to zoom at the pointer, drag to pan, or use the camera buttons. Reset camera restores the close junction view. Fit network includes the full approach lengths. Fullscreen expands the map. Use Escape to return. Settings toggles the north marker.
4. Open another tab and step from either client. Refresh to rejoin the live session. Stop the backend to verify that the scene clears and the client retries. Restart the backend to receive the new generation. Failed WebSocket connection attempts can appear in the browser console while offline.
5. Controller is fixed time. Compare and Benchmarks are marked upcoming. Expand Metric definitions to review the sidebar scope.

## Verify the analytics workspace

After upgrading, restart the backend and reinstall frontend dependencies with the commands above. Start Heavy at seed 42 for 900 seconds in a disposable session. Changes are shared by every connected tab.

1. Run for about 120 simulated seconds and pause. Open Analytics, sort Approaches by peak and compare the current queue with the sidebar. Inspect Lanes, Movements and Vehicle types. Scroll tables sideways for additional columns. Use Overview to combine North, north_in_2, U-turn and car. Empty groups can have no observed waits.
2. Click an incoming lane or Shift-click it for its approach. Check highlights after zooming, panning and entering fullscreen. Click a vehicle, resume and follow its speed, current wait and cumulative stops through departure. Close the panel to clear selection. Inspecting never sends a control action.
3. In Fairness, compare red and demand-bearing red. Check an open incident while stepping and verify that only its duration grows until it clears. The table shows the latest 50 matching incidents. The export contains them all.
4. In History switch between 60 seconds, five minutes and the full run. Refresh the paused page and reopen History. The same samples and peaks should return. uPlot draws from the bounded half-second series with no downsampling. The client requests only new points while running. The sidebar, scene and panel refresh independently.
5. Open Traffic. Select an approach, set a rate, inject 10 or 25, stop and resume arrivals. Check that other approaches keep moving. Leave the timestamp blank for immediate requests or schedule a double-rate 60 s surge at a future half-second boundary inside the horizon. Check the confirmation, event history and final status. A past timestamp should fail. Pending injections must wait for safe insertion.
6. Pause and open Report. Download JSON and CSV and compare summary.crossed, intersection.stops and the event list. CSV uses path,value rows with dotted keys, zero-based array indices and blank nulls. Exports use the displayed snapshot. Let the run finish and refresh to confirm retention. Export before resetting. Reset should clear events, records, selection and charts for all tabs.

See [populations and measurement limits](metrics.md). Only the fixed-time policy runs. Traffic controls change demand only.

## Phase 2.2.3 review

- Select Analytics in the header or Expand in a panel. Split view restores the map alongside the panel. Simulation hides the panel and Analytics reopens it. Verify the same filter or selected vehicle, camera and continuing clock. Closing the panel clears selection. Click an approach bar for its filtered overview. The queue card also links to active warnings.
- Sort with a column heading. Open Columns to customize larger tables. The first column and headings remain visible while scrolling. Blue identifies records and gold flags elevated waits or occupancy. Hover for definitions and precise seconds. Timestamps use minutes and seconds, with half seconds where applicable. A dash indicates unavailable data.
- Open Settings and toggle any combination of the seven diagnostic layers. All start off. Occupancy colors use absolute fractions of whole-lane length, mint below 40%, gold from 40% to below 75%, coral from 75%. The legend includes percentages. Lane tags list the indices in order. Q is the approach queue. Roadside labels skip overlaps and can be clipped outside the viewport. Wait seconds show positive continuous waits. The cyan dashed path uses the selected route geometry. Traffic and signals draw above the diagnostics.
- Compare Warnings with Fairness and the [definitions](metrics.md). Warnings clear as conditions resolve. Check the latest snapshot against the simulated clock at 20×. A lag label appears on detailed tables when the difference exceeds the larger of 2 simulated seconds and 0.35 times the speed multiplier. Pause to synchronize. Expand any history plot and hover for values.
- In Traffic check pending insertion, paused approaches, scheduled events and active surges. At the horizon export Report before choosing Restart simulation. It replaces results for everyone. Check both downloads for equity.trips, pending_trips, missed, first_exceedances and the complete event log.

## Data and rendering

The frontend uses [protocol 2.1](backend.md). It obtains presets and speeds from GET /scenarios on connection. Controls submit POST requests with the current generation. The stream remains authoritative. Duplicate sequence numbers and earlier generations are ignored. A fresh cursor on reconnect allows a restarted server to begin at generation 1. Retries start at 500 ms and back off to 10 seconds. The dashboard never generates traffic or starts SUMO.

The static canvas combines the SUMO junction polygon, road boundary endpoints, lane polylines, permitted movement arrows and stop segments. It redraws on scene, camera or size changes. Roof, foliage and asphalt textures are procedural. PixiJS displays pooled vehicle sprites and signals over this layer, using WebGL with Canvas fallback. The device pixel ratio is capped at 2. The four fixed-time approach signals use controlled origins and outside stop-segment endpoints.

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

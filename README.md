# JunctionIQ

Adaptive Traffic Signal Optimization using Reinforcement Learning and Computer Vision

JunctionIQ will compare signal strategies at a simulated Indian left-hand-traffic intersection. This is a local academic prototype for simulation only.

The [AI V1 — DQN](docs/dqn_training.md) uses legal actions and elapsed simulation time from the [Gymnasium environment](docs/rl_environment.md). [Phase 4.3](docs/dqn_phase43.md) investigates the policy's reliance on supervision with a 50,000-transition budget and matched controller comparisons. The dashboard runs independently of PyTorch.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m junctioniq.environment --scenario heavy --seed 42 --duration 120
```

Add `--gui` to view SUMO. For live simulation, select V1 — Fixed Timer (default), [V3 — Traffic Responsive](docs/vehicle_actuated.md), [V4 — Adaptive Priority](docs/adaptive_controller.md), [V5 — Congestion Aware](docs/saturation_research.md) or the optional [AI V3.1-B — Expert Guided](docs/dashboard.md#restore-the-qualified-model) in the [dashboard](docs/dashboard.md). Open Controller decisions to inspect proposals and [supervisor actions](docs/controller_design.md). Compare runs two isolated, synchronized SUMO simulations. Benchmarks checks the local Phase 3.5 matrix and supports Phase 3.3 when the newer file is absent. Generate that matrix with the second command below if it is missing.

```powershell
.\.venv\Scripts\python.exe -m junctioniq.simulation.adaptive --gui --scenario heavy --seed 42 --duration 120 --speed 20 --trace
.\.venv\Scripts\python.exe -m benchmarks.saturation --workers 4
```

The [interactive dashboard](docs/dashboard.md) renders a live SUMO intersection with React and PixiJS. Multiple browser tabs share one [local FastAPI session](docs/backend.md). V2 — Smart Cyclic is also available in Compare and Benchmarks.

## Controller catalog

Versions indicate development order within each family. The historical Phase 4.4.2 badge **Best Overall** minimizes mean inclusive delay per due vehicle across ten equally weighted primary profiles and three matched validation seeds. The [study](docs/double_dqn_phase441.md) compares selected AI checkpoints, excludes distribution shifts from ranking and reports fairness separately. Latest means newest in the family.

| ID | Display name | Badges | Availability |
| --- | --- | --- | --- |
| `native` | V1 — Fixed Timer | Baseline | Live and comparison |
| `cyclic` | V2 — Smart Cyclic | | Comparison only |
| `actuated` | V3 — Traffic Responsive | | Live and comparison |
| `adaptive` | V4 — Adaptive Priority | | Live and comparison |
| `saturation` | V5 — Congestion Aware | Best Rule-Based | Live and comparison |
| `expert_guided` | AI V3.1-B — Expert Guided | Recommended AI | Live and comparison with local B-123 |
| `dqn` | AI V1 — DQN | Experimental | Offline only |
| `double_dqn` | AI V2 — Double DQN | Experimental | Offline only |
| `double_dqn_exact` | AI V2.1 — Double DQN Exact | Latest · Experimental | Offline only |

The AI V2.1 presentation key combines the existing `double_dqn` algorithm with `exact=true`. It is never sent as a live controller ID.

## Optional DQN training

**Phase 5 complete.** The [frozen evaluation](docs/final_evaluation.md) covers 1,560 matched episodes across six controllers. AI V3.1-B averaged 44.071 s inclusive delay, 26.45% below Fixed Timer and 4.73% below Congestion Aware. It lost 51 individual primary cases to V5. One Fixed Timer clearance flag was reproduced. See [measured tables](docs/final_tables.md) or Benchmarks for confidence intervals, directional results, wait distributions and diagnostics. The committed summary works without local measurements or weights.

**Phase 4.5 complete.** Simulation and Compare support frozen B-123 on CPU. V1 remains the default. [Restore the optional checkpoint](docs/dashboard.md#restore-the-qualified-model) and inspect masked logits, execution and supervisor interventions in Controller decisions. Six matched dashboard replays reproduced the direct policy. The deployed checkpoint averaged 44.913 s inclusive delay on the earlier development panel. The independent results are reported above.

**Phase 4.4.6 complete.** [Independent AI V3.1-B qualification](docs/independent_qualification.md) selected the frozen B-123 checkpoint for future simulator dashboard integration. Independent reviews reduced delay by 3.50% versus scheduled reviews across both initializations. [Matched results](docs/independent_qualification_results.md) include individual timing and fairness tradeoffs. Phase 4.5 adds the selected checkpoint.

**Phase 4.4.5 complete.** The [AI V3 robustness and aggregation study](docs/expert_guided_refinement.md) tested ten new paired demand seeds across ten primary profiles. Original B had the lowest mean delay (46.89 s). The prespecified selection rule recommends AI V3.1-B (47.05 s) for further offline qualification based on fairness, initialization consistency and compact inputs. Aggregation did not establish a delay improvement. See [confidence intervals and regression tables](docs/expert_refinement_results.md). Dashboard availability and defaults are unchanged.

**Phase 4.4.4 complete.** [AI V3 — Expert Guided](docs/expert_guided_ai.md) imitates V5 through supervised learning. The development-selected 177-input hierarchical student averaged 44.06 s of primary delay across both learner seeds, compared with 43.93 s for V5. The 95-input hierarchical variant was slightly faster on validation. See [all six runs and paired comparisons](docs/expert_guided_results.md). The students remain offline. No live controller or default changed.

**Phase 4.4.3 complete.** The [V5 — Congestion Aware demonstration dataset and observation audit](docs/expert_demonstrations.md) retained 73,202 voluntary decisions across 590 episodes. Ten matched replays verified unchanged behavior. Scheduled waits remain separate. The experimental 177-feature loader is offline only. Existing controllers, 95-feature observations and checkpoints remain unchanged. See the report for local generation commands and measured limitations.

**Phase 4.4.2 complete.** [AI V2.1 — Double DQN Exact](docs/ddqn_phase442.md) selected the 15,000-transition checkpoint. Mean validation delay was 58.85 s versus AI V2’s 59.06 s. Only five of 885 completed greens ended voluntarily. See the [matched controller results](docs/ddqn_phase442_results.md) and [V5 expert feasibility audit](docs/ddqn_phase442.md#v5-expert-feasibility).

**Phase 4.4.1.** AI V2 — Double DQN reached its panel minimum at 45,000 transitions. On the full primary study it averaged 59.06 s of delay versus 58.59 s for AI V1 — DQN and 60.29 s for legal-HOLD. Of 37 voluntary endings, 34 occurred in low traffic. See the [experiment](docs/double_dqn_phase441.md) and [matched results](docs/double_dqn_phase441_results.md).

**Phase 4.3.** Across ten matched profiles and three validation seeds, the selected model averaged 58.59 s of delay versus 57.47 s for V1 — Fixed Timer and 43.93 s for V5 — Congestion Aware. All 883 completed greens for the selected model ended under mandatory supervision. See the [full controller tables](docs/dqn_phase43_results.md).

For the parallel CPU trainer, see the [PowerShell commands for training, monitoring, resume and evaluation](docs/dqn_phase43.md#windows-reproduction). Keep generated models and experiment logs under `outputs/`. For a smaller single-environment smoke test, use the commands below.

Use a fresh output directory. The [training guide](docs/dqn_training.md) covers CPU fallback, CUDA checks, TensorBoard, evaluation, resume and measured limitations.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-rl.txt
.\.venv\Scripts\python.exe -m training.train --config training/smoke.json --device cpu --output outputs/smoke --tensorboard
.\.venv\Scripts\python.exe -m training.curves outputs/smoke
```

In Simulation, open **Analytics** in the sidebar. Drag the divider or use its arrow keys, then choose **Expand** for full width. Check **Fairness → Warnings** for active conditions and Settings for lane and vehicle overlays. Use **Controls** to edit demand and **Analytics → Report** for JSON and CSV. See [metric definitions and the four measured fixed-time runs](docs/metrics.md). Reproduce them from the repository root with `.\.venv\Scripts\python.exe -m benchmarks.preliminary`. Restart older backend processes and run `npm.cmd ci` in frontend when upgrading.

## Validate signal safety

From the repository root with the prepared Python environment and SUMO 1.29.0, run the deterministic tests, then the native and controlled experiments. These commands use disposable local simulations and do not require the web servers.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_safety.py tests/test_controlled.py tests/test_equity.py -q
.\.venv\Scripts\python.exe -m benchmarks.preliminary
.\.venv\Scripts\python.exe -m benchmarks.safety
```

## Start the backend

Use the prepared Windows environment and one Uvicorn worker. Run these commands at the repository root.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --only-binary=:all: -r requirements.txt
& $py -m uvicorn junctioniq.api.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio --timeout-graceful-shutdown 5
```

## Start the dashboard

In another PowerShell terminal from the repository root, run the following with Node 26 and npm 11.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open [JunctionIQ](http://127.0.0.1:5173) and press Play. The simulation starts paused. Changing controller, scenario, seed or duration resets the shared session for all viewers. See [camera controls, metric scope and frontend tests](docs/dashboard.md).

For a terminal-only client, open [API docs](http://127.0.0.1:8000/docs) or run the watcher from the repository root. See [controls, event examples, stream protocol and benchmark results](docs/backend.md).

```powershell
.\.venv\Scripts\python.exe scripts/live_client.py
```

## Standalone simulation

The [extended simulation guide](docs/extended.md) covers U-turns, auto-rickshaws, vehicle inspection, optional analytics, bounded charts and replayable traffic events. See [30 extended runs and performance measurements](docs/extended-results.md). The [legacy scenario guide](docs/scenarios.md) covers the unchanged [45-run baseline](docs/fixed-time.csv) and [separate drainage](docs/drainage.csv).

Try a complete extended cycle from the repository root in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m junctioniq.simulation.live --uturn-heavy --gui --speed 10 --duration 116 --group movement
```

## Compare demand patterns

Use PowerShell from the repository root. Omit `--gui` to run headless. The global multiplier scales all rates, including temporary segments.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m junctioniq.simulation.live --list
& $py -m junctioniq.simulation.live --scenario balanced --seed 42
& $py -m junctioniq.simulation.live --scenario heavy --gui --speed 10
& $py -m junctioniq.simulation.live --scenario directional_imbalance --dominant east
& $py -m junctioniq.simulation.live --scenario sudden_surge --dominant west --gui --speed 15
& $py -m junctioniq.simulation.live --scenario near_saturation --seed 777
& $py -m junctioniq.simulation.live --rate north=700 --rate south=120 --multiplier 1.1 --duration 600
& $py -m benchmarks.capacity
& $py -m benchmarks.baseline --workers 3
```

## Live observations

Use PowerShell at the repository root with localhost TCP allowed. Headless execution is unpaced by default. Duration and reporting interval are simulated seconds. Press Ctrl+C to stop.

```powershell
.\.venv\Scripts\python.exe -m junctioniq.simulation.live --seed 42 --duration 900 --interval 30
.\.venv\Scripts\python.exe -m junctioniq.simulation.live --gui --speed 2 --interval 5 --duration 104
.\.venv\Scripts\python.exe -m junctioniq.simulation.live --duration 82 --interval 82 --json outputs/observation.json
.\.venv\Scripts\python.exe -m benchmarks.runner
```

See the [runner API, measurement definitions and benchmark results](docs/runner.md) and [actual observation](docs/observation.json). The TraCI runner isolates each instance's inputs. The standalone commands below use a shared generated directory.

## Run the intersection

Run these commands from the repository root in PowerShell after setup. Each launch regenerates the network and schedule. Use one launcher at a time because they share the generated files.

```powershell
# Build both files without starting SUMO
.\.venv\Scripts\python.exe -m junctioniq.simulation.four_way build
# Run headless to the last arrival
.\.venv\Scripts\python.exe -m junctioniq.simulation.four_way run
# Start the interactive GUI with the default seed
.\.venv\Scripts\python.exe -m junctioniq.simulation.four_way gui
# Replay another seed (also available for build and gui)
.\.venv\Scripts\python.exe -m junctioniq.simulation.four_way run --seed 123
# Check three seeds and a controlled set of late crossings in temporary directories
.\.venv\Scripts\python.exe -m junctioniq.simulation.validate
```

In SUMO-GUI the view starts at the junction with north up. Look for one green approach at a time, arrows on the three entry lanes and distinct vehicle colors. The delay is 60 ms per 0.5 s simulation step. Close the window to return to the shell.

### Legacy scenario inputs

Edit [balanced.json](scenarios/four_way/balanced.json) for demand and signal timings. Edit the [plain XML](scenarios/four_way/network) for nodes, edges and lane connections. The builder runs netconvert twice with left-hand traffic and no turnarounds. It reads the first network's link indices, writes the static program and checks the final indices. Never edit the generated files. [four_way.sumocfg](scenarios/four_way/four_way.sumocfg) uses seed 42 by default. The launcher passes the configured or overridden seed to both the generator and SUMO.

Each radial road extends 300 m from the center. The stop lines leave 279.5 m of external lane. Each carriageway has three 3.5 m lanes at 50 km/h. In travel order from physical left to right, indices 0, 1 and 2 serve left, through and right movements and connect to matching exit indices. North, east, south and west each receive 20 s green, 3 s yellow and 3 s all-red for a 104 s cycle. See [clearance evidence](PROGRESS.md).

In balanced demand each approach uses exponential gaps with mean 12 s (300 vehicles/hour) over [0, 900) s. Python draws turns (20/60/20 percent) and vehicle types independently from the configured probabilities and floors departures to 0.5 s steps. Counts fluctuate around 75 per approach. Each vehicle has a fixed ID, type, departure time, entry lane and two-edge route. SUMO can delay insertion until space is available. The controller-independent schedule remains unchanged.

[Vehicle definitions](scenarios/four_way/types.rou.xml) are illustrative assumptions. Blue cars and red motorcycles use the road speed, yellow buses and purple trucks have lower speed and acceleration limits. Motorcycles have a smaller gap and use normal lane-based SUMO behavior. No calibration to observed Indian traffic has been performed. SUMO owns all vehicle dynamics.

Validation runs separate deterministic replays to 900 and 1,200 s with junction collision checks. The latter includes up to 300 s for drainage and writes temporary trajectories for crossing and rear-clearance checks. Scheduled equals arrived plus active plus waiting at both endpoints. Discards, warnings, collisions, teleports, unexpected lane transitions and incomplete drainage fail validation.

## Run on the prepared machine

From the repository root in Windows PowerShell, with local loopback connections allowed, run

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python scripts/check_environment.py
& $python -m pytest -q
& $python -m pip check
```

Expect five simulated seconds, a clean child exit and `Environment OK`. No activation or global PATH edits are needed. The script resolves executables under `tools/1.29.0/sumo/bin` relative to the repository and supplies SUMO_HOME only to child processes.

## Recreate the local setup

Use standard CPython 3.13.2 x64. Adjust the interpreter path if necessary. On this machine bare `py` selects the free-threaded build.

```powershell
& 'C:\Program Files\Python313\python.exe' -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install --upgrade pip==26.3.1
& $python -m pip install --only-binary=:all: -r requirements.txt
```

For a fresh tools directory, extract the [official Windows wheel](https://pypi.org/project/eclipse-sumo/1.29.0/#files) as a portable distribution. The digest below is for the win_amd64 wheel only.

```powershell
New-Item -ItemType Directory -Force tools
$release = Invoke-RestMethod https://pypi.org/pypi/eclipse-sumo/1.29.0/json
$wheel = $release.urls | Where-Object filename -eq 'eclipse_sumo-1.29.0-py3-none-win_amd64.whl'
curl.exe -fsSL $wheel.url -o tools/sumo.whl
if ($LASTEXITCODE -ne 0) { throw 'Download failed' }
$expected = '80BC2658C15D3FAF38928E909642262FE6B6CB7E1651C5C0805437AE4437BB8B'
if ((Get-FileHash tools/sumo.whl).Hash -ne $expected) { throw 'Checksum mismatch' }
& $python -m zipfile -e tools/sumo.whl tools/1.29.0
```

Alternatively extract the [Eclipse Windows ZIP](https://sumo.dlr.de/releases/1.29.0/sumo-win64-1.29.0.zip) and place the folder containing bin, data and tools at `tools/1.29.0/sumo`. Run the checks above. For WinError 10013 use a terminal that permits localhost TCP.

## Planned architecture

- Python adapters for SUMO/TraCI and prerecorded footage via OpenCV will emit one observation schema.
- Native fixed time follows the SUMO program. Rule-based policies propose actions for the deterministic safety layer. Only the qualified B-123 learning policy is available for live simulation.
- The Gymnasium environment supports headless PyTorch DQN experiments and reproducible evaluation.
- FastAPI streams SUMO state over WebSockets to the React dashboard. The simulation worker controls the clock independently of browser rendering.

See [the roadmap](PROJECT_PLAN.md), [verification record](PROGRESS.md) and [engineering guidance](AGENTS.md).

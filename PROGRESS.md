# JunctionIQ development history

[Application](README.md) · [Installation and controls](USAGE.md) · [Complete research repository](https://github.com/Amrut00/JunctionIQ/tree/b806983696df4c1d1960341dfd16e041fda7316f)

The initial question was whether changing signal decisions could reduce delay without leaving a lightly used approach waiting indefinitely. We needed to distinguish a controller improvement from a change in arrivals, vehicle mix or simulation speed. We started with a single left-hand-traffic junction and a fixed cycle that could be replayed.

## Phase 0 · Environment setup

The Windows setup pinned SUMO, TraCI and sumolib to 1.29.0. When the release ZIP host was unreachable, extracting the official Windows wheel supplied the same command-line tools.

## Phase 1 · SUMO junction and traffic demand

### 1.1 · Geometry and signal clearance

Three incoming lanes on each of four approaches originally served left, straight and right movements. The network builder mapped signal indices from generated connections. Cars, motorcycles, buses and trucks followed the same movement rules but occupied different lengths of road.

A two-second all-red interval failed the first trajectory checks. At one handover a vehicle was only 3.06 m onto the exit lane, and late buses could still span the junction. Three seconds cleared the original test cases.

### 1.2 · Simulation runner and observations

Each simulation owned its temporary network, process and TraCI connection. This made it possible to test repeated launches and compare seeds without sharing mutable simulator state. The runner exposed controller observations, rendering snapshots and full-episode accounting.

### 1.3 · Demand presets and fixed-time benchmarks

Seeded piecewise Poisson demand supported asymmetric arrival rates and time-varying surges. The initial [fixed-time study](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/fixed-time.csv) covered 45 runs with 17,507 scheduled vehicles and 14,905 crossings. Drainage checks showed that overloaded approaches could retain traffic after arrivals ended. Measuring only completed journeys would hide those vehicles.

### 1.4 · U-turns and extended vehicle classes

The extended geometry added auto-rickshaws and four U-turn movements from the median lane to the outer exit lane. Three seconds then left 16 residual observations. We retained the legacy configuration and used six seconds on the extended network. This experience motivated a separate check of actual clearance before a controlled release.

[Network and U-turn measurements](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/extended.md) · [Original simulation validator](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/junctioniq/simulation/validate.py)

## Phase 2 · Live dashboard and analytics

### 2.1 · Real-time backend

FastAPI handled commands while one worker owned the live simulation. WebSocket messages separated static geometry, vehicle frames and lower-frequency analytics. Generation numbers rejected edits for stale episodes.

### 2.2.1 · Interactive dashboard

PixiJS interpolated the rendered scene between simulation samples.

### 2.2.2 · Demand controls and inspection

Rolling demand submission made future arrivals editable and allowed demand changes to be replayed. Inspection, breakdowns, warnings and reports exposed lane, movement, vehicle-class and approach differences that a single queue total concealed.

### 2.2.3 · Fairness and waiting metrics

We distinguished a vehicle's current continuous wait from its cumulative stopped time. Inclusive delay also counts insertion delay and the age of pending departures. A vehicle can be stuck upstream through several greens even when a stop-line detector reports service. The [metric definitions](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/metrics.md) describe these populations and the missed-green counters.

## Phase 3 · Safety and rule-based controllers

### 3.1 · Signal supervision and service deadlines

The controller interface separated requests from authority over the lights. A controller can hold or request an approach. The deterministic supervisor checks competing demand, minimum green, service feasibility and legal destinations. Controlled operation uses a 10 s minimum, 45 s competing cap, 3 s yellow and at least 6 s all-red. If the previous vehicle has not cleared, the next green waits.

A forced half-second clearance extension produced an unavoidable 90.5 s red interval in a stress test. The distinction matters because a 90 s approach-service target cannot guarantee a maximum wait for each vehicle. We kept separate records for forced service, safety overrides and missed opportunities.

[Supervisor design](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/controller_design.md) · [Safety validation](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/safety_validation.md) · [Scripted safety cases](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/benchmarks/safety.py)

**V1 — Fixed Timer** supplied the native SUMO baseline. **V2 — Smart Cyclic** kept clockwise ordering but skipped empty approaches after 20 seconds of green.

### 3.2 · V3 — Traffic Responsive

V3 used vehicle presence and a three-second passage gap. The [actuation study](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/vehicle_actuated.md) improved delay on ten of thirteen profiles. Heavy, near-saturation and U-turn-heavy demand regressed. Repeated transitions consumed time that might otherwise serve vehicles.

### 3.3 · V4 — Adaptive Priority

V4 combined queue pressure, urgency and a short arrival forecast. The initial version switched too often. A recovery revision reduced heavy delay from 136.81 to 125.12 seconds, still 12.43% above fixed timing in that study. [Pressure controller and ablations](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/adaptive_controller.md)

### 3.4 · Live controller comparisons

Compare used separate SUMO instances and verified the route XML digest before stepping both clocks together. The dashboard also recorded requested and applied actions so that improvements caused by supervisor intervention could be distinguished from a policy's own decisions.

### 3.5 · V5 — Congestion Aware

V5 protected productive greens under sustained competing demand and tracked residual lane queues. In the [matched congestion study](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/saturation_research.md), heavy delay fell from 125.119 to 110.952 seconds against V4. Near-saturation delay fell from 58.562 to 50.922 seconds. U-turn performance varied by seed, and removing lane recovery helped the mean in that stress case.

## Phase 4 · AI controller development

### 4.1 · Gymnasium environment and reward design

The [Gymnasium environment](https://github.com/Amrut00/JunctionIQ/tree/b806983696df4c1d1960341dfd16e041fda7316f/junctioniq/environment) gave each learner 95 detector and signal features. Future demand, route intentions and scenario identifiers stayed outside the observation. A 90-second normalization scale clipped about half the development observations for continuous demand, so the final encoder scaled that field to the 900-second horizon.

The [reward accounting](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/rl_environment.md) charged increases in cumulative stopping and insertion delay, including pending vehicles. Each reward unit represented 100 vehicle-seconds. No extra switch penalty was necessary because yellow and clearance already affected delay. The original reward code remains with the archived environment.

### 4.2 · Masked DQN prototype

After a short masked DQN experiment, the agent chose HOLD on 1,565 of 1,571 free choices across five validation profiles.

### 4.3 · DQN training and HOLD investigation

We investigated whether longer training and a different target calculation could restore voluntary switching. We also measured who actually ended each green.

The longer DQN study completed 50,000 valid transitions and 12,001 updates. V5 averaged 43.93 seconds on that historical validation panel.

### 4.4.1–4.4.2 · Double DQN and exact interval discounting

| Experiment | Validation delay | Behavior |
|---|---:|---|
| [DQN](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/dqn_phase43.md) | 58.59 s | All 883 completed greens ended mandatorily |
| [Double DQN](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/double_dqn_phase441.md) | 59.06 s | HOLD on 99.21% of multi-option decisions |
| [Exact interval discounting](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/ddqn_phase442.md) | 58.85 s | Only 5 of 885 endings were voluntary |

Double DQN and exact discounting did not resolve the reliance on forced service. A valid legal action and an acceptable aggregate delay were insufficient evidence of learned timing.

[Training implementation](https://github.com/Amrut00/JunctionIQ/tree/b806983696df4c1d1960341dfd16e041fda7316f/training) · [DQN diagnostics](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/benchmarks/phase43_audit.py) · [Double DQN results](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/double_dqn_phase441_results.md)

### 4.4.3 · Expert demonstrations

We used V5 as a teacher. The [collector](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/benchmarks/expert.py) recorded 590 episodes, 531,000 callbacks and 73,202 legal voluntary decisions. Ten matched replays checked the logged state and actions. The split contained 58,451 training, 7,416 development and 7,335 audit decisions. Mandatory waiting and the teacher’s schedule could otherwise dominate the HOLD label.

### 4.4.4 · Behavioral cloning

The [observation audit](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/expert_demonstrations.md) informed three student designs. We compared a flat action head with hierarchical HOLD/SWITCH and destination heads, then tested extra sensor history. Two initializations per design gave six fits. Macro-F1 selected checkpoints, but closed-loop runs tested the consequences of following their own actions. The first development comparison favored the 177-input C model. In later shadow checks, disagreement was higher on learner trajectories than on held-out teacher examples.

[Behavioral cloning implementation](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/training/imitation.py) · [Results and error analysis](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/expert_guided_ai.md)

### 4.4.5 · Dataset aggregation and model selection

One [aggregation round](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/training/aggregation.py) retained 20,000 learner-trajectory examples from 162 episodes, including 1,719 disagreements. The revised B model averaged 47.05 seconds against 46.89 for original B on the expanded panel. The intervals did not establish a delay improvement from aggregation. The [selection rule](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/expert_guided_refinement.md) considered fairness, initialization consistency and model size. Among surviving candidates, B needed 95 inputs and 124,038 parameters versus C’s 177 inputs and 145,030 parameters.

### 4.4.6 · Independent decision timing and qualification

We locked B-123 using prior development evidence. It led B-42 on delay, worst-direction delay and fairness interventions. Next we tested whether the neural controller could choose independently of V5’s review schedule. The encoder tracked half-second observations and reviewed every eligible whole second. A single legal action required no inference.

Across 654 qualification runs, pooled independent timing averaged 44.609 seconds against 46.227 scheduled, a 3.50% reduction. The selected B-123 checkpoint averaged **44.913 seconds** independently. B-42 subsequently measured lower delay, but the prespecified checkpoint choice stood. Independent reviews also increased transition time and missed green opportunities.

[Qualification rule](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/independent_qualification.md) · [Checkpoint-specific measurements](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/independent_qualification_results.md)

### 4.5 · Live AI dashboard integration

Simulation and Compare shared frozen CPU weights but allocated a separate causal history per runner. The dashboard exposed masked logits, actual requests, restrictions and overrides. Missing or incompatible weights disabled AI selection. Six 900-second development replays matched the direct qualification implementation on decisions, transitions, directional traffic outcomes and service records.

## Phase 5 · Final independent evaluation

Before running the panel we froze configurations, the B-123 checksum, scenario definitions and primary contrasts. Twenty previously unused demand seeds from 513701 through 513720 crossed thirteen profiles and six controllers. Each matched group reused identical pre-generated demand. Ten primary profiles contributed equally to rank. Three diagnostic profiles stayed separate.

A validator initially rejected 20 single-direction and seven reversal AI cases because it expected a neural call. Those episodes required only single legal actions. After correcting the validator we replayed all 27 without changing the model or demand. The final panel retained all **1,560 episodes**, covering **390 simulated hours**. Active execution including retries took 1,194.89 seconds.

AI V3.1-B had the lowest mean delay on all ten primary profiles at 44.071 seconds overall. The 10,000 paired bootstrap samples resampled whole demand seeds, preserving all profiles and controllers within each seed.

| Reference | AI delay savings | Paired 95% interval | AI wins / ties / losses |
|---|---:|---:|---:|
| Fixed Timer | 26.45% | 24.90–27.89% | 182 / 0 / 18 |
| Congestion Aware | 4.73% | 3.87–5.58% | 148 / 1 / 51 |

Mean CPU inference took 0.465 ms across 37,353 primary calls. AI still averaged 112.919 seconds of delay in heavy traffic. It missed 164.99 green opportunities per primary episode against 158.51 for V5. Its largest individual loss to V5 was 7.581 seconds during a sudden surge.

No collisions, teleports, accounting discrepancies or avoidable service breaches were recorded. One native Fixed Timer release failed geometric clearance on heavy seed 513709. Replay showed the rear of a 10 m vehicle about 0.164 m short of clearing at the boundary. All supervised releases passed. These results describe one simulated junction and one selected model. The published seeds are now spent for independent testing.

[Benchmark implementation](https://github.com/Amrut00/JunctionIQ/tree/b806983696df4c1d1960341dfd16e041fda7316f/benchmarks) · [Frozen methodology](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/final_evaluation.md) · [Complete tables](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/final_tables.md) · [Individual AI regressions](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/final_regressions.csv)

## Post-evaluation work

### Dashboard redesign

The original floating analytics panels obscured traffic and made long tables awkward to inspect. A resizable sidebar grouped Overview, Decisions, Analytics and Controls. Camera resizing preserved focus and zoom. Rapid comparison changes had sometimes left blank maps, so Compare began retrying interrupted startup connections. Current differences moved below the cameras. Benchmarks put the independent study first and collapsed historical experiments. Measurements and policies stayed fixed.

### Repository cleanup and research archive

The application now owns the [inference package](junctioniq/ai), [matched comparison metrics](junctioniq/simulation/comparison.py) and [published dashboard summary](frontend/src/final_summary.json). A fresh installation needs no training environment. Private model weights remain separate. The original [Python tests](https://github.com/Amrut00/JunctionIQ/tree/b806983696df4c1d1960341dfd16e041fda7316f/tests), [frontend tests](https://github.com/Amrut00/JunctionIQ/tree/b806983696df4c1d1960341dfd16e041fda7316f/frontend/tests), [research documentation](https://github.com/Amrut00/JunctionIQ/tree/b806983696df4c1d1960341dfd16e041fda7316f/docs) and [full development log](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/PROGRESS.md) remain accessible at the archived revision.

The public tree went from 219 files to 89. We installed dependencies in a clean export using `pip install --only-binary=:all: -r requirements.txt` and `npm ci`, then checked types, lint and the production build. Chrome exercised the dashboard, paired playback, benchmark rankings and both report formats before and after installing CPU PyTorch and restoring B-123. Local regression copies with updated import paths passed 61 Python tests, 19 frontend tests and 22 scripted safety cases.

For each controller we compared 240 half-second samples on Heavy, development seed 42, against the original implementation. Decisions, signals, queues and final measurements matched after excluding wall-clock timing. We did not rerun the independent panel.

To inspect the original project without disturbing a current checkout, run this command from the repository root after a full clone.

```powershell
git worktree add --detach ../JunctionIQ-research b806983696df4c1d1960341dfd16e041fda7316f
```

Follow the [archived setup](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/README.md) and the study-specific instructions there. Generated datasets, model weights, local logs and installed dependencies were excluded from Git throughout. Reproducing studies that consume those inputs requires restoring them or following the archived preparation steps.

### Model distribution preparation and sidebar fix

We prepared an inference-only B-123 checkpoint locally. It retains the schema, variant and ten parameter tensors. The loader verifies the exact size and SHA-256 of either qualified file before loading. Both produced identical logits on 3,100 masked inputs. On Heavy with development seed 42, all 1,800 half-second decision, signal and queue samples and the final comparison against V5 matched apart from wall-clock timing.

Expanded neural scores inherited the overlay positioning intended for metric definitions. Scoping that rule to the queue panel keeps scores inside the scrolling decision history. Chrome WebGL checks at 1366×768 and 1920×1080 confirmed that all four tabs remained accessible after expanding scores and resizing the sidebar.

### Public model distribution

We published [AI V3.1-B — Expert Guided](https://github.com/Amrut00/JunctionIQ/releases/tag/model-v1.0.0) as `model-v1.0.0` with the inference-only B-123 checkpoint, SHA-256 checksum and PowerShell installer. The model stays outside Git. The [installation guide](USAGE.md#optional-ai) covers automatic and manual setup.

In a fresh Windows clone, Chrome ran SUMO with AI disabled before installation. The published installer retrieved the verified 499,605-byte file and preserved it on a second run. With CPU PyTorch 2.11.0, Simulation displayed neural scores during a Balanced run on development seed 42. Compare loaded the AI controller and advanced both simulations on matched demand. The manual download passed the same checksum check.

# Dashboard layout refresh

Simulation now owns the resizable Overview, Decisions, Analytics and Controls sidebar. Compare shows current differences below the cameras and retries interrupted initial connections during rapid changes. Benchmarks starts with the published Phase 5 results and keeps development panels collapsed. The frozen controllers, demand, safety engine and results are unchanged.

Frontend verification with Node 24 and npm 11 included npm test (19 passed), npm run lint and npm run build (including type checking). Added a camera test for focus and zoom across resizes. Browser checks used local SUMO 1.29.0 and headless Chromium with Canvas rendering at 1366×768 and 1920×1080. Verified playback, queue history, keyboard resizing, expand and split, breakdowns, panel switching, rapid comparison changes with automatic recovery, and benchmark selectors. WebGL screenshot capture timed out here. The private AI checkpoint was unavailable so these checks used rule-based controllers. Recheck AI decisions and WebGL on the original machine before recording the demo.

# Phase 5 complete · independent evaluation

Committed the [protocol](docs/final_evaluation.md) in 2753821 before launch. Screened seed references in project sources and local archives, including temporary test folders. Confirmed the deployed SHA-256. Started `python -m benchmarks.final` with six rule-based workers and two CPU learner workers. Every case uses static demand from the same panel. Initial output validation incorrectly required positive call counts even when only one action was legal. Corrected that check for recovery without changing simulation or policy code.

The first pass took 1,146.44 s and rejected 20 single and seven reversal cases after simulation. The same command validated 1,533 cached outputs and recovered the 27 missing cases in 48.45 s. Confirmed all 27 recorded zero neural calls. No cases dropped. The separate V1 heavy replay took 7.18 s and reproduced the clearance flag at seed 513709. See [results and commands](docs/final_evaluation.md). The 1,560 retained episodes yielded mean delay savings of 15.849 s against V1 and 2.189 s against V5. Both paired 95% intervals exclude zero.

Regenerated all three publications with identical hashes. Ran `python -m pytest tests/test_final.py tests/test_safety.py tests/test_controlled.py tests/test_equity.py tests/test_qualification.py tests/test_live_ai.py tests/test_integration.py -q --basetemp=outputs/pytest5a` (65 passed), `python -m benchmarks.safety` (22 cases), and frontend npm.cmd test (18 passed), run typecheck, run lint and run build (bundle size warning). Verified Chrome filters, gains and wait bins with temporary loopback services. Local screenshots are outputs/5-panel.png, outputs/5-gains.png and outputs/5-waits.png. No remaining SUMO workers. Phase 5 ends here.

# Phase 4.5 complete

Integrated the frozen [AI V3.1-B — Expert Guided](docs/dashboard.md#restore-the-qualified-model) in Simulation and Compare. The shared independent policy keeps causal 95-feature inputs, one-second eligible reviews and the same action mask and supervisor. Each run owns its encoder. Only frozen CPU weights are shared. Fixed Timer remains the default. No training, weight publication or reserved evaluation seeds.

Ran `.\.venv\Scripts\python.exe -m benchmarks.live_ai` with SUMO 1.29.0, extended network, 0.5 s steps, seed 20020, 900 s per arm without warm-up or drain. This audit also needs the original local outputs/imitation445/round.json for direct qualification provenance. Dashboard rolling departures matched pre-generated XML. All six pairs matched every decision and transition, directional and total traffic metrics, service histories and clearance checks. The comparison omits controller labels, added diagnostic metadata and elapsed compute times. Local measurements in outputs/live45.json took 137.92 s for 12 episodes.

| Scenario | Both delay (s/due) | Crossed | Peak queue | Fairness overrides | Safety overrides | Neural calls |
|---|---:|---:|---:|---:|---:|---:|
| Balanced | 25.898 | 288 | 20 | 0 | 0 | 147 |
| Heavy | 127.422 | 669 | 161 | 0 | 0 | 288 |
| Directional imbalance | 34.526 | 333 | 34 | 3 | 0 | 168 |
| Sudden surge | 38.642 | 352 | 50 | 1 | 0 | 168 |
| U-turn heavy | 93.416 | 346 | 86 | 0 | 0 | 284 |
| Isolated | 3.354 | 341 | 14 | 0 | 6 | 7 |

Live inference through selection averaged 525.34 µs across 1,062 calls. No collisions, teleports, uncleared transitions, unaccounted vehicles or avoidable service breaches. The six safety overrides occurred under isolated demand. Heavy congestion still produces long individual waits. This single-seed replay checks equivalence. See [development results](docs/independent_qualification_results.md) for performance across seeds.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pytest tests/test_live_ai.py tests/test_integration.py tests/test_safety.py tests/test_controlled.py tests/test_equity.py tests/test_backend.py tests/test_qualification.py tests/test_catalog.py -q --basetemp=outputs/pytest45full
& $py -m benchmarks.safety
Set-Location frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

69 Python tests passed after moving pytest temp storage under outputs to avoid a Windows permission error. All five comparison pairings passed. Safety ran 22 cases. All 18 frontend tests, type checking, lint and build passed with a Vite chunk size warning. Headless Chrome verified 20× playback, masked logits, history JSON, report JSON/CSV downloads, matched Compare and inline qualification after fixing an overlay. Local screenshots are outputs/45-live.png, outputs/45-compare.png and outputs/45-bench.png. Verified cleanup and disabled selection without PyTorch or valid weights. Stopped here pending separate evaluation authorization.

# Phase 4.4.6 complete

Recorded [qualification gates and checkpoint choice](docs/independent_qualification.md) before running new demand. Selected B-123 using Phase 4.4.5 delay, worst direction and fairness. Verified both frozen checkpoint digests and screened historical seed fields for 20020–20029. Started `-m benchmarks.qualification --workers 8` for 109 demand cases shared by six arms, including three diagnostic profiles on the first three seeds. Independent mode updates the original causal encoder without consulting the V5-derived schedule.

Finished 654 runs in 504.11 s. Ran `-m benchmarks.qualification_report`. [Tables](docs/independent_qualification_results.md) show 44.609 vs 46.227 s, a 3.50% reduction with paired 95% interval −2.258 to −1.034 s. B-123 alone improved 2.08%. All gates passed without supervised breaches. Missed greens and transition time increased. The sandbox blocked the real SUMO reset check, then all 75 targeted pytest cases and 22 safety cases passed with local loopback enabled (commands in the report). No controller, training, safety or frontend code changed. Stop at qualification. Dashboard integration remains future work.

# Phase 4.4.5 complete

Screened previous seed records. Fixed the [protocol](docs/expert_guided_refinement.md) before expanded comparisons. Ran `-m training.aggregation` with the existing demonstration manifest and frozen B/C models. Retained 20,000 examples after 162 complete episodes in 267.12 s (1,719 disagreements). The deterministic last block contributed only through row 20,000. Ran `-m training.refinement train` and `-m training.refinement inspect`. Exactly four fits took 271.37 s with 457 updates/check and selected intervals 9/13 for B and 21/16 for C. No additional training.

Ran `-m benchmarks.refinement_panel` and `-m benchmarks.refinement original --workers 8`. All 212 reference and 556 original/diagnostic cases completed. Ran `-m benchmarks.refinement branches --workers 1`. The first verification incorrectly compared an after-request signal log to a pre-request prefix on switches. Separated original transition verification from the pre-action equality check across branches. All 16 pairs reproduced, with lower delay in seven correction branches.

Ran `-m benchmarks.refinement refined --workers 8`, `-m benchmarks.refinement_report` and `-m benchmarks.refinement_latency`. Verified all 1,192 cases including 424 refined trials. [Measured results](docs/expert_refinement_results.md) show original B/C delay 46.888/46.905 s, AI V3.1-B/C 47.049/47.009 s and V5 47.070 s. The paired intervals for both aggregation effects include zero. The prespecified rule selects 3.1-B on consistency, fairness and complexity for later qualification. No supervised service breaches or safety/accounting failures. Timing ablation merits a larger separate study. No controller promotion, dashboard registration, RL updates or additional aggregation.

Passed `scripts/check_environment.py`, `-m pip check`, `-m benchmarks.safety` (22), `-m benchmarks.preliminary` (259/649/265/309 crossings) and `-m benchmarks.phase441_regression` (650 matching rows). An initial test compared the sample SD after duplicating observations, which changes its degrees-of-freedom correction. Corrected it to test the unchanged bootstrap interval. The focused 35 tests passed, followed by a clean `-m pytest -q --tb=short` (252 passed). Frontend `npm.cmd test` (17), typecheck, lint and build passed with the existing chunk warning. Verified historical classification scores, selected epoch metrics and the committed measurement tables against the local results. Keep all generated data and checkpoints under ignored outputs.

# Phase 4.4.4 complete

Verified the existing demonstration manifest, 58,451 training, 7,416 development and 7,335 audit choices. Ran `-m training.imitation train` once and `-m training.imitation inspect` with project Python. Six supervised fits took 206.70 s. Development macro-F1 selected A epochs 19/11, B 10/23 and C 10/20 for seeds 42/123. All stored checkpoints reproduced their selected scores. No RL fine-tuning or dataset regeneration.

Ran `-m benchmarks.imitation --workers 4`. The first development round matched all 9,000 sensor vectors and timers, pending masks and traffic checks in replay. Independent development on both seeds averaged 44.35/43.86/43.65 s for A/B/C. Selected C, AI V3 — Expert Guided, on development evidence. Keep both initializations offline.

Completed 60 development and 234 validation/diagnostic student runs in the same evaluation command (395.2 s through the last result including ten replays and archive verification). Checked all 468 historical cases. Ran `-m benchmarks.imitation_report`. [Report](docs/expert_guided_ai.md) and [tables](docs/expert_guided_results.md) show primary mean delay 44.67/43.82/44.06 s versus V5 at 43.93 s. B was the validation leader but its two seeds straddled V5. C retained the best audit SWITCH F1 and development result. No student safety incidents or deadline violations. C disagreed on 241/2,532 legal shadow comparisons. Future work should address missed switches on student states. Stop here.

Passed `scripts/check_environment.py`, `-m pip check`, `-m benchmarks.safety` (22), `-m benchmarks.preliminary` (259/649/265/309 crossings), `-m benchmarks.phase441_regression` (650 historical rows excluding timing and presentation), and `-m pytest -q --tb=line` (245 passed). Frontend `npm.cmd test` (17), typecheck, lint and build passed with the existing chunk-size warning. No Phase 5 seeds or live-controller registration. All experiment artifacts stay in ignored outputs.

# Phase 4.4.3 complete

Ran `-m benchmarks.expert --workers 4` with generation seed 443 and `-m benchmarks.expert_audit`. [Collection protocol and results](docs/expert_demonstrations.md) cover 590 recorded episodes and ten ordinary matched development replays in 677.60 s. All paired traces and metrics agreed. Verified 590 demand hashes, 531,000 callbacks and 73,202 legal voluntary reviews (56,513 HOLD and 16,689 SWITCH). The 600-run ceiling stopped collection below 100,000 genuine choices. The feasibility estimate had included 63,315 scheduled waits at this scale. Shards occupy 58.48 MiB under ignored outputs. No safety incidents or service breaches.

On 7,335 audit choices, phase- and mask-matched nearest training rows agreed 87.93% for 95 features, 87.92% with short history and 88.14% for sensor-v1. No exact duplicate groups. Synthetic detector cases show the original representation loses review timing and productive history. Recommend testing the 177-input extension, deterministic review timing and separate switch and destination heads against simpler baselines. No imitation or RL experiment launched. Official validation and Phase 5 demand remain unused in collection.

Passed `scripts/check_environment.py`, `-m pip check`, `-m benchmarks.safety` (22 cases), `-m benchmarks.preliminary` (259/649/265/309 crossings), and `-m pytest -q --tb=line` (234 passed including 17 new). Used loopback-enabled local SUMO checks after the sandbox blocked sockets. Switched the loader fixture to an isolated TemporaryDirectory after Windows denied access to pytest's shared temporary root. Existing disposable checkpoint regression tests ran as part of pytest. Frontend `npm.cmd test` (17), `npm.cmd run typecheck`, `npm.cmd run lint` and `npm.cmd run build` passed with a bundle-size warning. Stop after Phase 4.4.3.

# Phase 4.4.2 complete

Implemented the [exact within-interval discounting study](docs/ddqn_phase442.md). Verified the archived configuration and identical initial weights. Ran `-m training.parallel --workers 4 --config training/phase442.json --output outputs/ddqn_phase442` once. Training took 1,104.31 s for exactly 50,000 valid transitions, 12,001 updates and 321 complete plus four partial episodes. No failures or discards. Seed-20000 monitoring chose the first minimum at 15,000 transitions (64.8773 s). The final panel scored 66.7939 s.

Ran `-m benchmarks.phase442 --workers 4 --evaluate-only`, `-m benchmarks.phase442 --report-only` and `-m benchmarks.phase442_diagnostics`. All 78 new evaluations completed. Checked 390 historical cases, 39 demand hashes, 374 historical half-step returns, all 50,000 exact rewards and raw operational balances. [Results](docs/ddqn_phase442_results.md) show 58.85 s for AI V2.1 versus 59.06 s for AI V2. Supervision rose to 880/885 endings. All five voluntary switches occurred in low traffic. V5 remains Best Overall at 43.93 s. No supervised service violations. The V5 feasibility check timed ten seed-42 episodes in 40.04 s and kept aggregate counts only.

Passed `scripts/check_environment.py`, `-m pip check`, `-m benchmarks.safety` (22 cases), `-m benchmarks.preliminary` (259/649/265/309 crossings) and `-m benchmarks.phase441_regression` (650 matching development rows). Corrected two initial test assumptions about directional yellow labels and masked HOLDs. Python `-m pytest -q --tb=short -k "not test_ranking_uses_measured_delay"` passed 216 tests. After measurement `-m pytest tests/test_catalog.py -q` passed three including the deferred ranking check, covering 217 distinct tests. Frontend `npm.cmd test` (17), typecheck, lint and build passed with a bundle-size warning.

All training and evaluation artifacts stay in ignored outputs. Stop at Phase 4.4.2. Assess V5 label ambiguity before any separately authorized pretraining. Phase 5 seeds remain unused.

# Phase 4.4.1 complete

Implemented [AI V2 — Double DQN](docs/double_dqn_phase441.md), preserving AI V1 — DQN and the original reward, timing and training schedule. Verified archived configuration and every initial weight tensor. Ran exactly once with `-m training.parallel --workers 4 --config training/phase441.json --output outputs/ddqn_phase441`. In 1,340.37 active seconds the learner completed 50,000 valid transitions, 12,001 updates and 320 episodes plus four partial episodes. Zero failures or discards. Monitoring delay fell from 103.40 to 64.51 s at 45,000 and finished at 65.01 s.

Ran `-m benchmarks.phase441` in two groups (three workers for references and four for the locked exports), `-m benchmarks.phase441_branches` for best and double_best, `-m benchmarks.phase441_discount`, `-m benchmarks.phase441_report` and `-m benchmarks.phase441_diagnostics`. Verified 39 matched hashes, 390 evaluations, all original measurements excluding timings, 374 exact-discount transitions and 1,536,128 individual replay draws. All replay and reload checks passed. No supervised deadline breaches or safety failures. [Full comparison](docs/double_dqn_phase441_results.md) gives 59.06 s for selected AI V2 versus 58.59 for AI V1, 60.29 for legal-HOLD and 43.93 for V5 — Congestion Aware. AI V2 chose HOLD at 99.21% of multiple-option decisions. Of 37 voluntary endings, 34 were in low traffic. No AI model was registered for live use.

The sandbox blocked loopback initially. With local TCP, `scripts/check_environment.py`, `-m pip check`, `-m pytest -q --tb=short` (210 tests twice), `-m benchmarks.preliminary` (259/649/265/309 crossings), `-m benchmarks.safety` (22 cases), `-m benchmarks.phase43_audit` and `-m benchmarks.phase441_regression` (650 non-timing rows) passed. Nine focused tests passed after publishing the measured catalog means locally. Frontend `npm.cmd test` (17), `npm.cmd run typecheck`, `npm.cmd run lint` and `npm.cmd run build` passed with a bundle-size warning. Server-rendered controls showed four live choices and expected badges. No browser was connected for visual review. No orphan SUMO processes remained.

Models, raw logs, cases and plots stay in ignored outputs. Stop at 4.4.1. Consider a separate controlled test of exact within-interval discounting. No Phase 5 seeds used.

# Phase 4.3 complete

Investigated the saved smoke model with `-m benchmarks.phase43 initial`. On five fixed seed-20000 profiles it chose HOLD at 1,565 of 1,571 free choices. All 152 completed greens ended under mandatory supervision. Rewards and controllers remain unchanged. See the [experiment protocol and commands](docs/dqn_phase43.md).

Ran 400-step pilots with two and four CPU collectors. Four had the higher measured rate. Started one fresh run with `-m training.parallel --workers 4 --config training/phase43.json --output outputs/dqn_phase43`. A port conflict stopped collection at step 4,008. Serialized startup, added a bounded retry and continued using the same command with `--resume`. At 22,500 the restored inference output matched the inference export exactly and replay continuity passed.

Finished exactly 50,000 valid transitions, 12,001 updates and 315 episodes plus four partial episodes in 1,038.64 active seconds. One startup failure, zero discarded transitions. Greedy panel delay fell from 103.40 to 66.17 s at 15,000 steps and finished at 68.30 s. Ran `-m benchmarks.phase43 final`, `-m benchmarks.phase43_report` and `-m benchmarks.phase43_audit`. All 39 matched demand hashes, 273 evaluations and full replay checks passed. On ten profiles and three validation seeds the selected network averaged 58.59 s versus 57.47 s fixed and 43.93 s saturation-aware. All 883 selected-model green endings were mandatory. See the [per-profile tables](docs/dqn_phase43_results.md). Models, checkpoints, logs and SVGs stay in `outputs/dqn_phase43/` and matched results in `outputs/dqn43_study/`.

Passed `scripts/check_environment.py`, `-m pip check`, `-m pytest -q --tb=short` (201 tests), `-m benchmarks.safety` (22 cases), and a serial replay of 650 archived saturation rows excluding timings. Frontend `npm.cmd test` (16 tests), `npm.cmd run typecheck`, `npm.cmd run lint` and `npm.cmd run build` passed. No orphan SUMO processes remained. Stop here pending a separate decision on Double DQN. No production policy or Phase 5 seed changes.

## Phase 4.2 complete

Implemented [standard masked DQN and local training infrastructure](docs/dqn_training.md). The environment retains its original defaults. Training enables a finite cutoff at locked time limits. Optional within-interval discounting preserves the raw cost ledger. The production dashboard and signal controllers are unchanged.

Installed Torch 2.11.0+cu128 in the Python 3.13.2 environment and verified GPU execution on the RTX 3060 Laptop. The CPU smoke command was `-m training.train --config training/smoke.json --device cpu --output outputs/dqn42 --tensorboard`. A duplicate keyword in checkpoint logging stopped the first attempt after the initial evaluation. Fixed it and resumed the step-zero best checkpoint. All 3,200 requests were legal. Replay warmup ended at 2,000 and 301 updates included one target copy at 2,996. Greedy mean delay across three profiles on validation seed 20000 went from 101.24 to 66.86 s. Fairness interventions increased from five to 47. Treat this as pipeline validation only.

Ran `-m benchmarks.dqn outputs/dqn42/latest.pt` and repeated the comparison with isolated Adam snapshots. Four CPU workers reached 74.25 transitions/s versus 66.58 on CUDA. The training CLI remains single-environment. Independent model reload reproduced validation. The guide includes commands for monitoring, resume and estimates. All model files and experiment data remain local.

Environment checks and pip check passed. `-m pytest -q --tb=short` passed 196 tests including 12 focused DQN tests. Temporary checkpoint tests use dedicated folders after the shared pytest temp directory denied access. Rechecked 22 safety cases and 650 baseline rows excluding timing. Frontend tests (16), type checking, lint and build passed. Investigate reliance on supervisor overrides before longer runs. No full-scale training, Double DQN or Phase 5 evaluation was started.

## Phase 4.1 complete

Implemented the [Gymnasium environment](docs/rl_environment.md) with supervised synchronous proposals, a 95-value public detector vector and vehicle-second cost reconciliation. The 90 s continuous-demand scale clipped about half the development observations. Replaced it with the standard 900 s episode length and repeated the validation matrix. A timing test revealed mandatory supervision at 43.5 s between one-second proposal opportunities. Both on-grid and intermediate interventions now have coverage.

Python 3.13.2, Gymnasium 1.4.0 and SUMO 1.29.0 passed environment and pip checks. The command `-m pytest -q --tb=short` passed 184 tests including Gymnasium's checker. The `benchmarks.environment` run covered 70 matched pairs and 12,610 environment transitions. All summaries, phase transitions and total delay costs reconciled. A fresh direct comparison against the 13-profile Phase 3.5 archive matched 650 rows excluding runtimes. The `benchmarks.safety` run matched all 22 prior safety cases apart from timing. Frontend npm test passed 16 tests, and type checking, lint and build passed. No production dashboard or existing controller behavior changed.

Use `-m junctioniq.environment --scenario heavy --seed 42 --duration 120` for a smoke run and `-m benchmarks.environment_speed` for sequential timing. See the guide for measurements, information boundaries and the proposed future seed split. Review partial observability, terminal handling and fairness tradeoffs before learning experiments. No neural network or training was implemented.

## Phase 3.5 complete

[Congestion diagnosis and experimental service budgets](docs/saturation_research.md) records the hypotheses, commands, matched tables, failure cases and limitations. Ran benchmarks.congestion, benchmarks.saturation --contrasts and benchmarks.saturation --workers 5. Replayed two legal holds. Rechecked all 520 common baseline rows excluding runtime. In the 160-episode main study the experimental arm reduced mean heavy delay from 125.119 to 110.952 s and near saturation from 58.562 to 50.922 s versus Phase 3.3. Low and imbalance matched. U-turn-heavy results varied by seed and removing lane recovery improved the mean. Fixed time remains default.

Initial lane tuples on Flow triggered scalar validation during development. Moved them to Approach and restarted the matrix with the original validator. A boundary miss in replay accounting required measuring the missed-green prefix before the intervention. The dashboard now skips redundant Apply requests after controller selection to avoid exhausting the two comparison slots.

Environment and pip checks passed. Ran `-m pytest -q --tb=short` (171 passed) and `-m benchmarks.safety` (22 cases matched Phase 3.4 excluding timing). Frontend npm test (16), typecheck, lint and build passed. Headless Chrome exercised heavy live decisions, experimental comparison stepping, redundant Apply and benchmark selection against disposable local servers. Review the tradeoffs before any Phase 4 work. No RL work started.

## Phase 3.4 complete

Integrated [three live controllers, decision history, supervision, matched comparison and benchmarks](docs/dashboard.md). The single live owner retains native fixed time by default. Controller changes create fresh paused generations. [Compare](docs/backend.md) owns a separate lockstep pair per connection. Local benchmark loading checks demand hashes and rejects partial matrices. No controller weights, simulation physics, safety settings or benchmark definitions changed.

With the project interpreter, environment checks and pip check passed. `-m pytest -q --tb=short` passed 163 tests. `-m benchmarks.safety` reproduced the previous 22 cases apart from timing. Eighteen 900 s seed 42 session runs matched direct rolling Runner summaries and shared fields in the prior matrix across six profiles and three controllers. Fixed-time crossings remained 259 balanced, 649 heavy, 265 directional imbalance and 309 U-turn heavy. The new integration tests also replay seed 123 edits. A comparison at time zero exposed an undefined computation average. It now stays null until the first tick.

In frontend, npm test passed 16 tests. Type checking, lint and production build passed. Chrome exercised real SUMO at 20× and both target resolutions. See the dashboard guide for draw rates and JS heap limits. Screenshots and generated data stay in ignored outputs. Review the UI and measured limitations before starting the next phase. No training or new policy development was undertaken.

# Phase 3.3 complete

Implemented the [offline pressure and delay controller](docs/adaptive_controller.md) with aggregate discharge, saturation and service history. The policy compares normalized scores, protects early platoon discharge and yields to service urgency. The dashboard retains native fixed time.

Running `-m benchmarks.adaptive --workers 4` with the project interpreter on SUMO 1.29.0 produced 160 matched runs across 13 profiles, seeds 42 and 123, each 900 s. The first 134-run experiment switched too often. A single recovery revision improved heavy delay from 136.81 to 125.12 s but left it 12.43% above native. Adaptive reduced delay on 10 profiles versus native and seven versus actuated, with two ties against actuated. All shared baseline outcomes matched except timing. Five local CSV tables are in `outputs/adaptive/`.

Environment and pip checks passed. `-m pytest -q --tb=short` passed 157 tests. `-m benchmarks.safety` replicated 22 cases. The separate forced half-second clearance extension gave one unavoidable 90.5 s red interval. No supervised benchmark deadline misses occurred. The documented 120 s heavy SUMO-GUI trace finished with 47 crossings and zero pending. Frontend npm test (13), lint, typecheck and build passed. Review repeated misses, directional regressions and lost green under congestion before subsequent research. Unseen evaluation seeds remain reserved.

# Phase 3.2 complete

Implemented [vehicle actuation and matched evaluation](docs/vehicle_actuated.md) for offline extended-network runs. Detector history updates at 0.5 s, proposals at 5 s and the starting gap is 3 s. The supervisor owns execution. The dashboard and default runner retain native fixed time.

With the project interpreter, `-m benchmarks.actuated --workers 3` ran 94 SUMO 1.29.0 episodes of 900 s on development seeds 42 and 123. Inclusive delay improved on 10 of 13 profiles. Heavy (+4.61%), near saturation (+10.00%) and U-turn heavy (+3.77%) regressed. No supervised deadline misses or safety incidents occurred. Seed 42 native crossings remained 259/649/265/309. The local tables in `outputs/actuated/` include directional measurements, absolute and relative changes and two-seed summaries.

`-m benchmarks.safety` reproduced the Phase 3.1 outcomes apart from timing. Environment and pip checks passed. `-m pytest -q --tb=short` passed 142 tests. Frontend npm test passed 13 tests and lint, typecheck and production build passed. The documented isolated SUMO-GUI smoke run finished 120 simulated seconds with 21 crossings and 3 pending. Review missed greens under congestion before evaluating later policies. Reserve unseen seeds for Phase 5.

# Phase 3.1 complete

Added the [offline controller boundary and safety engine](docs/controller_design.md), bounded records, a runner-owned extended-network adapter and scripted experiments. Default native fixed time, API and dashboard choices are unchanged. No adaptive, pressure, vehicle-actuated or RL policies were added.

Fixed missed-green counting based on planned duration by using the final executed sample. Replaced controlled countdowns with mandatory remaining time, distinguished absent context from a valid empty zone, and checked actual indications and vehicle rears before release. Corrected two test assumptions during development. A rate-limit probe initially landed on a legal decision boundary and a vehicle cohort check ran after the car had already entered. The final tests check the intended samples.

Environment and dependency checks passed. From the root, `.\.venv\Scripts\python.exe -m pytest -q --tb=short` passed 126 tests. In frontend, `npm.cmd test` passed 13 tests and `npm.cmd run typecheck`, `npm.cmd run lint` and `npm.cmd run build` succeeded. See [reproduction commands](README.md#validate-signal-safety).

With SUMO 1.29.0, `benchmarks.preliminary` retained 259/649/265/309 crossings and matched all prior native outcome fields. The [controlled validation](docs/safety_validation.md) with `benchmarks.safety` covered eleven 180 s scripts each at seeds 42 and 123. Across 256 stage changes and 81 green releases there were no uncleared handovers, service-target misses, collisions, teleports or missing vehicles. An independent bus stall required 9.5 s extra all-red. These checks cover an isolated synthetic junction. Approach service does not ensure individual passage. Future work can evaluate policies against the preserved native baseline in a later phase.

# Phase 2.2.3 complete

Phase 2.2.2 passed manual review. Added expanded and split analytics, selectable table columns, chart expansion, compact sidebar records, optional diagnostics and traffic feedback. Added per-vehicle cumulative thresholds, complete missed greens, residence, pending accounting, active warnings and grouped exports. Simulation physics, observation and controller remain unchanged.

Ran the [dashboard checks](docs/dashboard.md) and `.\.venv\Scripts\python.exe -m benchmarks.preliminary`. Environment, pip check, 91 pytest cases, 13 Node tests, typecheck, lint and build passed. A regression initially found inconsistent group timestamps. Moving time_s into the shared record calculation restored parity. [Matched seed-42 measurements](docs/metrics.md) retained 259/649/265/309 crossings.

The old polling pattern retrieved full reports every wall second. At the heavy horizon five local construction and compact JSON encoding trials averaged 48.60 ms for 388,096 bytes versus 5.09 ms for 4,232 bytes for Approaches. Unpaced instrumented step loops took 3.42/16.32/6.64/7.38 wall seconds in benchmark order. Host load varied and browser validation overlapped part of this run. Detailed evaluation adds work. These timings do not isolate incremental simulation cost.

Real headless Chrome, Vite, Uvicorn and SUMO on isolated test ports verified both layouts, combined filters, vehicle and lane picks, diagnostic layers, sortable tables, charts, warning view, injection, scheduled surge, pause, refresh, multiple resets, finish and restart. A response held across reset could not overwrite the new generation. All 2,266 CSV paths matched JSON at the paused snapshot. No browser errors. Both 1366 x 768 and 1920 x 1080 fit. At 20x heavy with History open, the simulation advanced 59.5 s in 3.0012 wall seconds with WebGL draws on 177 animation timestamps (59.0/s). Refresh restored 370 samples. During simultaneous 1 s full-report polling and live Approaches reads, 30 comparisons to server time yielded mean/max age 9.75/18.5 versus 2.27/4.5 simulated seconds. This short comparison uses the current server for both paths. Display refresh and long-run multi-client performance remain unmeasured.

A final repeat after formatting timestamps measured 60 simulated seconds in 3.0012 wall seconds and 180 draw timestamps. Mean/max ages were 9.87/20 s for full polling and 2.43/4.5 s for Approaches. Refresh restored 364 samples. Next step is manual review. No Phase 3 changes.

# Phase 2.2.2 complete

Phase 2.2.1 passed manual visual review. Added step-level queue and wait records, fairness excursions, report and incremental series endpoints, map inspection, analytics tables, uPlot charts, demand editing and JSON/CSV exports. Reused the episode counters, occupancy, active observations, trip records, stop monitor and runtime event engine. Fixed time and the controller schema remain unchanged.

The [four seed-42 measurements](docs/metrics.md) from `.\.venv\Scripts\python.exe -m benchmarks.preliminary` matched direct SUMO 1.29.0 runs. Crossings were 259 balanced, 649 heavy, 265 directional imbalance and 309 U-turn heavy. No collisions, teleports or missing demand. See the [walkthrough and check commands](docs/dashboard.md). Environment and pip checks passed, as did 84 pytest cases, 12 frontend tests, typecheck, lint and production build.

Headless Chrome used isolated Vite and Uvicorn ports with real heavy traffic. Checked sorting, combined filters, map selection, vehicle details, all tabs, five demand changes and both downloads. At 1366 x 768 and 1920 x 1080 the document fit the viewport. With History open at 20x on the larger viewport, 59.5 simulated seconds elapsed in 3.0003 wall seconds with WebGL draws on 177 distinct animation timestamps (59.0/s versus 59.6/s previously). Refresh restored 371 samples at 185.5 s. No browser errors. This short check measures drawing activity, not display refresh or sustained multi-client capacity.

Reports and incident logs live in server memory. Long episodes increase detailed query costs. Export before replacing an episode or shutting down. Next review the dashboard manually before Phase 3 safety and adaptive controller work.

# Phase 2.2.1 complete

Added the [interactive live dashboard](docs/dashboard.md) using the existing 2.1 protocol. The guide covers Windows setup, commands, scene geometry, interpolation and metric populations. Node 26.1.0 and npm 11.14.1 were used. Frontend type checking, lint, eight tests and production build passed. The environment check, pip check and 80 Python tests passed.

Headless Chrome exercised balanced, directional imbalance, heavy and U-turn-heavy traffic with seed 42, all playback speeds, pause, step, reset, seed and horizon changes, refresh, two synchronized clients, camera, fullscreen and backend restart. At 1366×768 and 1920×1080 the document fit the viewport. Heavy traffic at 20× on the larger viewport produced WebGL draws on 179 distinct animation timestamps in 3.0012 wall seconds (59.6/s). This short headless sample measures rendering activity, not physical display refresh.

Chrome logged two connection refusals during the intentional server outage. It rejoined the new paused session automatically. A forced browser closure initially stalled Windows server shutdown. Added page lifecycle cleanup and documented a bounded Uvicorn shutdown. Final controlled server stops completed cleanly. Screenshots are local under outputs/. Detailed analytics, comparisons and adaptive control remain pending.

# Phase 2.1 complete

Phase 1.4 passed manual visual verification. Added [local REST controls and WebSocket streaming](docs/backend.md), a dedicated SUMO worker, versioned snapshots and a standalone client. Scenario resets retain the network and immediate demand edits now coexist with future events. Added regression and loopback tests for ordering, replay, concurrent controls, reconnect, failure recovery and shutdown.

The README environment smoke test and pip check passed. The project interpreter ran 80 tests in 41.63 s. Run `& $py -m benchmarks.backend` for the matched seed-42 comparison. The initial polling implementation skipped 13 balanced and four U-turn-heavy frames. Worker notifications delivered all 361 frames and 90 analytics updates per 180 s experiment at 19.902–19.929× with one local reader. Balanced, heavy and U-turn-heavy summaries matched direct Runner results. The client verified the initial 16-movement paused state with `& $py scripts/live_client.py --once`.

Use a single local server process. Slow clients can skip frames. Runtime events and analytics are session-local. The frontend remains pending.

# Phase 1.4 complete

Implemented the optional 16-movement network, auto-rickshaws, granular evaluation and inspection, bounded history, rendering schema 1.4 and rolling demand replay. [Commands and contract](docs/extended.md) include the 120 s surge demo (37 to 46 scheduled). A three-second clearance left 16 residual vehicle observations at handovers. Six seconds cleared all tested handovers. Legacy stays at 104 s.

Environment, pip check, 74 tests and original validation passed. Repeated all 45 legacy runs and compared both summary and drainage CSVs excluding startup and wall timings. All deterministic fields matched. [Extended results](docs/extended-results.md) cover 27 preset and three stress runs, a separate capacity estimate of 870.58 vehicles/hour per approach and matched performance. The nine presets had 525 unfinished trips after drainage. The separate stress case had 51. All were accounted for. GUI smoke ran one 116 s stress cycle with 47 scheduled and 19 crossings including 10 U-turns.

Phase 2 remains pending. Keep historical queries separate from live frames and reserve the lightweight observation path for controller work.

# Phase 1.3 complete

Added [nine demand presets and a fixed-time benchmark](docs/scenarios.md). The original five development-seed balanced XML hashes matched Phase 1.2. The 104 s program, network and vehicle types were unchanged. The final calibration measured 343.16 queued straight exits/hour per approach. Near-saturation and heavy presets use 560 and 960 vehicles/hour per approach.

The [primary benchmark](docs/fixed-time.csv) covered 45 runs of 900 s, 17,507 scheduled vehicles and 14,905 crossings. Conservation passed every 100 s. The separate [300 s drainage check](docs/drainage.csv) showed residual overload in heavy and directional traffic and one surge run. No collisions, teleports, emergency braking or missed internal-lane observations were found. Seed 42 heavy trajectories confirmed 679 crossing IDs (358 cars, 229 motorcycles, 68 trucks, 24 buses). All 856 inserted trip waits matched SUMO, totalling 73,464 stopped vehicle-seconds.

Environment smoke, pip check, 61 pytest cases, the original three-seed and clearance validation and a 60 s heavy GUI run passed. Run commands are in README. The new inclusive delay captures observed stops and both realized and pending insertion delays. Unfinished demand now excludes future departures. Raw schedules and per-run outputs stay local. The synthetic scenarios and development seeds are for development only.

# Phase 1.2 complete

Implemented isolated TraCI runners with reset, optional pacing and GUI, controller observations, rendering snapshots and full-episode accounting. The Phase 1.1 road and signal sources are unchanged. See [CLI commands](README.md), [measurement definitions and all benchmark timings](docs/runner.md) and [seed 42 at 82 s](docs/observation.json).

At 900 seconds, no warm-up, 0.5 s steps, all scheduled vehicles inserted. No pending vehicles, unexplained losses, collisions or teleports.

| Seed | Inserted | Delayed | Crossed | Arrived | Active | Stopped vehicle-s | Mean queue | Peak queue |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|42|284|8|268|255|29|9018.5|10.0511|21|
|123|334|14|312|301|33|10761.5|11.9900|27|
|2026|277|18|254|248|29|7779.0|8.6744|19|

The benchmark ran nine timed replays and nine separate SUMO output audits. All modes matched within each seed. Seed 42 at 100 seconds yielded 12 crossings versus five arrivals. Tripinfo matched 530 stopped vehicle-seconds and 59.2 s mean completed travel time. A controlled same-lane pair produced one pending insertion, two crossings and two completions. Concurrent seeds 42 and 123 stepped independently and reset reproduced the seed-42 observation and summary.

Final pytest run passed 27 tests in 6.85 s. Environment smoke, pip check, all Phase 1.1 validation runs and a five-second paced GUI demo passed. No remaining SUMO processes. Controller observations assume three lanes per direction and the validated signal grouping. No calibration, frontend or policy work included.

# Phase 1.1 complete · 2026-12-28

Built the left-hand network, link-derived static program, four vehicle types, seeded balanced demand and SUMO-GUI view. Commands and inputs are in [README](README.md). SUMO 1.29.0, 0.5 s steps, no warm-up. No package changes.

## Clearance decision

At 20/3/2 seconds, seed 2026 had west_00250 only 3.06 m into east_out_1 at the 600 s handover. Eight late bus crossings also left part of the bus inside when the next green began. With 3 s all-red the cycle is 104 s. At every handover the preceding step's trajectory sample had no internal vehicle and no exit position shorter than the vehicle length. This conservative check applies to these runs only.

## Measured runs

The validation module timed separate SUMO processes including startup and output, excluding network generation and postprocessing. The longer replay includes trajectory output. All rows recorded zero collisions, teleports, emergency braking, route warnings and discards. Junction collision checks were enabled.

| Seed | Sim s | Wall s | Scheduled | Departed | Arrived | Active | Waiting | Remaining |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 42 | 900 | 0.2664 | 284 | 284 | 255 | 29 | 0 | 29 |
| 42 | 1200 | 0.3625 | 284 | 284 | 284 | 0 | 0 | 0 |
| 123 | 900 | 0.2765 | 334 | 334 | 301 | 33 | 0 | 33 |
| 123 | 1200 | 0.3942 | 334 | 334 | 334 | 0 | 0 | 0 |
| 2026 | 900 | 0.2596 | 277 | 277 | 248 | 29 | 0 | 29 |
| 2026 | 1200 | 0.3464 | 277 | 277 | 277 | 0 | 0 | 0 |

Controlled validation sent a truck and bus through each movement in successive cycles, starting at maximum speed 17 and 22 m from the stop line respectively, one second before yellow. All 24 entered during yellow and completed by 350 s (0.1507 wall seconds). All drained traces passed entry, internal traversal, exit lane and clearance checks. No red entries were observed.

SUMO-GUI ran through 85 s and exited 0. A rendered snapshot at 82 s showed the centered junction, lane markings, arrows, signal bars and vehicles. Interactive manual inspection remains available. The environment smoke test exited 0, pytest passed 20 tests in 1.87 s, pip check passed and no SUMO tools remained running. No unresolved Phase 1.1 blockers. Review the assumptions before extending Phase 1.

# Phase 0 complete · 2026-12-28

Started in an empty JunctionIQ directory outside any repository. Initialized main, created .venv, pinned four direct dependencies, extracted portable SUMO, added setup documentation, Git exclusions, environment validation and tests. No remote or commit. No project intersection or later-phase implementation.

## Machine snapshot

- Windows 11 Home Single Language 10.0.26300 x64, i7-12700H with 20 logical processors. Windows reported 16,389,092 KiB visible and 986,744 KiB available. C drive had 378,708,799,488 bytes free.
- NVIDIA RTX 3060 Laptop GPU, 6144 MiB, driver 580.88. nvidia-smi reported CUDA compatibility 13.0. Installed nvcc reported 12.8.93.
- Git 2.44.0.windows.1, Node v26.1.0, npm 11.13.0, VS Code 1.151.1 (Cursor precedes it on PATH).
- C:\Windows\py.exe listed standard and free-threaded 3.13 under C:\Program Files\Python313. Selected standard python.exe 3.13.2 AMD64. The Chocolatey 3.12 shim points to a missing interpreter. Base pip 24.3.1 was left unchanged.
- No existing project environment, SUMO binaries on PATH, standard Eclipse SUMO installation or SUMO_HOME detected.

## Dependencies

Local pip 26.3.1 installed numpy 2.5.5, pytest 9.2.0, traci 1.29.0 and sumolib 1.29.0. Indirect packages were colorama 0.4.6, iniconfig 2.3.1, packaging 26.4, pluggy 1.7.0 and Pygments 2.21.1.

The full Windows wheel resolution succeeded with 37 packages including indirect dependencies. The local report is ignored by Git. Repeat with the environment interpreter using

```powershell
.\.venv\Scripts\python.exe -m pip install --dry-run --ignore-installed --only-binary=:all: numpy pytest traci==1.29.0 sumolib==1.29.0 gymnasium stable-baselines3 torch fastapi uvicorn opencv-python --report .venv/resolve.json
```

The resolver selected Gymnasium 1.4.0, Stable-Baselines3 2.9.2, torch 2.16.0, FastAPI 0.169.1, Uvicorn 0.58.0 and opencv-python 5.1.0.95. NumPy and torch had cp313 Windows x64 wheels and OpenCV had an abi3 wheel. Future packages were only resolved. Verify runtime and GPU support before training.

## Validation and issues

The [Eclipse release](https://eclipse.dev/sumo/docs/Downloads.html) ZIP host was unreachable. Extracted the official eclipse-sumo 1.29.0 Windows wheel after matching PyPI SHA-256 (see README). All five executables returned 1.29.0 with --version.

The sandbox denied localhost TCP (10013). Repeating scripts/check_environment.py with loopback permission returned TraCI API 22, SUMO 1.29.0, 4 junctions and 16 edges including internal edges. Five steps returned 1, 2, 3, 4 and 5 seconds from zero. PID 39548 exited 0, temporary directory removed, zero remaining SUMO processes.

Initial pytest discovery included vendor wx tests. Scoped pytest.ini to tests/. Three project tests passed covering imports and pins, missing executables, and process and directory cleanup on connection failure. pip check reported no broken requirements. Git ignored .venv and tools while allowing network, route, configuration and Python source paths.

No Phase 0 blockers remain. Available memory was low during inspection. Recheck before heavy workloads. Next, review the Phase 1 movement layout and seeded demand before building the left-hand scenario.

Physical memory modules totalled 16 GiB. Final verification under the Windows user account passed after correcting ownership of the newly initialized Git metadata and avoiding cross-account pytest cache and temporary fixture directories. Three tests passed in 1.11 s. Repeat smoke PID 26620 exited 0 with the same measurements and zero remaining processes.

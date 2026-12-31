# Phase 4.3 · AI V1 — DQN experiment

## Protocol recorded before the primary run

One fresh standard DQN, initialization seed 42, at most 50,000 valid transitions. Use the unchanged Phase 4.2 defaults except the budget and evaluation configuration in [phase43.json](../training/phase43.json). Choose the first strict minimum of equal-profile mean demand-normalized delay at initialization and every 5,000 steps on balanced, heavy, near saturation, directional imbalance and U-turn heavy with seed 20000. Lock this choice before testing other validation seeds. No reward changes or Phase 5 samples.

## Investigation before training

The [Phase 4.2](dqn_training.md) initial network was reconstructed using its serialized configuration and seed. The saved best-model.pt was loaded independently. Matched seed 20000 at 900 s reproduced both sets of three published delays and the change from five to 47 fairness overrides. Across five profiles the initial network held on 940 of 1,013 multiple-action opportunities and ended 73 of 185 completed greens voluntarily. The smoke model held on 1,565 of 1,571 multiple-action opportunities. All 152 green endings were mandatory. All five cases included a 35 s HOLD streak after minimum green. The 89 fairness and one safety overrides occurred between proposal epochs. On 56 endings the model requested the only permitted destination. Another six involved a mandatory end with destination choice. The override counter alone misses mandatory changes where the proposal agrees with supervision.

The archived 3,200 transitions include 576 forced states (18%). Low alone contributed 299 of them. Evening rush contributed 693 transitions versus 171 for morning rush. Uniform scenario sampling followed by uniform within-profile sampling yields an expected 15.85% forced fraction on this final buffer. This reduces count imbalance but still samples forced states and correlated HOLD sequences. Successor vectors and masks matched the next inputs throughout uninterrupted episodes. The algorithm trains on the requested legal action, including HOLD when a subsequent intermediate tick intervenes. These observations support a policy relying on enforced service. They cannot establish that a particular replay feature caused it.

### Matched diagnosis

The first five columns give delay per scheduled vehicle in seconds. The remaining columns show mean crossings per run, total missed vehicle-green opportunities and maximum demand-bearing red in seconds. Each arm used the same demand hashes. V1 — Fixed Timer has a scheduled cycle and no policy decisions or intervention counts.

| Controller | Balanced | Heavy | Near saturation | Directional | U-turn | Crossed | Missed | Red |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 — Fixed Timer | 35.81 | 105.47 | 47.80 | 79.54 | 85.46 | 397.2 | 1275 | 93 |
| V2 — Smart Cyclic | 36.18 | 108.46 | 48.06 | 74.35 | 85.70 | 393.2 | 1349 | 90 |
| V3 — Traffic Responsive | 30.16 | 113.69 | 46.27 | 36.67 | 84.44 | 403.2 | 1274 | 90 |
| V4 — Adaptive Priority | 23.94 | 116.42 | 50.61 | 27.83 | 81.25 | 398.2 | 1620 | 86 |
| V5 — Congestion Aware | 23.94 | 108.27 | 50.71 | 27.83 | 75.48 | 404.6 | 1219 | 90 |
| AI V1 — DQN (initial) | 54.17 | 155.67 | 93.87 | 95.01 | 118.25 | 338.8 | 2593 | 90 |
| AI V1 — DQN (smoke) | 38.68 | 106.10 | 55.80 | 57.75 | 86.40 | 401.8 | 1361 | 90 |

Count a proposal opportunity on a green decision grid from 10 s through the last instant before the horizon. Remove the duplicate current-direction request. Free means at least two legal actions. Risk flags a remaining service margin of at most the 9 s intergreen plus one proposal interval, a descriptive proxy. The supervisor also considers future service orders. Changes count on-grid green endings including overrides. Between counts overrides outside these opportunities. All such events in this diagnostic were off grid. Vectors give counts in HOLD, north, east, south, west order. Executed refers to the immediate action at the same boundary. A later supervisor switch never becomes a replay action.

| Arm | Opportunities | Free | Forced | At risk | Changes | Between | Requests | Executed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| V2 — Smart Cyclic | 330 | 314 | 16 | 140 | 56 | 103 | 282/8/9/13/18 | 274/11/12/14/19 |
| V3 — Traffic Responsive | 332 | 310 | 22 | 104 | 81 | 84 | 267/17/13/17/18 | 251/22/18/19/22 |
| V4 — Adaptive Priority | 350 | 343 | 7 | 10 | 178 | 4 | 172/48/44/43/43 | 172/48/44/43/43 |
| V5 — Congestion Aware | 1391 | 1303 | 88 | 127 | 170 | 2 | 1223/46/42/40/40 | 1221/46/44/40/40 |
| AI V1 — DQN (initial) | 1145 | 1013 | 132 | 137 | 180 | 5 | 965/45/37/39/59 | 965/45/37/39/59 |
| AI V1 — DQN (smoke) | 1652 | 1571 | 81 | 126 | 62 | 90 | 1590/14/12/19/17 | 1590/14/12/19/17 |

HOLD streaks start at the first eligible HOLD and run until a switch, changed request or horizon. HOLD and green columns show mean of episode means / observed maximum in seconds. Ending counts show supervisor / voluntary, including forced agreements in the supervisor count. Rates give overrides per hour / per completed green / per opportunity, pooled over 1.25 h per arm. Different cadences affect the opportunity denominator.

| Arm | HOLD | Green | Endings | Fairness | Safety |
| --- | ---: | ---: | ---: | ---: | ---: |
| V2 — Smart Cyclic | 7.38/10 | 19.25/24 | 113/46 | 88.8/0.698/0.336 | 0 |
| V3 — Traffic Responsive | 9.07/30 | 18.11/41 | 100/65 | 80/0.606/0.301 | 0 |
| V4 — Adaptive Priority | 7.54/34 | 15.63/45 | 5/178 | 2.4/0.016/0.009 | 0.8/0.0055/0.0029 |
| V5 — Congestion Aware | 7.22/35 | 17.19/45 | 66/106 | 2.4/0.017/0.002 | 0.8/0.0058/0.0007 |
| AI V1 — DQN (initial) | 15.17/31 | 15.45/41 | 112/73 | 4/0.027/0.004 | 0 |
| AI V1 — DQN (smoke) | 15.75/35 | 20.45/45 | 152/0 | 71.2/0.586/0.054 | 0.8/0.0066/0.0006 |

Mean green allocation (s) / delay (s) / crossings by approach. The initial west bias largely disappeared. Waiting for enforced changes can lengthen productive greens and reduce transition losses, but the smoke network left much of the scheduling to the interlock. Its directional delay still exceeded twice the adaptive result.

| Arm | North | East | South | West |
| --- | --- | --- | --- | --- |
| V1 — Fixed Timer | 160/81.9/113.4 | 160/55.1/94.6 | 160/68.7/102.2 | 141/57.4/87 |
| V2 — Smart Cyclic | 162.5/80.6/110.8 | 151.5/55.8/93.2 | 150.5/68.9/96.4 | 150.9/59.4/92.8 |
| V3 — Traffic Responsive | 177.2/64.3/123.8 | 146.8/58.2/94.4 | 142/70/93.4 | 137/56.2/91.6 |
| V4 — Adaptive Priority | 176.7/58.1/124.4 | 136.2/57/94 | 133.6/71.8/91.8 | 126.7/54.5/88 |
| V5 — Congestion Aware | 178.7/52.9/124.4 | 140.8/54.3/95.2 | 139.4/71.3/93.4 | 132.5/51.9/91.6 |
| AI V1 — DQN (initial) | 133.8/114.5/95 | 83.4/119.6/68.8 | 80.2/127.1/71.4 | 271/20.1/103.6 |
| AI V1 — DQN (smoke) | 185.7/70.4/122.4 | 150.2/62.4/98 | 150.1/72.5/93.4 | 141.1/60.7/88 |

## Training and recovery

Use the extended intersection with the existing 100 m detector, 0.5 s physics, zero warm-up time and 900 s horizon. Cyclic, actuated and pressure/delay adaptive keep their 5 s grid. Saturation and DQN use 1 s. All supervised arms retain minimum green, yellow, clearance, occupancy checks and service deadlines. Native uses its original 20/3/6 s schedule. Supervision stays active throughout training.

The CPU learner uses one Torch thread, 95 inputs, ReLU layers of 256, 256 and 128 units and five outputs. Adam uses 0.0003, batch 128, smooth L1 loss and gradient norm clipping at 10. Replay holds 100,000 transitions. Update on step 2,000 then every four valid transitions. Copy the target every 1,000 updates. Epsilon decays linearly from 1 to 0.05 over 40,000 valid transitions and stays there.

The reward is minus the increment in stopped plus insertion and pending delay divided by 100. Use the undiscounted interval cost plus 0.995 raised to actual elapsed seconds times the largest legal target-network value. Illegal actions are masked before maximization. Time limits at a real proposal retain the successor mask and bootstrap. Locked cutoffs end the return because the artificial HOLD at a mandatory interval has no learned continuation there. This finite-horizon approximation can affect estimates near 900 s. Reset HOLD is a valid forced transition. No extra penalties were introduced.

The original single-environment CLI remains available. The parallel CLI uses Windows spawn, one owned SUMO per worker and one outstanding request per duplex pipe. The parent samples actions in batches with distinct global epsilon positions, processes replies in worker order and stops batches at update, checkpoint, validation and budget boundaries. No optimizer state lives in workers. Shuffled blocks issue each training profile once. Each worker permutes a disjoint stride of seeds 10000 through 19999. Different action durations make transition totals unequal.

A 400-transition pilot (300 s episodes, warmup 128) produced 69 updates with each worker count. Four workers took 7.454 s (53.66/s), two took 7.629 s (52.43/s), after learner construction including shutdown. Neither discarded experience or lost a worker. The small difference supports a tentative choice of four. These short trials used concurrent startup. The earlier 74.25/s hardware benchmark had a different workload.

A Windows port collision during episode startup stopped the primary at 4,008 valid transitions. The failure checkpoint preserved the learner, optimizer, target, replay, random states, issued seeds, live action traces and counters. Startup now waits for each TraCI handshake before starting the next worker and retries an early server exit once. Normal simulation steps still run concurrently. Recovery replayed unfinished episodes only to reconstruct their simulators. No recovered steps reentered replay. Ctrl+C requests a stop after the active batch. Allow validation and cleanup to finish. Only the latest full checkpoint is retained, normally written every 2,500 transitions. The inference exports omit replay. An abrupt power loss can leave logs ahead of a checkpoint.

## Windows reproduction

From the repository root in PowerShell, with [local SUMO installed](../README.md), use the project interpreter. The initial diagnosis requires the existing Phase 4.2 artifact. Each training command requires a new directory. The primary command documents the one authorized run. Do not repeat it over a completed experiment.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements-rl.txt
& $py -m benchmarks.phase43 initial
& $py -m training.parallel --workers 4 --pilot --output outputs/dqn43_pilot4
& $py -m training.parallel --workers 2 --pilot --output outputs/dqn43_pilot2
& $py -m training.parallel --workers 4 --config training/phase43.json --output outputs/dqn_phase43
```

In another PowerShell window, follow the run. Ctrl+C in this window only stops the file monitor.

```powershell
Get-Content outputs/dqn_phase43/progress.csv -Tail 5 -Wait
Get-Content outputs/dqn_phase43/scores.csv
```

For an interrupted run only, after the trainer exits, retain the worker count, configuration and output path. The cap includes experience from before interruption.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m training.parallel --workers 4 --config training/phase43.json --output outputs/dqn_phase43 --resume
```

After training, run the matched matrix, regenerate plots and verify the checkpoint. The last command optionally replays the selected model through the instrumented Gymnasium interface.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m benchmarks.phase43 final --root outputs/dqn_phase43 --workers 4
& $py -m benchmarks.phase43_report --root outputs/dqn_phase43
& $py -m benchmarks.phase43_audit --root outputs/dqn_phase43
& $py -m training.evaluate outputs/dqn_phase43/best-model.pt --device cpu
```

The training directory holds `initial-model.pt`, `best-model.pt`, `final-model.pt`, `latest-model.pt`, recoverable `latest.pt`, configuration, system metadata, summary, failure history and CSV logs. Open `learning.svg` for exploratory episodes, raw loss, trailing 100-update loss, Q estimates, unclipped gradient norm, exploration, replay and 500-transition request shares. The forced line overlaps the five action categories. Open `validation.svg` for greedy traffic and intervention curves. `panel.csv` stores the plotted values. `outputs/dqn43_study/` contains `initial.csv` and `final.csv` with total and approach rows, `means.csv` and `differences.csv`. Generated outputs stay local.

## Measured training run

Python 3.13.2, SUMO/TraCI 1.29.0, Gymnasium 1.4.0, NumPy 2.5.5 and PyTorch 2.11.0+cu128 on the Intel laptop CPU with 16 GiB RAM. All 123,909 parameters stayed on CPU. Training started from fresh weights. The recorded source base was b9e8d69 with the Phase 4.3 working tree.

| Measure | Result |
| --- | ---: |
| Valid transitions / updates / target copies | 50,000 / 12,001 / 12 |
| Completed / partial episodes | 315 / 4 |
| Simulated training time | 285,455 s (79.29 h) |
| Active runtime including validation | 1,038.64 s (17 min 19 s) |
| Initial model through final summary including interruption | about 18 min 52 s |
| Monitoring cost including best exports | 198.93 s |
| Latest checkpoint writes, summed CSV | 0.48 s |
| Transitions/s and updates/s including validation | 48.14 / 11.55 |
| Transitions/s and updates/s excluding validation | 59.54 / 14.29 |
| Time-weighted machine CPU / peak sampled process-tree RSS | 16.0% / 930.2 MiB |
| Worker failures / discarded transitions | 1 / 0 |

Active runtime starts after learner construction, includes worker startup, recovery and final shutdown, and excludes downtime. The recovery checkpoint stores elapsed time immediately before serialization. The summed write log includes the failure checkpoint itself. Machine CPU includes other programs, including overlapping tests and a sequential reference regression. RSS sums the trainer and its children at 100-step intervals, so shared pages can count twice and transient peaks can be missed. Throughput increased as more HOLD actions advanced just one simulated second. Short benchmark rates do not predict simulated hours per second.

| Profile | Completed | Transitions | Forced | Simulated h |
| --- | ---: | ---: | ---: | ---: |
| Low | 31 | 7223 | 2928 | 7.95 |
| Balanced | 32 | 4923 | 455 | 8.00 |
| Heavy | 31 | 4566 | 420 | 7.85 |
| Directional imbalance | 31 | 4972 | 487 | 7.94 |
| Morning rush | 31 | 4527 | 462 | 7.80 |
| Evening rush | 32 | 4965 | 521 | 8.00 |
| Sudden surge | 32 | 4807 | 483 | 8.00 |
| Near saturation | 32 | 4810 | 483 | 8.00 |
| Mixed traffic | 32 | 4775 | 458 | 8.00 |
| U-turn heavy | 31 | 4432 | 457 | 7.75 |

Transitions and hours include partial episodes. Forced samples account for 7,154 of 50,000 (14.31%), including reset locks. Low contributed 40.9% of all forced rows. Episode balancing alone does not equalize replay occupancy. The first and last 5,000 exploratory steps chose HOLD at 41.38% and 96.55% of free states. In the first and last 30 complete episodes, mean return changed from -371.09 to -320.72, delay from 74.33 to 64.49 s and crossings from 306.33 to 330.50. Those windows contain different demand and exploration rates.

Across complete and partial training episodes, the supervisor logged 302 fairness and 10 safety overrides. Mandatory endings accounted for 1,972 of 13,050 completed greens. No detected collisions, teleports, unaccounted vehicles, uncleared handovers or service deadline violations occurred. All 55 monitoring runs also passed those checks.

### Greedy learning curve

Equal profile means except pooled free HOLD and mandatory ending shares. Wait columns average the per-run statistics. The controller had no exploration. The five profiles span 1.25 simulated hours at each checkpoint.

| Step | Delay s | Crossed | Fairness/h | Free HOLD % | Mandatory % | Green s | Transition s | Max wait s | P95 s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 103.40 | 338.8 | 4.0 | 92.79 | 60.54 | 15.45 | 331.6 | 442.4 | 319.24 |
| 5000 | 68.62 | 401.2 | 55.2 | 99.62 | 100 | 20.45 | 272.9 | 246.6 | 175.13 |
| 10000 | 66.81 | 403.2 | 71.2 | 99.68 | 100 | 20.58 | 271.8 | 218.2 | 165.11 |
| **15000** | **66.17** | 402.8 | 59.2 | 99.62 | 100 | 20.59 | 271.8 | 221.1 | 162.72 |
| 20000 | 66.81 | 403.2 | 71.2 | 99.68 | 100 | 20.58 | 271.8 | 218.2 | 165.11 |
| 25000 | 66.42 | 403.4 | 58.4 | 99.68 | 100 | 20.59 | 271.8 | 217.6 | 163.32 |
| 30000 | 66.17 | 402.8 | 59.2 | 99.62 | 100 | 20.59 | 271.8 | 221.1 | 162.72 |
| 35000 | 66.67 | 402.8 | 58.4 | 99.68 | 100 | 20.59 | 271.8 | 217.4 | 162.81 |
| 40000 | 66.17 | 402.8 | 59.2 | 99.62 | 100 | 20.59 | 271.8 | 221.1 | 162.72 |
| 45000 | 66.17 | 402.8 | 59.2 | 99.62 | 100 | 20.59 | 271.8 | 221.1 | 162.72 |
| 50000 | 68.30 | 401.4 | 59.2 | 99.56 | 100 | 20.46 | 272.9 | 242.5 | 172.12 |

First versus last 100 gradient updates gave mean loss 2.286 vs 0.459, predicted Q -2.409 vs -6.885, target -4.209 vs -7.058 and pre-clip norm 1.954 vs 3.839. Peak norm was 15.99 with 40 updates above 10. The finite predictions tracked changing targets with no observed numerical divergence. The policy nevertheless collapsed toward HOLD. Every monitored green ending after initialization was mandatory. Step 15,000 held on 1,575 of 1,581 genuine choices and the final model on 1,567 of 1,574.

Delay plateaued by 10,000 steps. The first minimum recurred at 30,000, 40,000 and 45,000. The final deterioration on seed 20000 came from directional imbalance alone (47.10 to 57.75 s, 311 to 304 crossings). Four other panel delays stayed identical. That is a specific regression with little evidence for broad catastrophic forgetting.

### Replay audit

The saved replay covers all 50,000 legal requests from 319 unique training seeds. Current and successor action masks and vectors agree at every consecutive step of each worker's episode, including across recovery. Requested and immediate executed actions matched throughout. Of 315 horizon cutoffs, 269 were locked and received no continuation. The other 46 bootstrapped. On this final buffer the expected forced share under scenario-balanced sampling is 12.95%, versus 14.31% under uniform row sampling.

There were 312 supervisor overrides across 246 affected transitions. A transition can contain several intermediate events. Replaying evening rush seed 13634 reproduced two service interventions at 193.5 s and 212.5 s inside the 39 s transition logged at step 9903. Its single intervention flag is correct. Use engine event counts for intervention rates. The supervisor made 310 overrides off grid and two outside eligible opportunities on the grid. These counts differ from mandatory green endings because some forced changes already agree with the masked request.

## Matched controller results

[Full comparison for all 13 profiles](dqn_phase43_results.md) includes 15 metrics and expandable tables of signed absolute and percentage differences against fixed time, saturation and the strongest conventional controller per profile. The report command writes a fresh copy as `outputs/dqn43_study/results.md`. The parent generated one route XML per profile and validation seed. Each of the 39 distinct SHA-256 hashes matched across all seven arms. The 273 runs produced 1,365 total and approach rows. We used the existing [traffic metrics](metrics.md) and [congestion definitions](saturation_research.md) through the same benchmark trace. Identical input schedules allow different insertion outcomes. The delay denominator includes all scheduled vehicles. P95 and maximum wait use the cumulative stopped time of inserted vehicles.

The table below averages the ten training profiles equally over the three validation seeds, excluding shift diagnostics. Crossings, pending counts and missed opportunities are per 900 s. Mandatory endings include supervisor changes that agree with a request. The native program has no supervisor.

| Controller | Delay s | Crossings | P95 s | Max wait s | Pending | Missed | Worst direction s | Fairness/h | Mandatory endings |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 — Fixed Timer | 57.47 | 332.43 | 149.14 | 209.70 | 8.90 | 150.20 | 71.49 | n/a | n/a |
| V2 — Smart Cyclic | 56.62 | 331.17 | 151.59 | 213.37 | 9.63 | 163.20 | 70.11 | 77.87 | 596/947 |
| V3 — Traffic Responsive | 48.06 | 338.30 | 119.90 | 160.37 | 8.50 | 146.73 | 58.39 | 61.33 | 473/1017 |
| V4 — Adaptive Priority | 46.53 | 335.90 | 118.59 | 166.45 | 10.73 | 186.07 | 56.42 | 2.53 | 30/1095 |
| V5 — Congestion Aware | **43.93** | **340.77** | **112.17** | **159.93** | **8.17** | **139.00** | **54.08** | 2.80 | 208/1060 |
| AI V1 — DQN (best) | 58.59 | 331.67 | 150.01 | 221.08 | 8.63 | 179.23 | 73.85 | 46.00 | 883/883 |
| AI V1 — DQN (final) | 58.65 | 331.80 | 151.68 | 224.62 | 8.70 | 179.50 | 73.94 | 40.67 | 859/893 |

The selected model added 1.13 s (+1.96%) relative to V1 — Fixed Timer and 14.67 s (+33.39%) relative to saturation. Final added 1.19 s (+2.07%) and 14.73 s (+33.53%). Neither beat the strongest conventional reference on any training profile. Selected improved over fixed time only for directional imbalance and sudden surge. Its near-saturation delay rose to 54.90 s versus 45.26 s for saturation. Under heavy demand, saturation also achieved the lowest delay.

The selected model held at 9,833/9,870 free decisions. Its 345 fairness and 11 safety overrides all occurred between proposal opportunities. It accepted the only legal destination at 490 endings. In the remaining 37 mandatory changes it had a destination choice. It never voluntarily ended a green. Final logged 305 fairness and two safety overrides, with 34 voluntary changes. The lower override rate of the selected model compared with cyclic or actuated control does not imply greater autonomy.

Single and reversal effectively removed sustained competition. All supervised arms tied on delay. Isolated arrivals exposed a weakness, with 15.65 s for selected versus 3.46 s for actuated control. Including shifts, selected logged 345 fairness and 51 safety overrides, final 305 and 41. No collisions, teleports, missing vehicles or uncleared handovers occurred in the 273 runs. All supervised arms stayed within the 90 s service target with zero deadline violations. Native's 93 s scheduled red produced 698 observed breaches over 39 runs. Native has no service interlock. These are observed threshold crossings under the reference schedule.

### Interpretation and next experiment

The selected and final exports reproduced monitoring measurements on seed 20000. Full restoration and the latest and final inference exports produced exactly equal Q-values on 500 replay observations. Across seeds 20001 and 20002 on the same five profiles the selected and final delays were 72.82 and 72.75 s. The ranking reversed narrowly. Different schedules can change difficulty, and the selection seed was reused 11 times. The evidence is insufficient to attribute the gap to overfitting. One initialization and three validation seeds cannot establish statistical superiority. Phase 5 data remain untouched.

The [Phase 4.4.1 follow-up](double_dqn_phase441.md) implements the following recommendation from Phase 4.3. Retain the conventional controllers. In a separately authorized Double DQN study, compare online masked action selection with target-network valuation against this standard DQN baseline. Keep reward, valid-transition budget, timing, supervision and matched seeds fixed. Log the gap between HOLD and the strongest legal switch on free decisions, separate forced and free TD errors and stratify by time to the next deadline. Check performance over independent learner seeds before drawing conclusions. Double DQN may address maximization bias. It does not directly address the incentive to delegate scheduling. Investigate replay weighting or reward changes separately, after isolating the algorithm effect.

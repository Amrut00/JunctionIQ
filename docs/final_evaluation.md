# Phase 5 · independent controller evaluation

## Frozen protocol before first simulation

Use implementation 692098f3ad7de7c636ec9492fc98f9c6171c569e without changes. Freeze [controller factories and defaults](../junctioniq/controllers/registry.py), [AI adapter](../junctioniq/api/qualified.py), physics, detector and safety code at that revision. No retraining, selection or tuning.

| Controller | Frozen configuration |
|---|---|
| V1 — Fixed Timer | native SUMO 20/3/6 s cycle |
| V2 — Smart Cyclic | cyclic, skip empty after 20 s, 5 s callbacks |
| V3 — Traffic Responsive | actuated, 3 s gap, 5 s callbacks |
| V4 — Adaptive Priority | adaptive, default AdaptiveConfig, 5 s callbacks |
| V5 — Congestion Aware | saturation, same config, 1 s callbacks |
| AI V3.1-B — Expert Guided | expert_guided, deployed Independent B-123, hierarchical 95 features, eligible 1 s reviews on CPU |

Adaptive weights for pressure, urgency, forecast, bias, productivity and saturation are 0.55, 0.35, 0.10, 0.25, 0.25 and 0.15. Horizon 10 s, recovery 2 cycles. Supervised arms retain 10 s minimum, 45 s competing cap, 3 s yellow, verified ≥6 s clearance and 90 s service target. Use only `outputs/imitation445/B-123/best.pt`, SHA-256 `b01402a2c1fc8de274ccf68f94a610b2298bbdea8b6fd70ecd91877e1469412a`.

Use [profile definitions](../junctioniq/simulation/actuated.py) and unchanged presets on extended SUMO 1.29.0 with matching TraCI and sumolib. Static pre-generated demand, 900 s at 0.5 s, no warm-up or drain. Primary profiles are low, balanced, heavy, directional_imbalance, morning_rush, evening_rush, sudden_surge, near_saturation, mixed_traffic and uturn_heavy. Separately run single (north only), isolated (sparse west calls) and reversal (north then south). Use all integer seeds 513701–513720 inclusive on each. This allocation lies outside development 42/123, training 10000–19999 including demonstrations and aggregation, and validation 20000–20999 including qualification. No prior matches in project references or archived CSV, JSON, JSONL including audit and qualification. Only recorded use can be checked.

Generate 260 route XML inputs before running. Verify SHA-256 across all six arms and against regeneration. Require all 1200 primary and 360 diagnostic episodes. Keep per-case atomic outputs. Record failures and resume identical inputs only. Flag safety violations and accounting discrepancies without deleting unfavorable runs.

## Frozen estimands

Use [Trace](../benchmarks/actuated.py) totals and approach rows. Rank by lowest mean inclusive delay per due vehicle (cumulative stopped seconds plus insertion delay and pending age divided by due count). Average episodes equally within profile then ten profiles equally. Keep diagnostic profiles separate. Undefined measures are absent and excluded only from their own means. Report SD across 20 seed-level profile averages (sample SD). Primary contrasts are reference minus AI delay against V1 and V5, positive favoring AI. Percent savings divide by the reference mean. Resample 20 whole matched seed clusters with replacement 10,000 times (NumPy default_rng 5), preserving all profiles and arms. Take percentile 2.5 and 97.5 endpoints for paired savings and ratio of means. Intervals are marginal, without multiplicity adjustment. Count wins, ties and losses by unrounded delay at profile and individual case level (tie within 1e-9 s). Other comparisons are descriptive. Report all primary regressions.

Report crossings/hour, cumulative stopped wait mean, median, P95 and maximum among inserted vehicles and counts strictly over 120/180/300 s. Plot pooled vehicle bins ≤30, (30,60], (60,120], (120,180], (180,300], >300 s. Longest uninterrupted stop is separate. Report peak simultaneous queue, largest approach peak, pending, unfinished due including pending, pending vehicle-seconds, missed greens, worst nonempty directional delay, green utilization, yellow plus clearance, fairness overrides and neural call latency (masked forward through selection, excluding sensors, safety and simulator). Episode extrema and percentiles are averaged, with pooled bins and call timings explicitly separate. Audit clocks, schedule, directional sums, collisions, teleports, uncleared releases, supervisor faults, fallbacks, avoidable deadlines and unaccounted demand. Native has no supervisor. Count safety interventions separately from violations.

## Results

[Measured tables including all approach means](final_tables.md) · [Primary AI regressions by seed](final_regressions.csv) · [Dashboard data](final_summary.json). The protocol above was committed in 2753821 before running any cases.

| Rank | Controller | Delay s | SD s | veh/h | P95 wait s | Peak queue | Lowest delay cases including ties |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | AI V3.1-B | 44.071 | 4.304 | 1336.32 | 114.677 | 49.565 | 138 |
| 2 | V5 | 46.260 | 4.470 | 1331.96 | 119.582 | 50.400 | 36 |
| 3 | V4 | 48.771 | 4.746 | 1311.30 | 124.975 | 52.380 | 16 |
| 4 | V3 | 49.337 | 4.170 | 1326.10 | 125.049 | 52.945 | 11 |
| 5 | V2 | 58.290 | 4.733 | 1301.76 | 154.139 | 58.230 | 1 |
| 6 | V1 | 59.919 | 4.145 | 1294.52 | 158.556 | 58.100 | 14 |

| AI savings | Seconds [paired 95% CI] | Percent [paired 95% CI] | Profile W/T/L | Case W/T/L |
|---|---|---|---|---|
| vs V1 | 15.849 [15.021, 16.686] | 26.45 [24.90, 27.89] | 10/0/0 | 182/0/18 |
| vs V5 | 2.189 [1.779, 2.601] | 4.73 [3.87, 5.58] | 10/0/0 | 148/1/51 |

AI led each primary profile on mean delay. Its largest mean gain over V1 came under directional imbalance (50.465 s), and over V5 under balanced demand (3.463 s). Individual winners varied. V1 led seven heavy cases, V2 one U-turn case, V3 and V4 most often led under imbalance (five and six), and V5 most often led under imbalance and sudden surge (six each). Fifteen cases had joint winners. V3 had the fewest missed greens on average, V4 the shortest average maximum continuous stop, and V1 the least transition time.

AI lost to V1 only under heavy, near-saturation and U-turn demand. Its largest loss was 7.045 s under U-turn demand on seed 513702. It lost to V5 in at least one case in every profile, most sharply by 7.581 s in sudden surge on 513716. Heavy traffic still averaged 112.919 s delay for AI. Diagnostics showed a five-way supervised tie at 0.427 s under single-direction demand. AI averaged 3.149 s isolated and 0.687 s reversal. They do not affect rank.

### Safety and tradeoffs

The 1,560 runs had zero collisions, teleports, accounting errors, supervisor faults, fallbacks or avoidable service breaches. One **V1 Heavy, seed 513709** release failed the independent geometric clearance check. Replay matched all deterministic trace metrics. At the preceding all-red sample north_00054 had advanced 9.836 m onto west_out_2 with length 10 m. Its rear was about 0.164 m short of clearing at the boundary before the new green sample at 261.5 s. Native timing has no clearance supervisor. The case remains in the averages.

All supervised controllers stayed within 90 s of observed demand red and had zero uncleared releases. The AI incurred 127 fairness interventions and 115 safety overrides across all profiles, including 127 and six respectively on primary traffic. Intervention counts describe enforced actions. Individual vehicles can still miss greens. AI averaged 164.99 missed opportunities versus V5's 158.51, 341.85 versus 319.86 transition seconds and 0.635 versus 0.560 fairness interventions per primary episode. Worst-direction delay averaged 53.642 versus 56.536 s. AI's longest cumulative wait averaged 163.085 s and longest continuous stop 82.507 s. Across primary episodes 777 inserted vehicles accumulated more than 300 stopped seconds.

CPU inference averaged 465.054 µs (P95 666.3 µs) over 37,353 primary calls. Timings reflect concurrent local execution. Only the neural arm has inference latency. Red beyond target counts demand-bearing red excursions. Peak queue is simultaneous across lanes, whereas the largest approach peak takes the maximum of separate approach peaks. Unfinished includes due vehicles still active or pending. Pending vehicle-seconds include delay before successful insertion. Missed greens include zone and upstream misses. Utilization is the share of allocated green outside the unused-green counter. See [metric definitions](metrics.md).

### Reproduction and limits

Use the project environment with Python 3.13.2, NumPy 2.5.5, PyTorch 2.11.0 (CPU execution), SUMO/TraCI/sumolib 1.29.0 and [privately restored B-123](dashboard.md#restore-the-qualified-model). From the repository root run the following. A clone can display Benchmarks without rerunning or installing Torch.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m benchmarks.final
& $py -m benchmarks.final_report
& $py -c "from benchmarks.final_report import replay_flag; replay_flag()"
```

The first command uses six conventional workers and two AI workers with serialized simulator startup. Use the same command to resume after inspecting errors. Preserve previous outputs separately for a fresh run. The report regenerates all demand, checks 7,800 total and approach rows, and requires exactly 1,560 distinct cases. Ordered demand digest `7dd023fd1fc8490b80dc1e720ea2bc7e99d7116d46e5aa9038c25e432eea3dd5`. Raw files and timing logs stay in outputs/final5. The compact JSON indexes each arm's rows by sides and metrics, audit totals by flags, and latency by call count, mean and P95 in microseconds. Rebuilding from the same raw files reproduced all published file hashes.

The first pass ran 1,560 simulations in 1,146.44 s. A result check rejected 27 AI diagnostics because it required a neural call. Single legal actions bypass inference. With that requirement removed, the same inputs recovered all 20 single and seven reversal cases in 48.45 s. Each had zero calls. No inputs, decisions, safety logic or thresholds changed. Active panel runtime was 1,194.89 s for 1,587 executions including retries. One additional clearance replay took 7.18 s outside the panel.

The primary intervals support lower average delay for frozen B-123 on these simulated profiles. They describe demand variability across 20 seeds at one junction, with one model initialization and a finite horizon. They do not establish performance at other sites, for other learners or with real sensors. No individual profile significance claims are made. The disclosed seeds are now spent for independent evaluation.

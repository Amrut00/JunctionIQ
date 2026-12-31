# Phase 4.4.1 · AI V2 — Double DQN

**Double DQN reduced supervisor dependence slightly, mostly in low traffic.** The selected network averaged 59.06 s delay, 1.23 s better than legal-HOLD but 0.47 s worse than selected AI V1 — DQN. V5 — Congestion Aware retained Best Overall at 43.93 s. Keep the AI models offline.

## Question and decision rule

Does separating legal next-action selection from valuation reduce reliance on the supervisor? Judge the policy by delay and service, with HOLD as a diagnostic. The [full tables](double_dqn_phase441_results.md) split results by profile, seed, approach and checkpoint. The [catalog](../README.md#controller-catalog) preserves historical IDs. Version numbers indicate development order within each family. Both AI models are experimental and offline only.

For each policy, average inclusive delay per due vehicle across three validation seeds within each of ten primary profiles, then average profiles equally. Lower wins **Best Overall** among the five conventional versions and the two selected AI checkpoints. Legal-HOLD and final exports are diagnostic references. Crossings, fairness and safety are reported separately. The three distribution shifts never influence the badge. The [catalog](../junctioniq/common/catalog.py) stores published means so the dashboard needs neither local model files nor a training dependency. The report checks the displayed values against the matched matrix.

## Update and controls

[AI V1 — DQN](dqn_phase43.md) keeps its original target. For bootstrap flag b, elapsed simulated seconds d and legal successor actions L, its target is r + b × 0.995^d × max over L of Q_target(s′, a). AI V2 — Double DQN computes

```text
a* = argmax over a in L of Q_online(s′, a)
y  = r + 0.995^d × Q_target(s′, a*)    if b = 1
y  = r                                 if b = 0
```

The [learner](../training/agent.py) masks before selection, evaluates only the chosen column and computes targets without gradients. The loss uses the requested action. A single legal option is valid. An empty bootstrap mask is an error. Termination and locked horizon cutoffs skip maximization. A time limit at a real decision uses the final pre-reset state. Discarded responses never enter replay. The [environment](rl_environment.md) integrates the initial lock and subsequent intergreens. Only the existing safety engine authorizes movement, checks clearance and reserves service.

The [configuration](../training/phase441.json) matched the archived Phase 4.3 configuration after expanding defaults, apart from `algorithm`. All initial online tensors matched the saved initialization exactly. No trained parameters were imported. CPU, four independent collectors, one learner thread, initialization seed 42, shuffled blocks of ten scenarios, disjoint worker permutations of seeds 10000–19999. No Phase 5 seeds. Different policy trajectories change episode lengths and thus the realized demand sequence. Phase 4.3 recovered after a port conflict. Diagnostic work and concurrent evaluation affect wall time.

Both use 95 features, five masked actions, hidden widths 256/256/128, Adam at 0.0003, Huber loss, norm clip 10, scenario-balanced replay capacity 100000, warmup 2000, batches of 128 every four transitions, target copy every 1000 updates. Epsilon decreases linearly from 1 to 0.05 through step 40000 and stays there. Reward is minus incremental stopped plus insertion delay, including pending age, divided by 100. The interval sum is undiscounted. No reward, detector, supervisor or replay weighting changes.

Windows, Python 3.13.2, SUMO/TraCI/sumolib 1.29.0, Gymnasium 1.4.0, NumPy 2.5.5 and Torch 2.11.0+cu128 on CPU. Source base e93a220 with the Phase 4.4.1 working tree. Each episode lasts 900 s at 0.5 s per tick with no warm-up or drain. All use the extended junction and [existing profile generator](../junctioniq/simulation/actuated.py). Initialization and every 5000 transitions use seed 20000 on balanced, heavy, near saturation, directional imbalance and U-turn heavy. Select the first strict minimum of equal-profile mean delay. This criterion never uses HOLD frequency.

## Matched evaluation

Use the same route XML bytes across ten arms per profile and seed (20000, 20001, 20002). Regenerate each input and verify SHA-256 against the archive. Compare the original seven arms field by field excluding timings and presentation metadata. Ten primary profiles include low, balanced, heavy, directional imbalance, morning and evening rush, sudden surge, near saturation, mixed traffic and U-turn heavy. Single, isolated and reversal are shift diagnostics.

Legal-HOLD chooses index zero if available, otherwise the first permitted destination in north, east, south, west order. The older unconditional HOLD probe can submit masked requests and is excluded. Agreement evaluates this rule on each network's own observed masks. Sequence agreement compares the entire ordered series of transition times, stages and destinations against an independent legal-HOLD episode. Count completed greens only. Supervisor endings include mandatory requests that already agree with the engine. Override counts measure actual redirections, including those between proposal epochs. A multiple-action decision can offer several mandatory destinations. Optional HOLD counts only states with HOLD and at least one legal switch. Forced share uses single-option eligible proposals and excludes reset. Replay also contains the initial forced interval.

[Decision logs](../benchmarks/phase441.py) record current direction, elapsed green, all queues, mean and maximum waits, ten-second discharges, idle duration, saturation, nearest competing deadline, service slack, time to next decision or cutoff, interventions, selected action and voluntary switch. Service slack is the negative of the smallest attainable maximum lateness across service orders. Urgent means at most 5 s slack. Q columns use the greedy online network and legal alternatives only. HOLD advantage equals HOLD Q minus the best switch Q. Paired training diagnostics compare the two bootstrap formulas using the same pre-update networks, masks and sampled rows. Target disagreement alone cannot establish true overestimation.

## Matched deviations

[Eight paired cases](../benchmarks/phase441_branches.py) use seed 20001. For each selected model take one greedy HOLD with a legal alternative between 120 and 720 s per profile. Minimize absolute distance to prespecified service slack of 50, 25, 5 and 1 s for low, balanced, heavy and near saturation respectively. Break ties by earliest time. Each pair starts from time zero. Verify demand, the prefix of encoded observations, masks and greedy actions, pre-decision accounting and the original final delay. One branch requests the highest-Q legal switch instead of HOLD once. Both then follow the same greedy network.

Operational delay is the increase in inclusive vehicle-seconds over the following 30, 60, 120 s and remainder. Crossings and overrides are increments, pending is the endpoint count and worst wait is the largest approach mean cumulative stopped time at that endpoint. Discounted return sums interval rewards weighted from the branch point to each interval start, with no residual value after 900 s. A second diagnostic discounts each half-second cost individually. Neither is a direct observation of the infinite-horizon optimal value.

## Findings

The only training run completed 50,000 valid transitions, 12,001 updates and 12 target copies in 1,340.37 active seconds (22 min 20.37 s), including 258.18 s of validation. It covered 288,934 simulated seconds, 320 complete and four partial episodes, with no failed or discarded batches. Initialization reproduced 103.40 s. The earliest minimum was **45,000 transitions at 64.51 s** on the monitoring panel. The final checkpoint scored 65.01 s. Checkpoint, replay continuity, inference equivalence and initial weight audits passed.

All 39 demand hashes matched across 390 runs and 1,950 total and directional rows. All 273 previously evaluated cases reproduced the archived measurements excluding timings. No collisions, teleports, uncleared releases or unaccounted vehicles occurred. No supervised case breached a service deadline. The native schedule has no supervisor and averaged 20.83 observed target excursions per primary run.

The final AI V2 export averaged 58.12 s across primary cases, ahead of the selected export. It stays a diagnostic comparison because reselection on the full validation matrix would change the protocol. Selected AI V2 improved over AI V1 on low demand (32.98 vs 36.36 s) and directional imbalance (58.43 vs 60.46 s), tied on heavy and near saturation and regressed on morning rush, evening rush and sudden surge by 3.36, 3.49 and 4.27 s. Shift means were 5.32 s for selected AI V2, 5.45 s for selected AI V1 and 1.39 s for V5.

The selected AI V2 policy held on 9,692/9,769 multiple-action decisions. Of 890 completed greens, 853 were mandatory. The 37 voluntary endings occurred in low traffic (34), directional imbalance, morning rush and mixed traffic (one each). Selected AI V1 had zero voluntary endings in 883. AI V2 agreed with legal-HOLD on 10,517/10,580 identical observed masks but reproduced its entire signal sequence in only 10/30 episodes. AI V1 agreed on 10,633/10,660 masks with 8/30 identical sequences. Small differences in mandatory destination choices can persist across subsequent signals.

Compared with legal-HOLD, AI V2 reduced the south and west approach delays by 2.13 and 3.09 s respectively. North was almost unchanged and east increased by 0.99 s. Throughput improved by only 0.07 crossings per episode. The 292 fairness overrides (38.93/h) were fewer than AI V1's 345 (46.00/h) or legal-HOLD's 339 (45.20/h), and far above V5's 2.80/h.

## Traffic and supervision across 30 primary runs

| Controller | Delay (s) | Crossed | Pending | Worst wait (s) | Green (s) | Transition (s) | Fairness per hour |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 — Fixed Timer | 57.47 | 332.43 | 8.90 | 70.08 | 20.00 | 279.00 | — |
| V2 — Smart Cyclic | 56.62 | 331.17 | 9.63 | 68.47 | 19.48 | 281.23 | 77.87 |
| V3 — Traffic Responsive | 48.06 | 338.30 | 8.50 | 56.37 | 17.51 | 303.05 | 61.33 |
| V4 — Adaptive Priority | 46.53 | 335.90 | 10.73 | 54.34 | 15.65 | 326.83 | 2.53 |
| V5 — Congestion Aware | 43.93 | 340.77 | 8.17 | 52.59 | 16.49 | 316.57 | 2.80 |
| Legal-HOLD | 60.29 | 330.50 | 8.47 | 74.45 | 21.51 | 264.07 | 45.20 |
| AI V1 — DQN (best) | 58.59 | 331.67 | 8.63 | 71.99 | 21.61 | 263.70 | 46.00 |
| AI V1 — DQN (final) | 58.65 | 331.80 | 8.70 | 72.26 | 21.19 | 266.28 | 40.67 |
| AI V2 — Double DQN (best) | 59.06 | 330.57 | 8.70 | 73.08 | 21.20 | 265.58 | 38.93 |
| AI V2 — Double DQN (final) | 58.12 | 331.67 | 8.63 | 71.37 | 21.30 | 264.98 | 44.40 |

Each run contributes one value. Worst wait is the largest direction mean cumulative wait among inserted vehicles. Green is mean completed duration. Transition includes yellow and clearance. Fairness counts overrides per simulated hour. The following percentages pool events. Max shows maximum-green endings and actual overrides at the cap, summed over all 30 runs. Equal signals counts exact matches to legal-HOLD.

| Controller | HOLD % | Optional HOLD % | Forced % | Voluntary % | Supervised % | Max ends · overrides | Agreement % | Equal signals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V2 — Smart Cyclic | 82.38 | — | 5.15 | 37.06 | 62.94 | 0 · 0 | — | — |
| V3 — Traffic Responsive | 69.26 | — | 8.13 | 53.49 | 46.51 | 7 · 6 | — | — |
| V4 — Adaptive Priority | 46.50 | — | 4.81 | 97.26 | 2.74 | 9 · 7 | — | — |
| V5 — Congestion Aware | 88.16 | — | 7.70 | 80.38 | 19.62 | 9 · 7 | — | — |
| Legal-HOLD | 99.64 | 100.00 | 7.56 | 0.00 | 100.00 | 58 · 7 | 100.00 | 30 |
| AI V1 — DQN (best) | 99.63 | 100.00 | 7.41 | 0.00 | 100.00 | 63 · 11 | 99.75 | 8 |
| AI V1 — DQN (final) | 99.16 | 99.65 | 8.22 | 3.81 | 96.19 | 62 · 2 | 99.39 | 10 |
| AI V2 — Double DQN (best) | 99.21 | 99.62 | 7.67 | 4.16 | 95.84 | 61 · 3 | 99.40 | 10 |
| AI V2 — Double DQN (final) | 99.16 | 99.63 | 7.28 | 4.06 | 95.94 | 57 · 0 | 99.32 | 8 |

Signed delay changes are measured against the column reference. Negative values favor the row.

| Controller | Legal-HOLD | AI V1 — DQN (best) | V5 — Congestion Aware |
| --- | ---: | ---: | ---: |
| AI V1 — DQN (best) | -1.70 s (-2.82%) | — | +14.67 s (+33.39%) |
| AI V1 — DQN (final) | -1.64 s (-2.72%) | +0.06 s (+0.10%) | +14.73 s (+33.53%) |
| AI V2 — Double DQN (best) | -1.23 s (-2.04%) | +0.47 s (+0.80%) | +15.13 s (+34.45%) |
| AI V2 — Double DQN (final) | -2.17 s (-3.61%) | -0.48 s (-0.81%) | +14.19 s (+32.30%) |

## Greedy monitoring

| Transitions | AI V1 delay (s) | AI V2 delay (s) | AI V2 crossings | AI V2 HOLD % | AI V2 voluntary ends | AI V2 fairness per hour | AI V2 mean HOLD advantage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 103.40 | 103.40 | 338.8 | 92.79 | 73 | 4.0 | 0.19 |
| 5000 | 68.62 | 66.81 | 403.2 | 99.68 | 0 | 71.2 | 7.92 |
| 10000 | 66.81 | 66.98 | 402.4 | 99.62 | 1 | 80.0 | 7.81 |
| 15000 | 66.17 | 66.17 | 402.8 | 99.62 | 0 | 59.2 | 8.04 |
| 20000 | 66.81 | 68.30 | 401.4 | 99.56 | 0 | 59.2 | 7.87 |
| 25000 | 66.42 | 65.92 | 403.4 | 99.62 | 0 | 59.2 | 7.71 |
| 30000 | 66.17 | 68.30 | 401.4 | 99.56 | 0 | 59.2 | 7.52 |
| 35000 | 66.67 | 66.17 | 402.8 | 99.62 | 0 | 59.2 | 7.46 |
| 40000 | 66.17 | 65.01 | 403.4 | 99.56 | 1 | 51.2 | 6.87 |
| 45000 | 66.17 | 64.51 | 403.8 | 99.56 | 1 | 35.2 | 6.6 |
| 50000 | 68.30 | 65.01 | 403.4 | 99.56 | 1 | 51.2 | 6.84 |

## Decision values

| Selected policy | Service slack | Choices | Mean | P05 | P25 | Median | P75 | P95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AI V1 — DQN (best) | all | 9833 | 5.25 | 0.44 | 1.70 | 3.11 | 6.19 | 19.05 |
| AI V1 — DQN (best) | relaxed | 7468 | 4.71 | 0.38 | 1.35 | 2.87 | 5.62 | 15.77 |
| AI V1 — DQN (best) | urgent | 2365 | 6.95 | 1.25 | 2.71 | 4.11 | 7.75 | 24.11 |
| AI V2 — Double DQN (best) | all | 9729 | 4.46 | 0.21 | 0.99 | 2.20 | 4.84 | 17.45 |
| AI V2 — Double DQN (best) | relaxed | 7402 | 4.02 | 0.18 | 0.86 | 2.04 | 4.29 | 13.32 |
| AI V2 — Double DQN (best) | urgent | 2327 | 5.86 | 0.44 | 1.60 | 2.99 | 6.29 | 24.45 |

## Sampled updates

| Group | Quantity | n | Mean | P05 | Median | P95 | Mean absolute |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| hold | elapsed | 938850 | 1.2017 | 1.0000 | 1.0000 | 1.0000 | 1.2017 |
| hold | reward | 938850 | -0.3335 | -1.3650 | -0.1500 | -0.0000 | 0.3335 |
| hold | td | 938850 | -0.2369 | -0.3735 | 0.0126 | 0.3088 | 0.3784 |
| hold | target | 938850 | -2.9675 | -11.5005 | -1.2734 | -0.0649 | 2.9703 |
| switch | elapsed | 597278 | 18.8192 | 19.0000 | 19.0000 | 19.0000 | 18.8192 |
| switch | reward | 597278 | -7.8869 | -31.2350 | -4.1700 | -0.3750 | 7.8869 |
| switch | td | 597278 | -0.0602 | -2.6243 | 0.0094 | 1.9319 | 1.0788 |
| switch | target | 597278 | -9.9280 | -38.3758 | -5.3987 | -0.5499 | 9.9280 |
| forced | td | 223933 | -0.0494 | -0.4101 | 0.0007 | 0.3463 | 0.3019 |
| free | td | 1312195 | -0.1884 | -1.7276 | 0.0216 | 0.9159 | 0.7102 |
| bootstrap | gap | 1523848 | 0.0077 | 0.0000 | 0.0000 | 0.0000 | 0.0077 |
| disagree | gap | 63276 | 0.1845 | 0.0170 | 0.1582 | 0.4196 | 0.1845 |


TD is target minus predicted Q. Gap is the standard target minus the Double DQN target on an identical draw. Elapsed times are seconds. Percentiles describe individual observations, including repeated draws.

Median HOLD advantage fell from 3.11 to 2.20 reward units across the selected policies' own optional decisions. The profile medians fell from 0.69 to 0.34 in low demand, 2.16 to 1.40 in balanced demand, 20.46 to 18.74 in heavy demand, 3.95 to 2.57 in directional imbalance, 6.40 to 5.13 near saturation and 7.94 to 6.53 in U-turn heavy. Heavy traffic retained a broad positive tail (AI V2 P95 43.71). Even with at most 5 s service slack the AI V2 median remained positive at 2.99. These are different state distributions. A smaller gap did not reliably produce a switch.

## Replay, timing and paired targets

The final replay contains 37,051 HOLD (74.10%) and 12,949 SWITCH requests. Of 50,000 transitions, 6,653 were forced (13.31%), 43,347 free and 13,487 longer than one second (26.97%). The 320 complete episodes ended with 273 locked cutoffs and 47 eligible time-limit bootstraps. There were 21,590 random draws (43.18%) and 28,410 greedy draws. On multiple-option decisions, random draws chose HOLD 7,071/18,201 times (38.85%) and greedy draws 24,987/25,146 times (99.37%).

Replay HOLD averaged 1.224 s and −0.338 reward. SWITCH averaged 18.810 s and −7.381. Short switches include intervals cut off by the horizon. Replaying the first episode per worker (seeds 16316, 13909, 15678, 12999) reproduced all 374 stored states, masks, durations and raw rewards. Exact within-interval discounting changed the mean for 194 HOLDs from −0.10675 to −0.10661 and for 180 switches from −3.798 to −3.630. These early exploratory episodes are a limited sample.

Across 1,536,128 actual update draws, 938,850 were HOLD (61.12%), 597,278 SWITCH, 223,933 forced (14.58%) and 613,694 multi-second (39.95%). Scenario balancing and sampling throughout buffer growth make these proportions differ from final occupancy. Sampled SWITCH targets averaged −9.928 versus −2.967 for HOLD. Mean absolute TD error was 1.079 versus 0.378. The longer intervals accumulate substantially more immediate cost. This association combines duration, traffic conditions and the continuation value. It cannot isolate the effect of duration.

Of 1,523,848 bootstrapping draws, online and target networks selected different legal maximizers 63,276 times (4.15%). Holding weights and samples fixed, the standard maximum exceeded the Double DQN target by 0.00766 reward units on average, with median and P95 both zero. Among disagreements the median was 0.158 and P95 was 0.420. This comparison uses the AI V2 training trajectory. It measures the arithmetic effect of changing the target rule. Neither formula supplies a ground-truth value.

HOLD had lower remaining undiscounted delay in all eight pairs, but higher interval-discounted return in only five (two AI V1, three AI V2). Half-second discounting preserved those signs. In both near-saturation pairs, at 128 s with 1 s of service slack, HOLD added 11, 11 and 12 vehicle-seconds through 30, 60 and 120 s. It saved 74 vehicle-seconds by the horizon yet lost 0.074 discounted units. AI V2 had predicted a 3.165-unit advantage. In the heavy case both networks saved 9,371.5 vehicle-seconds by holding, with 25 extra crossings and one extra pending vehicle. The two low-demand choices occurred at different times. Three other cases used the same decision times across networks, so eight pairs are not eight independent traffic conditions. See [all window differences](double_dqn_phase441_results.md#matched-continuations).

## Limits and Phase 4.4.2 recommendation

One learner initialization, three validation seeds, repeated monitoring of one seed, partial observations and truncated returns limit inference. The branches deliberately select greedy HOLD decisions and cannot establish general causality. The 0.47 s difference between selected policies does not establish algorithm superiority. The results support substantial continued delegation under either target rule. A useful next controlled experiment would change only within-interval discounting, with matched seeds and timing. Prespecify delay, fairness and congestion-stratified voluntary switches. Replicate across learner seeds before drawing broader conclusions. No follow-up training was run.

## Local reproduction

Use the [project environment](dqn_training.md) with archived Phase 4.3 outputs. These are reproduction instructions for a fresh study. The completed run already consumed the authorized budget. The trainer rejects a nonempty destination. The remaining commands perform evaluation, auditing and reporting with no optimizer updates.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m training.parallel --workers 4 --config training/phase441.json --output outputs/ddqn_phase441
& $py -m benchmarks.phase441 --workers 4
& $py -m benchmarks.phase441_branches best
& $py -m benchmarks.phase441_branches double_best
& $py -m benchmarks.phase441_discount
& $py -m benchmarks.phase441_report
& $py -m benchmarks.phase441_diagnostics
& $py -m benchmarks.phase441_regression
```

All new artifacts stay under `outputs/ddqn_phase441/`. Use `--resume` with the parallel trainer only for an interrupted run with matching checkpoint, action and sample counts. Evaluation accepts `--arms` and `--resume` to skip completed cases. The report rejects stale checkpoint hashes. The archived standard files remain unchanged. The regression command separately checks 650 original development rows on seeds 42 and 123.

- `matrix.csv` retains all traffic measurements and directional rows. `summary.csv` includes every scenario and seed, with `differences.csv` giving signed policy minus reference differences and percentages against legal-HOLD, selected AI V1 and V5. Blank percentages have missing or zero denominators.
- `decisions.csv`, `advantages.csv` and `cases/` retain eligible choices, percentiles and signal sequences. `branches_*.csv` stores both continuations at each endpoint. Returns there cover the remainder of the episode.
- `samples.bin` stores actual update samples in [SAMPLE format](../training/diagnostics.py). `distributions.csv`, `exploration.csv`, `discount.csv` and `duration.csv` separate replay, sampling and timing. The diagnostic reads the policy's epsilon draw directly, so a random draw that matches greedy still counts as exploration.
- `learning.svg` overlays comparable training and validation curves. Loss, predicted Q and signed TD error use blocks of 100 updates. The last block may be shorter. Absolute TD error and monitoring HOLD advantage are available only for AI V2. `duration.svg` overlays duration frequencies and cumulative distributions. `waiting.svg` compares HOLD advantage and the worst approach mean cumulative wait on the monitoring panel at initialization, selected and final checkpoints. Intermediate Phase 4.3 exports lack direction-level wait. No missing checkpoints are interpolated as measurements.

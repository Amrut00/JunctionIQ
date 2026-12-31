# Phase 4.4.2 · AI V2.1 — Double DQN Exact

**Exact discounting did not resolve HOLD collapse.** The selected AI V2.1 checkpoint reduced mean delay by 0.21 s (0.35%) relative to selected AI V2, with identical throughput, more fairness interventions and fewer voluntary switches. V5 — Congestion Aware retains Best Overall. Both Double DQN versions remain offline.

The [Phase 4.4.3 demonstration audit](expert_demonstrations.md) separates scheduled waits from deliberate HOLDs. Use its measured review counts for dataset sizing.

## Research question

Does discounting the individual half-second costs inside a decision interval reduce the learned preference for HOLD and improve traffic outcomes? The comparison is against [AI V2 — Double DQN](double_dqn_phase441.md). Both versions choose among the same legal actions. The primary measure is inclusive delay per due vehicle. Assess crossings, directional outcomes, safety and fairness alongside delay. Switching more frequently has no value by itself.

## Return and accounting

Let C(t) be cumulative stopped time plus realized insertion delay plus the current age of vehicles pending insertion, in vehicle-seconds. Define the half-step reward r(t) = −[C(t + 0.5) − C(t)] / 100. When a waiting vehicle enters, its pending age transfers to realized delay. Both terms belong in the same balance. For an action taken at t with duration d seconds, use γ = 0.995 per second.

```text
AI V2     R = sum of r(t + j/2)                 for j = 0, ..., 2d − 1
AI V2.1   R = sum of γ^(j/2) × r(t + j/2)       for j = 0, ..., 2d − 1

If bootstrap is enabled
    a* = argmax over legal actions of Q_online(next_state, action)
    y  = R + γ^d × Q_target(next_state, a*)
Otherwise
    y  = R
```

The first increment has weight one. A one-second HOLD weights its two increments by 1 and √γ. A 19-second change has 38 increments through offset 18.5 s. The continuation starts at 19 s. For a split after b seconds, R(0,d) = R(0,b) + γ^b R(b,d), with the second interval measured relative to its start. The prefix and suffix cover disjoint ticks. The factor on the continuation never multiplies the first interval again.

The existing [environment](../junctioniq/environment/__init__.py) samples the [ledger](../junctioniq/environment/reward.py) on every 0.5 s tick, through the initial forced green, yellow, clearance, extensions and minimum green. Each [collector](../training/collect.py) passes `interval_gamma=cfg.gamma` when exact is enabled. Replay receives R. Episode summaries accumulate `undiscounted_reward`. The experiment log keeps both numbers for each request. The [learner](../training/agent.py) retains the requested-action loss, masked online selection and gradient-free target evaluation. Locked horizon cutoffs and true terminations have no continuation. A truncation at a real decision uses the pre-reset mask and state. Errors marked for discard do not enter replay.

[Tests](../tests/test_phase442.py) difference operational metric snapshots independently of the reward ledger. They cover γ = 1, a split at every half-second of a short trajectory, pending insertion, complete switches, a cutoff at 180.5 s, every collector and failure cases. Evaluation uses the undiscounted [traffic accounting](metrics.md). No shaping, extra reward, HOLD penalty, controller change or imitation update was applied.

## Controlled protocol

Only `exact` differs between the expanded [new configuration](../training/phase442.json) and [previous configuration](../training/phase441.json). Both use `algorithm=double_dqn`. The presentation key `double_dqn_exact` distinguishes the experiment without changing checkpoint identifiers or adding a live controller. Seed 42 regenerated the same initial network tensor by tensor. No trained weights were loaded for training.

| Setting | Value |
| --- | --- |
| Budget and workers | 50,000 valid transitions, four CPU collectors, one learner thread |
| Training demand | Ten-profile shuffled blocks, worker-specific permutations within 10000–19999 |
| Input and network | 95 features, 100 m detection, ReLU layers 256/256/128, five masked requests |
| Optimizer | Adam 0.0003, Huber loss, norm clip 10 |
| Replay | Capacity 100,000, scenario-balanced batches of 128, warmup 2,000 |
| Update schedule | Every four transitions, target copy every 1,000 updates |
| Exploration | Linear 1 to 0.05 through transition 40,000, then 0.05 |
| Episode | Extended junction, 900 simulated seconds, 0.5 s ticks, no traffic warm-up or drain |
| Signal constraints | Existing supervisor, 10 s minimum, competing cap 45 s, 3 s yellow, at least 6 s clearance, 90 s service target |
| Runtime | Windows, Python 3.13.2, SUMO/TraCI/sumolib 1.29.0, NumPy 2.5.5, Gymnasium 1.4.0, Torch 2.11.0+cu128 on CPU |
| Source | Working tree based on 3f88c8e |

At initialization and each 5,000 transitions, monitor balanced, heavy, near saturation, directional imbalance and U-turn heavy at seed 20000. Select the earliest strict minimum of mean delay, regardless of HOLD. Training profiles and seeds use the same generators, but once decisions differ, episode lengths and realized seed allocation can diverge.

The full comparison uses the [same extended demand profiles](../junctioniq/simulation/actuated.py) and validation seeds 20000, 20001 and 20002. Average seeds within each of the ten primary profiles and weight profiles equally. Single, isolated and reversal are separate shift diagnostics. Phase 5 seeds remain reserved. The **Best Overall** badge uses the lowest primary mean among the five conventional controllers and three selected AI versions. Legal-HOLD and final exports serve as references. Each network's legal-HOLD agreement uses its own observed masks, with deterministic north/east/south/west ties when HOLD is unavailable.

A genuine choice follows the Phase 4.3 definition of multiple legal actions. It can include mandatory destination choices. Optional HOLD requires both HOLD and a legal switch. Count voluntary and supervised terminations over completed greens. Mandatory endings include those where the request agrees with the supervisor. Fairness interventions count actual overrides per simulated hour. All behavioral percentages pool event counts.

## Training outcome

The single run completed 50,000 valid transitions, 12,001 updates and 12 target copies in **1,104.31 seconds** (18 min 24.31 s), including 203.11 s of panel evaluation. It covered 290,814 simulated seconds across 321 complete and four partial episodes. There were 6,775 forced transitions, 273 locked cutoffs, no failures and no discarded transitions. Wall time includes concurrent local checks, so it cannot isolate the computational cost of discounting.

Initialization reproduced all five monitoring rows and 103.40 s mean delay. The first minimum of **64.8773 s at 15,000 steps** recurred at 25,000. The selected panel had 1,594 HOLD requests in 1,600 multiple-action choices and zero voluntary endings. Final delay was 66.7939 s. AI V2 had selected 45,000 steps at 64.5098 s.

The audit matched the pre-update action history and raw replay costs through the 2,000-transition warmup, along with all 374 earlier independently replayed half-step returns. All 50,000 exact rewards matched replay to float32 precision. Each collector showed nonzero discount effects. Raw sums reconciled to the operational inclusive delay for every complete and partial episode.

Discounting reduced cost magnitude by **0.1254% for one-second HOLDs and 4.4763% for 19-second switches**. Longer actions still accumulated much greater immediate costs. In sampled replay, mean switch Q moved from −9.868 to −9.511 while mean HOLD Q moved from −2.731 to −2.639. Mean absolute TD error moved from 1.079 to 1.066 for switches and 0.378 to 0.360 for HOLD. Across bootstrapping samples the two networks disagreed about the best legal next action 4.41% of the time versus 4.15% previously. The mean paired target gap rose from 0.00766 to 0.00795 reward units. This measures the selection rule on each learner's own draws and does not establish true overestimation.

## Decision quality and safety

All 39 demand hashes matched. We reused 390 validated historical cases after checking the saved model hashes, regenerated XML and 1,950 total and approach rows against the prior matrix. The 78 new cases brought the study to 468 runs and 2,340 rows. No collisions, teleports, uncleared releases or unaccounted vehicles occurred. All supervised runs had zero service deadline breaches. The native schedule lacks a supervisor. Its observed target excursions appear separately in the full tables.

Selected AI V2.1 averaged **58.85 s**, compared with 59.06 s for AI V2, 60.29 s for legal-HOLD, 58.59 s for AI V1 and 43.93 s for V5. Relative to legal-HOLD this is a 1.44 s reduction (2.39%). Relative to V5 the excess is 14.93 s (33.98%). AI V2.1 and AI V2 each averaged 330.57 crossings. AI V2.1 reduced P95 wait by 3.25 s and worst-direction delay by 0.80 s. Fairness overrides increased from 292 to 339 over 7.5 simulated hours. Of 60 maximum-green endings, ten required active overrides.

The AI V2.1 selected network chose HOLD on 9,865/9,910 multiple-action decisions (99.55%) and 9,865/9,870 optional decisions (99.95%). It agreed with legal-HOLD on 10,609/10,646 masks. Just **5 of 885 completed greens** ended voluntarily, all in low traffic. The remaining 880 ended under supervision. AI V2 had 37 voluntary endings out of 890. The median optional HOLD advantage increased from 2.195 to 2.532 reward units for the selected checkpoints. The two versions visit different states and were selected at different steps.

Results varied by demand. Delay increased from 32.98 to 39.13 s in low traffic and fell from 56.77 to 52.94 s in morning rush. Heavy and near-saturation results were almost unchanged. Primary means for seeds 20000, 20001 and 20002 were 56.40, 59.68 and 60.49 s compared with AI V2's 57.10, 60.24 and 59.85 s. The two seeds outside monitoring averaged 60.08 s for AI V2.1 and 60.04 s for AI V2. Shift means were 5.45 versus 5.32 s. These small, mixed differences provide little evidence of a material overall improvement.

The final AI V2.1 checkpoint switched voluntarily 65 times (51 in low traffic) and held on 98.91% of multiple-action decisions. Yet delay rose to 59.28 s and fairness overrides to 47.20/h. The final checkpoint was retained for comparison. Selecting again on these results would violate the original rule.

## Primary comparison

The [full tables](ddqn_phase442_results.md) include the three shifts, all 39 matched schedules, directional results and HOLD advantage percentiles. Each row below averages 30 episodes. Delay includes pending insertion. Waiting times are cumulative stops among inserted vehicles. Worst delay is the highest direction mean per run. Transition time includes yellow and clearance.

| Controller | Delay (s) | Crossed | Throughput (veh per h) | Wait (s) | P95 (s) | Max (s) | Worst delay (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 — Fixed Timer | 57.47 | 332.43 | 1329.73 | 56.20 | 149.14 | 209.70 | 71.49 |
| V2 — Smart Cyclic | 56.62 | 331.17 | 1324.67 | 55.47 | 151.59 | 213.37 | 70.11 |
| V3 — Traffic Responsive | 48.06 | 338.30 | 1353.20 | 47.08 | 119.90 | 160.37 | 58.39 |
| V4 — Adaptive Priority | 46.53 | 335.90 | 1343.60 | 45.17 | 118.59 | 166.45 | 56.42 |
| V5 — Congestion Aware | 43.93 | 340.77 | 1363.07 | 42.88 | 112.17 | 159.93 | 54.07 |
| Legal-HOLD | 60.29 | 330.50 | 1322.00 | 59.22 | 154.09 | 230.03 | 76.31 |
| AI V1 — DQN (best) | 58.59 | 331.67 | 1326.67 | 57.47 | 150.01 | 221.08 | 73.85 |
| AI V1 — DQN (final) | 58.65 | 331.80 | 1327.20 | 57.63 | 151.68 | 224.62 | 73.94 |
| AI V2 — Double DQN (best) | 59.06 | 330.57 | 1322.27 | 58.03 | 153.10 | 224.60 | 74.79 |
| AI V2 — Double DQN (final) | 58.12 | 331.67 | 1326.67 | 57.00 | 149.41 | 220.32 | 73.22 |
| AI V2.1 — Double DQN Exact (best) | 58.85 | 330.57 | 1322.27 | 57.88 | 149.85 | 220.03 | 73.99 |
| AI V2.1 — Double DQN Exact (final) | 59.28 | 330.83 | 1323.33 | 58.27 | 154.78 | 224.95 | 75.24 |

| Controller | Pending (veh-s) | Missed greens | Transition (s) | HOLD % | Agreement % | Voluntary % | Supervised % | Fairness per h |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 — Fixed Timer | 1881.63 | 150.20 | 279.00 | — | — | — | — | — |
| V2 — Smart Cyclic | 1965.50 | 163.20 | 281.23 | 82.38 | — | 37.06 | 62.94 | 77.87 |
| V3 — Traffic Responsive | 1788.30 | 146.73 | 303.05 | 69.26 | — | 53.49 | 46.51 | 61.33 |
| V4 — Adaptive Priority | 2380.92 | 186.07 | 326.83 | 46.50 | — | 97.26 | 2.74 | 2.53 |
| V5 — Congestion Aware | 1754.60 | 139.00 | 316.57 | 88.16 | — | 80.38 | 19.62 | 2.80 |
| Legal-HOLD | 1814.18 | 181.40 | 264.07 | 99.64 | 100.00 | 0.00 | 100.00 | 45.20 |
| AI V1 — DQN (best) | 1823.60 | 179.23 | 263.70 | 99.63 | 99.75 | 0.00 | 100.00 | 46.00 |
| AI V1 — DQN (final) | 1794.40 | 179.50 | 266.28 | 99.16 | 99.39 | 3.81 | 96.19 | 40.67 |
| AI V2 — Double DQN (best) | 1797.87 | 180.10 | 265.58 | 99.21 | 99.40 | 4.16 | 95.84 | 38.93 |
| AI V2 — Double DQN (final) | 1823.25 | 176.80 | 264.98 | 99.16 | 99.32 | 4.06 | 95.94 | 44.40 |
| AI V2.1 — Double DQN Exact (best) | 1737.22 | 178.43 | 263.85 | 99.55 | 99.65 | 0.56 | 99.44 | 45.20 |
| AI V2.1 — Double DQN Exact (final) | 1788.17 | 182.23 | 268.35 | 98.91 | 99.18 | 7.23 | 92.77 | 47.20 |

## Learning curves

Panel scores use validation seed 20000. HOLD uses multiple-option choices. Voluntary percentages use completed greens. Advantage is mean HOLD Q minus the highest legal switch Q on optional decisions.

| Step | V2 delay (s) | V2.1 delay (s) | V2 HOLD % | V2.1 HOLD % | V2 voluntary % | V2.1 voluntary % | V2 advantage | V2.1 advantage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 103.40 | 103.40 | 92.79 | 92.79 | 39.46 | 39.46 | 0.19 | 0.19 |
| 5000 | 66.81 | 66.32 | 99.68 | 99.62 | 0.00 | 0.00 | 7.92 | 7.30 |
| 10000 | 66.98 | 66.81 | 99.62 | 99.68 | 0.66 | 0.00 | 7.81 | 7.24 |
| 15000 | 66.17 | 64.88 | 99.62 | 99.62 | 0.00 | 0.00 | 8.04 | 7.18 |
| 20000 | 68.30 | 65.92 | 99.56 | 99.62 | 0.00 | 0.00 | 7.87 | 7.26 |
| 25000 | 65.92 | 64.88 | 99.62 | 99.62 | 0.00 | 0.00 | 7.71 | 7.28 |
| 30000 | 68.30 | 65.50 | 99.56 | 99.62 | 0.00 | 0.66 | 7.52 | 7.04 |
| 35000 | 66.17 | 68.30 | 99.62 | 99.56 | 0.00 | 0.00 | 7.46 | 7.09 |
| 40000 | 65.01 | 66.79 | 99.56 | 99.62 | 0.67 | 0.65 | 6.87 | 7.36 |
| 45000 | 64.51 | 67.98 | 99.56 | 99.56 | 0.67 | 0.00 | 6.60 | 7.04 |
| 50000 | 65.01 | 66.79 | 99.56 | 99.62 | 0.67 | 0.65 | 6.84 | 7.06 |

## Discounting on the same transitions

These are paired measurements on the exact run. Cost reduction uses total magnitude within each group. The first two rows include forced intervals and horizon cutoffs. The duration-specific rows are overlapping subsets.

| Group | n | Mean duration (s) | Raw reward | Exact reward | Cost reduction % | Median change | P95 change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| hold | 36967 | 1.23516 | -0.34586 | -0.34315 | 0.78326 | 0.00019 | 0.00175 |
| switch | 13033 | 18.81025 | -7.54485 | -7.20932 | 4.44718 | 0.17178 | 1.30339 |
| hold_1s | 36395 | 1.00000 | -0.31147 | -0.31108 | 0.12541 | 0.00019 | 0.00148 |
| switch_19s | 12763 | 19.00000 | -7.56076 | -7.22232 | 4.47631 | 0.17421 | 1.31551 |
| over_19s | 245 | 24.47755 | -5.92571 | -5.57387 | 5.93756 | 0.18917 | 1.22071 |

## Replay sample distributions

Measurements use all 1,536,128 actual replay draws in each run. The two training trajectories diverge after learning begins. Group differences combine policy, traffic and sampling effects. Q is the pre-update prediction for the requested action, reconstructed as target minus signed TD error to float32 precision. TD is target minus prediction. Time is in seconds. Other entries are reward units.

| Version | Action | Quantity | Mean | P05 | Median | P95 | Mean absolute |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AI V2 — Double DQN | HOLD | reward | -0.3335 | -1.3650 | -0.1500 | -0.0000 | 0.3335 |
| AI V2 — Double DQN | HOLD | elapsed | 1.2017 | 1.0000 | 1.0000 | 1.0000 | 1.2017 |
| AI V2 — Double DQN | HOLD | q | -2.7306 | -10.2342 | -1.2778 | -0.0600 | 2.7332 |
| AI V2 — Double DQN | HOLD | td | -0.2369 | -0.3735 | 0.0126 | 0.3088 | 0.3784 |
| AI V2 — Double DQN | HOLD | target | -2.9675 | -11.5005 | -1.2734 | -0.0649 | 2.9703 |
| AI V2 — Double DQN | SWITCH | reward | -7.8869 | -31.2350 | -4.1700 | -0.3750 | 7.8869 |
| AI V2 — Double DQN | SWITCH | elapsed | 18.8192 | 19.0000 | 19.0000 | 19.0000 | 18.8192 |
| AI V2 — Double DQN | SWITCH | q | -9.8678 | -38.3459 | -5.4359 | -0.5922 | 9.8680 |
| AI V2 — Double DQN | SWITCH | td | -0.0602 | -2.6243 | 0.0094 | 1.9319 | 1.0788 |
| AI V2 — Double DQN | SWITCH | target | -9.9280 | -38.3758 | -5.3987 | -0.5499 | 9.9280 |
| AI V2.1 — Double DQN Exact | HOLD | reward | -0.3385 | -1.4132 | -0.1498 | 0.0000 | 0.3385 |
| AI V2.1 — Double DQN Exact | HOLD | elapsed | 1.2026 | 1.0000 | 1.0000 | 1.0000 | 1.2026 |
| AI V2.1 — Double DQN Exact | HOLD | q | -2.6386 | -9.9675 | -1.2006 | 0.0159 | 2.6449 |
| AI V2.1 — Double DQN Exact | HOLD | td | -0.2174 | -0.3811 | 0.0138 | 0.3041 | 0.3597 |
| AI V2.1 — Double DQN Exact | HOLD | target | -2.8560 | -11.1555 | -1.1920 | 0.0078 | 2.8617 |
| AI V2.1 — Double DQN Exact | SWITCH | reward | -7.6175 | -29.5176 | -3.9842 | -0.3242 | 7.6175 |
| AI V2.1 — Double DQN Exact | SWITCH | elapsed | 18.8135 | 19.0000 | 19.0000 | 19.0000 | 18.8135 |
| AI V2.1 — Double DQN Exact | SWITCH | q | -9.5107 | -35.9033 | -5.2462 | -0.4380 | 9.5113 |
| AI V2.1 — Double DQN Exact | SWITCH | td | -0.0952 | -2.6273 | 0.0110 | 1.8740 | 1.0662 |
| AI V2.1 — Double DQN Exact | SWITCH | target | -9.6060 | -36.8089 | -5.1925 | -0.3972 | 9.6062 |

## HOLD advantage by demand

The following quantiles pool optional decisions across the three seeds. Network trajectories can differ. Urgent decisions have at most 5 s service slack.

| Selected version | Profile | Slack | n | P05 | Median | P95 | HOLD % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AI V2 — Double DQN (best) | low | all | 1103 | 0.017 | 0.337 | 0.872 | 96.917 |
| AI V2 — Double DQN (best) | primary | all | 9729 | 0.205 | 2.195 | 17.446 | 99.620 |
| AI V2 — Double DQN (best) | primary | relaxed | 7402 | 0.180 | 2.044 | 13.321 | 99.568 |
| AI V2 — Double DQN (best) | primary | urgent | 2327 | 0.444 | 2.988 | 24.449 | 99.785 |
| AI V2.1 — Double DQN Exact (best) | low | all | 1219 | 0.087 | 0.483 | 0.989 | 99.590 |
| AI V2.1 — Double DQN Exact (best) | primary | all | 9870 | 0.277 | 2.532 | 17.637 | 99.949 |
| AI V2.1 — Double DQN Exact (best) | primary | relaxed | 7457 | 0.231 | 2.313 | 14.404 | 99.933 |
| AI V2.1 — Double DQN Exact (best) | primary | urgent | 2413 | 0.852 | 3.384 | 23.603 | 100.000 |
| AI V2 — Double DQN (best) | balanced | all | 996 | 0.309 | 1.403 | 2.851 | 100.000 |
| AI V2.1 — Double DQN Exact (best) | balanced | all | 997 | 0.329 | 1.734 | 2.971 | 100.000 |
| AI V2 — Double DQN (best) | heavy | all | 901 | 2.160 | 18.736 | 43.705 | 100.000 |
| AI V2.1 — Double DQN Exact (best) | heavy | all | 901 | 1.381 | 19.393 | 41.556 | 100.000 |
| AI V2 — Double DQN (best) | directional_imbalance | all | 1019 | 0.564 | 2.570 | 6.903 | 99.902 |
| AI V2.1 — Double DQN Exact (best) | directional_imbalance | all | 1018 | 0.576 | 2.967 | 7.960 | 100.000 |
| AI V2 — Double DQN (best) | near_saturation | all | 916 | 1.231 | 5.129 | 8.031 | 100.000 |
| AI V2.1 — Double DQN Exact (best) | near_saturation | all | 916 | 0.843 | 5.790 | 8.473 | 100.000 |
| AI V2 — Double DQN (best) | uturn_heavy | all | 910 | 0.969 | 6.533 | 11.876 | 100.000 |
| AI V2.1 — Double DQN Exact (best) | uturn_heavy | all | 910 | 0.678 | 7.043 | 13.562 | 100.000 |

## V5 expert feasibility

**Approximate supervised pretraining is feasible. Exact reproduction from one 95-feature observation is unsupported.** [V5](../junctioniq/controllers/saturation.py) and the [encoder](../junctioniq/environment/features.py) share lane counts and queues, waiting, approach demand, speeds, aggregate discharge, green age and service timing. They do not share all information.

- V5 remembers approach and lane load for 15 s, switches congestion mode with hysteresis and counts consecutive residual queues by lane. The encoder carries an aggregate residual and current lane queues. It cannot reconstruct which lane was persistently loaded.
- V5 consults lane discharge and saturation, productive and occupied-idle time, and [adaptive scoring](../junctioniq/controllers/adaptive.py) uses recent passage and entry information. The vector clips numerical values and omits several of these signals. Outside congestion, V5 defers reviews to a five-second grid. Green age alone does not identify that grid.
- Consequently two states that look alike to the network can require different labels. Before changing the observation contract, quantify conflicting labels and compare accuracy by mode, direction, load and service slack.

### Proposed collection protocol

1. Use future training-only demand, with disjoint episode groups for development. Keep the V5 instance alive through the episode. Track sensor history at 0.5 s cadence and preserve V5's one-second callbacks through locked intervals. At a real proposal boundary, capture the encoded state and the dry-run legal mask before submitting the expert request. Invoke the expert once per callback. Pass its proposal through the ordinary supervisor.
2. Record the proposed action separately from the executed action and the supervisor reason. For voluntary switch labels require HOLD to have been available, the proposed switch to be legal and the transition to be accepted voluntarily. Exclude reset locks, compulsory changes, masked proposals, fallback and missing observations from the main classification loss. Audit those groups separately. A later mandatory ending following an accepted HOLD does not change the earlier label.
3. Split by entire episode and demand seed before sampling. Balance profiles and voluntary action classes inside the training split. Limit highly correlated HOLD streaks and retain unbiased validation frequencies. Report per-direction switch recall, HOLD precision, calibration, closed-loop delay, crossings and interventions. A high majority-class accuracy alone is uninformative.
4. Restrict inputs to public pre-action features and mask. Keep scenario, seed, clock, route, identity, scheduled arrivals, pending ledger, future costs, hidden expert state and post-action outcomes out of the features. Use metadata only to group and audit samples. Any history extension should be derived causally from sensors and separately validated.

### Size and timing estimate

The existing `benchmarks.environment.drive` ran V5 sequentially on the ten primary development profiles at seed 42. Each used 900 s, no drain, and matched its archived demand hash and crossing count. Reset and stepping summed to 40.04 s during concurrent local work. Of 2,480 proposals, 2,227 allowed HOLD and a switch. Two of those proposals were masked, leaving 1,935 HOLD and 290 voluntary switch labels. Three requests were masked overall. These are aggregate counts only. No demonstration dataset was saved.

At that mix, 100,000 usable examples would require roughly 450 episodes, 30 minutes on one worker before storage overhead, and yield about 13,000 voluntary switches. A dense row with 95 float32 features, five mask bytes and one action byte uses 386 bytes, or 38.6 MB for 100,000 rows before audit metadata. A target of 100,000 switches alone would require roughly 3,450 episodes and 3.8 hours. These extrapolations use one development seed. Different demand, concurrency, serialization and filtering will change them.

## Limitations and recommended next phase

One initialization and three validation seeds cannot establish that a small delay difference generalizes. The panel reuses one of those seeds. The timing analysis pairs raw and discounted rewards on identical intervals, but the policy comparison includes changed state visitation and different selected checkpoints. Discounting an interval exactly does not eliminate the 900 s horizon approximation or change the supervisor's obligation to intervene.

Retain V5 as the strongest reference. A separately authorized next phase should first audit how often V5 requests conflict for similar encoded inputs and whether a sensor-derived history is needed. If label coverage is adequate, compare a supervised warm start against fresh initialization with the same downstream budget and multiple learner seeds. Prespecify delay, worst-direction delay, voluntary termination and fairness outcomes. No expert dataset, imitation model or additional training run was created here.

## Reproduction

The training line documents the single authorized run. Use a fresh destination only for a separately authorized reproduction. All remaining commands read checkpoints or run matched evaluations. Keep the earlier Phase 4.3 and 4.4.1 artifacts in place.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m training.parallel --workers 4 --config training/phase442.json --output outputs/ddqn_phase442
& $py -m benchmarks.phase442 --workers 4 --evaluate-only
& $py -m benchmarks.phase442 --report-only
& $py -m benchmarks.phase442_diagnostics
& $py -m pytest tests/test_phase442.py -q
```

Under `outputs/ddqn_phase442/`, the study writes `matrix.csv` (total and directional measurements), `summary.csv`, `differences.csv`, `decisions.csv` and `advantages.csv`. Signed differences use the row minus each reference. Zero denominators leave relative changes empty. The audit produces `timing.csv`, `paired_samples.csv`, `distributions.csv`, `exploration.csv`, `panel.csv` and `learning.svg`. The plot pairs monitoring observations and means over consecutive blocks of 100 optimizer updates, with a shorter final block. Inference exports, checkpoints, logs and plots remain local.

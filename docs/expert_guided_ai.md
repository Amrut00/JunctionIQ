# Phase 4.4.4 · AI V3 — Expert Guided

**Selected architecture C, offline only.** A masked hierarchical student sees 177 sensor-derived values. Its development delay averaged 43.65 s per due vehicle over both initializations. Both checkpoints remain experimental. Neither is the dashboard default or a live option. No reinforcement learning, reward tuning, additional demonstrations or dataset aggregation occurred.

[Full measurements](expert_guided_results.md) include both classification groups, confusion counts, per-profile and per-direction scores, development results, all validation arms, diagnostic scenarios, paired delay differences, regression counts, exposure and timing.

The [Phase 4.4.5 follow-up](expert_guided_refinement.md) compares frozen B and C against one controlled aggregation round on separate demand. The historical results here are unchanged.

## Reproduction

Use the existing local Phase 4.4.3 dataset and historical case archives. The reader checks the expert schema, array hashes, dimensions, masks, voluntary partitions and distinct episode and demand groups. Keep the original files unchanged. This phase does not recreate them. The previous experiments' ignored validation cases and selected checkpoints must also be available to verify comparisons. An ordinary source-only clone does not include those artifacts.

From PowerShell at the repository root with the project environment, these are the original experiment commands. The training command creates a new output tree and refuses an existing one. **Skip training on this completed workspace.** Inspection and reporting read frozen checkpoints. Evaluation with `--resume` rechecks causal replays and skips published case files. The report verifies their hashes and identities.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m training.imitation train
& $py -m training.imitation inspect
& $py -m benchmarks.imitation --workers 4
& $py -m benchmarks.imitation_report
Get-Content outputs/imitation444/selection.json
Get-Content outputs/imitation444/C-42/config.json
Get-Content outputs/imitation444/C-123/summary.json
& $py -c "from training.imitation import ROOT,load; print(load(ROOT/'C-42'/'best.pt'))"
```

Use `& $py -m benchmarks.imitation --workers 4 --resume` for an interrupted evaluation. Reports under `outputs/imitation444/` include classification.json, primary.json, paired.csv, selection.json and results.md. Each run folder contains config.json, epochs.jsonl with weighted optimization loss and both groups' classification metrics after each epoch, summary.json, best.pt and final.pt. Cases, diagnostic arrays, dataset and checkpoints stay local. The original report is reproduced in the linked evidence document. Repeated wall times vary.

## Behavioral cloning protocol

The [expert dataset](expert_demonstrations.md) contains 56,513 deliberate HOLDs and 16,689 deliberate SWITCHes. All are accepted voluntary reviews with a legal rival and legal HOLD. Use the original chronological order inside each held-out split. Training alone uses shuffled minibatches. No scheduled waits, forced destinations or interventions serve as targets.

| Group | Episodes | Choices | Use |
| --- | ---: | ---: | --- |
| Training | 470 | 58,451 | Gradients and class counts |
| Development | 60 | 7,416 | Checkpoint selection |
| Audit | 60 | 7,335 | Frozen classification diagnostics |

The audit split was examined during the earlier observation sufficiency study. It is not an unseen final test. Official validation traffic does not enter fitting. Phase 5 seeds remain reserved. The manifest SHA-256 is `16893a3cf1c3a3e98bcaf315860f53ab98bae3697d1f72a819230df67076a320`.

Native PyTorch 2.11.0 on one CPU thread, Python 3.13.2, NumPy 2.5.5, SUMO, TraCI and sumolib 1.29.0. Each seed controls initialization and a dedicated shuffle generator. Deterministic algorithms are enabled. Equal epoch limits and order per seed, Adam at 0.0003, natural batches of 128 (including a final short batch), global gradient norm cap 10, maximum 30 epochs, patience five. The selection rule fixed before training is maximum development five-class macro-F1, earliest tie. The audit set is size-checked and excluded from the fitting function. There were exactly six primary runs.

| Variant | Inputs | ReLU backbone | Output logits | Parameters | Best checkpoint bytes |
| --- | ---: | --- | --- | ---: | ---: |
| AI V3-A | 95 | 256 → 256 → 128 | Five actions | 123,909 | 499,427 |
| AI V3-B | 95 | 256 → 256 → 128 | Two gates and four destinations | 124,038 | 500,437 |
| AI V3-C | 177 | 256 → 256 → 128 | Two gates and four destinations | 145,030 | 584,405 |

All classifiers receive only the indicated normalized public feature slice and a boolean legal mask. A and B share the original 95 fields. C appends [sensor-v1](expert_demonstrations.md#experimental-sensor-v1). The timing wrapper uses the same public reconstruction for all variants. No model receives the expert's scores, private state or request, scenario, seed, future arrivals, vehicle identity, intended movement, pending demand, costs or post-action information.

### Objective and checkpoint results

For a head with training class counts n, use wᵢ = 1/√nᵢ. Set illegal logits to negative infinity. For examples in a batch, weighted CE is the sum of −wᵧ(logitᵧ − logsumexp(legal logits)) divided by the sum of target weights. Pass logits directly to cross-entropy. No prior softmax, resampling or downsampling.

* A uses one weighted CE on HOLD, north, east, south and west. Training counts in that order are 45,143, 3,479, 3,248, 3,354 and 3,227.
* B and C use CE(HOLD/SWITCH) + 1.0 × CE(destination | true SWITCH). Only true switches contribute destination gradients. An all-HOLD batch omits the second term. The gate uses counts 45,143 and 13,308. The destination head uses the four direction counts.
* The gate gives each switch about 1.84 times the weight of a HOLD. A gives each directional example about 3.60–3.74 times the HOLD weight. Scores reflect those costs. They are not calibrated natural frequencies. Inference uses masked argmax without threshold search.

| Run | Epochs | Selected epoch | Seconds | Selected train macro-F1 % | Development % | Audit % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A-42 | 24 | 19 | 33.21 | 88.75 | 86.96 | 86.04 |
| A-123 | 16 | 11 | 23.39 | 86.88 | 84.89 | 85.06 |
| B-42 | 15 | 10 | 25.75 | 87.09 | 85.91 | 85.22 |
| B-123 | 28 | 23 | 49.28 | 89.60 | 86.98 | 86.31 |
| C-42 | 15 | 10 | 28.13 | 88.09 | 86.64 | 86.47 |
| C-123 | 25 | 20 | 46.95 | 90.48 | 88.67 | 87.48 |

Total measured fitting time was **206.70 s** including per-run setup, epoch scoring and checkpoint writes. Shared dataset loading, final inspection and traffic evaluation are separate. All six stopped through patience. No invalid offline selections occurred.

Balanced accuracy equals five-class macro recall. Macro precision, recall and F1 use five classes with undefined terms zero. SWITCH metrics collapse the four rival labels. Destination accuracy considers the best legal rival on every expert switch even when the gate predicts HOLD. End-to-end correctness also requires the student to switch. The always-HOLD baseline's hypothetical destination uses the same first-legal N/E/S/W tie break as the always-switch baseline. Its actual end-to-end switch score is zero. Neither baseline uses teacher information.

## Independent signal control

Every fresh Runner owns the ordinary safety supervisor. Policy state is reset for each episode. Base history tracks half-second snapshots. At each integer second, including locks, the causal history updates and reconstructs the three-in, two-stay load latch and modulo-five review timer. Ten matched development replays injected recorded proposals solely to check causal feature ordering before the independent trials. All 9,000 sampled vectors and review flags matched exactly, as did every pending mask, demand digest, crossing count, mean inclusive delay and peak queue.

On a pending green after minimum service, the supervisor previews legal actions. A single legal action bypasses inference. At a scheduled non-review opportunity the wrapper waits if HOLD is legal. If HOLD is illegal with several rivals the legal destination prediction wins regardless of gate or timing. Otherwise the network decides at the scheduled review. Invalid sensor data withholds a valid proposal so the supervisor can fall back. Yellow, all-red, clearance extensions, between-callback interventions and minimum green stay under the deterministic layer. The terminal sample is excluded from proposals. No lane recovery recommendation, supervisor deadline order or hand-crafted V5 score is fed to the network.

This is a hybrid controller. Its measured behavior includes deterministic scheduling and masking. Removing these components has not been tested. The three neural variants share them. During independent runs the student creates its own queues, phase history and demands for service. A separate diagnostic observer, when present, runs only after execution on the captured pre-action frame and never supplies a request to Runner.

## Selection and comparison method

After choosing checkpoints by development macro-F1, compare architectures on the first complete development round, one fixed 900 s demand per profile from the original manifest, with both initialization seeds. Prioritize mean inclusive delay among safe runs, then examine SWITCH quality, fairness, seed spread and execution cost. The ten demands also contributed to development classification. This panel is for selection. It is small and is not an independent test.

C led with 43.65 s, followed by B at 43.86 s and A at 44.35 s. C also had the fewest fairness interventions (4.60/h versus 5.60 for B and 4.80 for A), fewer missed greens and lower worst-approach delay. B had the tightest delay spread (0.09 s vs C's 0.59 s and A's 0.26 s). A had the smallest checkpoint. C's cost is 20,992 additional parameters over B. Retain both C initializations as **AI V3 — Expert Guided**. No single initialization is promoted.

The primary panel crosses ten profiles with seeds 20000, 20001 and 20002. Single-direction, isolated demand and reversal each use the same three seeds and stay separate. Each run uses the extended junction for 900 simulated seconds with no warm-up or drain. Reuse [Phase 4.4.2](ddqn_phase442.md) measurements after case, checkpoint, direction, duration, historical measurement and route SHA-256 checks. Only selected earlier AI checkpoints appear in this comparison. All delay differences use student minus reference, relative to the reference value. Zero denominators remain undefined. Local paired.csv lists all defined differences per profile, seed, model and reference. Absolute crossing counts are per run. Throughput extrapolates each 900 s count to one hour.

Use [existing metrics](metrics.md) and the same Trace and behavior functions. Inclusive delay divides stopped seconds plus realized and pending insertion delay by due vehicles. Waiting summaries cover inserted vehicles. Each displayed maximum and P95 is the mean of episode-level statistics. Pending is an end count and pending vehicle-seconds integrate pending time. Worst side is the maximum directional mean inclusive delay among populated sides per episode. Transition time sums yellow and clearance. Deadlines count observed demand-bearing red exceeding 90 s. V1 has no adaptive service supervisor. Its red exceedances are descriptive. Safety and fairness overrides are separate. Rates for voluntary and supervised green endings pool counts across cases. A coincident mandatory ending counts as supervised even when its requested destination matches. HOLD share uses multiple-legal-action opportunities including scheduled waits and mandatory destination choices. Review-only percentages appear separately. Architecture rows weight both seeds equally in traffic means and pool opportunity counts for proportions.

Elapsed model timings in the traffic tables are episode means over actual neural calls including tensor conversion, masking and argmax. Cases with no calls have no latency. The exposure section pools individual calls. Timing excludes simulator, history and mask preview. The separate CPU check times 512 evenly spaced development decisions after 32 warm-ups, including the proposal wrapper, on one Torch thread. V3, V4 and V5 scripted callbacks there are archived per-case means with different timing boundaries, not neural timings. V1 has no model.

## What happened on independent traffic

The evaluation command completed the ten alignment replays, historical checks, 60 student development and 234 student validation/diagnostic cases in 395.2 s through the last result. Each architecture summary covers both learner seeds and all 30 primary demands. The six students used the same exogenous routes. The following table uses the teacher and fixed timer as paired references. Detailed tables include every selected checkpoint, primary case delay differences, counts of worse results for each metric and all three diagnostic panels.

| Controller | Delay s | Δ vs V5 | Δ vs V1 | Throughput veh/h | Voluntary % | Fairness/h |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 — Fixed Timer | 57.47 | — | — | 1329.73 | — | — |
| V5 — Congestion Aware | 43.93 | — | — | 1363.07 | 80.38 | 2.80 |
| AI V3-A | 44.67 | +0.738 (+1.68%) | −12.800 (−22.27%) | 1361.53 | 77.15 | 3.73 |
| AI V3-B | 43.82 | −0.103 (−0.23%) | −13.641 (−23.74%) | 1364.40 | 77.97 | 2.53 |
| AI V3 — Expert Guided (C) | 44.06 | +0.135 (+0.31%) | −13.402 (−23.32%) | 1365.00 | 77.82 | 3.27 |

**Development and validation rankings differed.** B's primary mean was 43.82456 s. Its initializations averaged 43.50 and 44.15 s, straddling the teacher. B lost to V5 on 29 of 60 matched comparisons and regressed on near saturation and U-turn-heavy traffic. A lost on 34 and C on 32. Against fixed time the respective A/B/C regression counts were 6/5/6. The two seeds share demand cases, so these are not independent trials. C remains the development selection. B merits the same attention in a future comparison given its smaller input and validation results. None of these small differences establishes superiority over V5.

C improved on V5 in directional imbalance, evening rush, sudden surge and marginally low demand. It regressed in balanced, heavy, morning rush, near saturation, mixed and U-turn-heavy demand. Compared with V5, C averaged 141.63 versus 139 missed greens and 23.52 versus 23.34 queued vehicles, with worst-direction delay of 53.19 versus 54.08 s. Both C seeds reduced mean delay substantially from AI V2.1 — Double DQN Exact. The pooled reduction was 14.79 s (25.13%). C ended 1,649 of 2,119 greens voluntarily. The earlier selected AI V2.1 did so only five times out of 885. The difference includes the new timing wrapper and changed learning objective.

Across **all 294 independent student runs**, no collisions, teleports, uncleared releases, unaccounted vehicles, fallbacks or service breaches occurred. There were 75 fairness interventions in development, 143 on primary validation and zero on the diagnostics. One primary safety intervention occurred for B-42 on low demand seed 20002. The other 126 occurred under isolated demand. All six students matched V5's mean delay to two decimals on single-direction (0.37 s), isolated (3.46 s) and reversal (0.35 s) scenarios. These scenarios offer little evidence about multi-rival decisions. Forced transitions and supervisor interventions are different counts because an expert or student can request the already mandatory action.

## Distribution shift and HOLD behavior

The [exposure tables](expert_guided_results.md#exposure-and-independent-shadow-diagnostics) use the same public 95 coordinates to compare all six students. For each primary review find the nearest voluntary training example with identical green side and legal mask. Use RMS distance after mapping signed growth to [0,1]. The 0.10 radius follows the earlier audit. It is a descriptive threshold, not a coverage guarantee for all 177 features.

Every student review had a compatible training example. The share above 0.10 ranged from 4.89% to 7.43%, versus 8.43% for the expert audit. Congested reviews increased from 61.76% to 63.27–64.84%. This does not rule out shift in particular trajectories or omitted dimensions. The expert audit and official traffic use different demand seeds.

C's two students made 7,733 genuine neural reviews, including 6,084 HOLDs (78.68%). They also waited through 6,622 scheduled intervals, bypassed the network for 1,192 single actions and made 11 mandatory destination choices. Overall multiple-action HOLD was 88.45%, close to V5's 88.16%. Treating all scheduled waits as predictions would overstate learned HOLD behavior.

A shadow V5 independently updated its public history once per second on primary validation seed 20000 only (ten scenarios × six models). It ran after each student action. Compare only review rows where the shadow request is legal. Missed means student HOLD when the shadow switched. Repeat counts subsequent missed reviews in the same green. Extra means student switch against shadow HOLD. Wrong side counts switches to different destinations. The three time columns are disagreement percentages in successive 300 s windows.

For C, **241 of 2,532 legal comparisons disagreed** (9.52%). One masked shadow request was excluded. There were 156 missed switches, 38 of them repeats, 74 extra switches and 11 wrong destinations. C-42 and C-123 had 10.57% and 8.47% on-trajectory disagreement versus 6.31% and 5.77% offline audit error. Neither student's disagreement increased monotonically through the episode. Different profiles, seeds, review frequencies and state distributions limit causal attribution. These diagnostics do not measure counterfactual gains from following a shadow suggestion.

C averaged about 444 µs per neural call during parallel traffic trials. Its separate one-thread decision timing was about 142 µs. Machine contention, concurrent regression work and different timing boundaries preclude interpreting this difference as a speedup.

## Limitations and next step

Only two initializations and one small closed-loop development round support selection. The teacher and student share the simulator and engineered sensor history. Camera transfer, detector outages and generalization to unseen networks are untested. Evaluation labels were not fed back into training. No claim is made about real-world traffic control.

Prioritize a separately authorized dataset-aggregation experiment on new **training-range** demand. Query a read-only shadow once per callback on student trajectories. Track repeated missed switches, avoid overcounting adjacent frames, preserve ordinary examples and maintain disjoint evaluation groups. Compare B and C using the same development cases, costs and fairness limits. Keep the official cases out of updates. Consider constrained RL fine-tuning only after demonstrating stable closed-loop behavior relative to these supervised baselines. Neither aggregation nor fine-tuning was started.

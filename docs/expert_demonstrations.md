# Phase 4.4.3 · V5 expert demonstrations

**Recommendation.** Use a deterministic review timer and test a masked hierarchical classifier with causal detector history. Two reviewed V5 choices can have identical 95-feature inputs and legal actions yet differ in productive discharge. No policy was trained for this study.

Phase 4.4.4 used these same splits in [AI V3 — Expert Guided](expert_guided_ai.md). Its variant B is a 95-input hierarchical student. Representation B in this earlier audit refers to a 285-input history stack.

The [Phase 4.4.5 aggregation round](expert_guided_refinement.md) stores its own 20,000 student-state labels under a separate output root. Only original training rows enter the combined fitting data.

## Scope and reproduction

This offline study records V5 — Congestion Aware on the extended four-way SUMO junction. It introduces no policy, checkpoint, live controller or change to V5, the Gymnasium contract, traffic physics or interlocks. The purpose is to decide what a future student can observe and which proposals are suitable targets.

Run from the repository root using the project environment (Python 3.13.2, NumPy 2.5.5, SUMO, TraCI and sumolib 1.29.0, Windows). The output directory must be new. Use matching `--output` and `--root` arguments for a different path.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m benchmarks.expert --workers 4
& $py -m benchmarks.expert_audit
& $py -m pytest tests/test_expert.py -q
```

The generator takes a NumPy default_rng(443) permutation of 0…9999 plus 10000. Each successive round assigns ten unique seeds in [primary profile order](../junctioniq/simulation/actuated.py). Round indices ending in 0 go to development, 1 to audit and the remainder to training. No episode, seed or demand digest can cross partitions. These are local splits within the project training range. Previous RL training can have seen seeds in this range. Official validation and reserved Phase 5 demand are outside this study.

Every episode uses 900 s with no warm-up or drain, static generated XML, 0.5 s simulation steps and the usual 100 m, 30 s, 0.1 m/s detectors. Four spawned workers own independent Runner instances with serialized startup. The stop rule checks 100,000 voluntary reviews after every 20 episodes, reserving ten ordinary replays inside the 600-run cap. The final batch can be ten. The first development round pairs one recorded and one ordinary run per profile, each with a fresh registry V5 and identical demand. Comparisons include SHA-256 over all signal transitions and time-ordered requests, applied actions, overrides and reasons, the full service ledger, engine counters, clearance checks and episode metrics including crossings, inclusive delay, final, peak and mean queue. Wall-clock timing is excluded.

## Capture and labels

A local wrapper around the Runner-owned control adapter samples before the normal advance. The original encoder tracks every half-second, including forced handovers. At integer seconds the recorder captures the public observation, encodes both representations and previews green legality through Engine.legal_green on an isolated ledger using explicit HOLD. The preview never calls V5. At locks the waiting mask is HOLD only. The ordinary advance invokes the same V5 instance once per second, including minimum green and intergreen. The recorder then joins the event by time, stage, outgoing approach and elapsed seconds. No subsequent state enters that row. A request accepted at this boundary is distinct from any later override or clearance redirection.

The action order is HOLD, NORTH, EAST, SOUTH, WEST. The current green cannot be requested again. Each compressed episode contains disjoint primary and excluded row indices. Classification has the following precedence.

1. Unavailable observations, missing requests or fallback are invalid. Detector gaps reset the experimental history. Stop and investigate reconstruction mismatches before using a new source.
2. Minimum green, yellow, all-red and extended clearance are locked. Releasing a destination during clearance is supervisor execution. No student label is inferred from it.
3. Interventions, rejected or masked requests and executed/requested mismatches are excluded. Independent override and mandatory flags preserve overlapping conditions, including locks.
4. A single legal action is compulsory. A masked HOLD with multiple legal rivals is mandatory switching with destination choice. Keep these rows separate even when V5 requested the eventual destination.
5. With HOLD and at least one rival legal, V5 may simply be waiting for its next review. Only reviewed, legal, unchanged proposals before 900 s contribute voluntary HOLD or SWITCH. A would-be choice at 900 s is terminal with no following control interval.

Between-callback events, including half-second forced switches, are preserved in the manifest. They have no expert proposal. Training on scheduled waits would reward copying an implementation clock and increase the HOLD prior.

## Inference and storage contract

`outputs/expert443/manifest.json` records schema v5-demo-1, feature names and divisors, action order, registry settings, generation seed, base Git HEAD at collection, collector SHA-256, ordered episode IDs, scenario, seed, split, demand and shard digests, counts and measurements. Collection ran against base commit `ba99491a981915f87d0feb66ebb4e291d1de56ed` with the new source beside it. Reproduce with the code in this phase. Wall time, working set and provenance may differ. `progress.json` is an intermediate snapshot. Only a final manifest can be loaded. `audit.json` holds derived measurements. All remain ignored.

Each NPZ shard stores numeric and Unicode arrays without pickle. Only base, extra and mask are eligible inputs. Request supplies the target. Executed action, label, intervention, timing, validity, phase, approach, clipping flags, review, optional, mandatory and voluntary flags, controller explanation, congestion, recovery, slack and budget are audit fields. Neither episode identifiers nor outcomes are passed to inference. The loader checks schema, partition separation, content hashes, shapes, bounds, time order, counts, partition indices and pre-action legality. The audit independently regenerates each demand hash. These checks detect corruption relative to a trusted local manifest.

```python
from pathlib import Path
from training.demonstrations import Demonstrations

dataset = Demonstrations(Path("outputs/expert443"), "train", "C")
features, legal_mask, request = dataset[0]
```

The deterministic map-style loader materializes one group in manifest order, then chronological order. It returns float32 inputs, a five-element boolean mask and an int64 class, compatible with a future PyTorch DataLoader. Development and audit retain natural frequencies.

## What the 95 inputs omit

[Base normalization](rl_environment.md#numerical-contract) stays unchanged. [V5](../junctioniq/controllers/saturation.py) updates on every one-second callback before deciding whether to run the [adaptive calculation](../junctioniq/controllers/adaptive.py).

| Mechanism | Evidence available to the student |
| --- | --- |
| Demand and pressure | Lane counts and queues sum to approach totals unless clipped. V4 pressure saturates at 18 queued overall and nine in the busiest lane. Speed, wait, growth, near presence, saturation duration and aggregate flow already exist. Additional totals or another short queue slope would largely duplicate them. |
| Load memory | At least eight queued, five seconds saturated, five queued in a lane or a lane touching the coverage threshold refreshes approach load for 15 s inclusive. Three loaded approaches enter congestion and two sustain it. A snapshot misses both the expiry and hysteresis. |
| Lane recovery | A lane with at least two vehicles, a recent front crossing and either recent lane load or two consecutive residuals qualifies. A residual requires two queued at the last sampled green and clears when empty. The original approach residual tracks a different cadence and loses lane attribution. |
| Flow and blockage | Ten-second aggregate discharge does not tell whether green is productive. A crossing starts productive time, continued while the latest crossing is less than five seconds old on that green. Near occupancy with no crossing for 15 s can indicate blockage. Near presence alone loses that duration. |
| Arrivals | The adaptive forecast uses moving counts, speed, coverage, entry count, rate, growth and a 40 m passage within three seconds. Entry count can be inferred from an unclipped rate only with the window length. The original vector lacks passage time. Last discharge age is diagnostic once productive duration and window counts are available. |
| Deadlines | V5 subtracts nine seconds of intergreen from the earliest rival's observed remaining red allowance. It favors the earliest rival at slack ≤19 s and can act at ≤5 s. Congested protection checks slack <1 s before flow and budget. Safety separately checks feasible service orders with minimum green 10 s, maximum competing green 45 s, yellow 3 s, clearance ≥6 s and target 90 s. The mask supplies current feasibility. Private ledger state is unnecessary. |
| Review and budgets | Noncongested reviews use absolute multiples of five simulated seconds, independent of phase age. Congested reviews run every second. The nominal budget is (90 − 3×3 − 4×6)/3 = 19 s, extended to 21 s for lane recovery. Small differences at these boundaries can legitimately change the label. |
| Clipping | Counts above 20 per lane, speed above 16 m/s, mean/max waits above 90/180 s, rate above 3600 veh/h, growth outside ±2 veh/s, discharge above 3 veh/s, service and saturation ages above 90 s and elapsed above 45 s lose magnitude. Some losses occur beyond V5's own saturation thresholds. They are not automatically decision errors. |

### Experimental sensor-v1

A is the unchanged 95. B concatenates A at t, t−1 and t−5 seconds in that order (285), including intervening locks. C appends 82 features to A (177). All three receive the current mask separately. The [causal extension](../junctioniq/environment/expert_features.py) reads only public observations. It maintains its own episode-local aggregate history, including the observed loss of green. No expert object, requested action, score, route, ID, pending demand, future frame, scenario, seed or outcome is an input.

Feature order follows north, east, south, west. For each approach repeat the first five fields for lanes 0, 1 and 2, then append the five approach fields. The final two are global. Divide by the listed reference and bound to [0,1]. A missing prior event takes the capped age. Residuals and streaks initialize at zero.

| Field | Reference | Purpose |
| --- | --- | --- |
| Lane discharges | 10 fronts per trailing 10 s | Attribute recent service to the lane |
| Lane saturated | 1 boolean | Stopped rear reaches 90% of coverage |
| Lane load age | 16 s | Separate ages through 15 s from expired load |
| Lane end queue | 20 vehicles | Retain last completed green's sampled residual |
| Lane persistence | 2 completed greens | Distinguish repeated queues from one residual, clear at vacancy |
| Approach load age | 16 s | Recent pressure across lanes |
| Productive | 45 s | Distinguish ongoing green discharge from stale flow |
| Occupied idle | 45 s | Preserve the 15 s blockage boundary |
| Passage age | 10 s | Preserve the three-second arrival indicator |
| Entries | 30 vehicles per trailing 30 s or available prefix | Restore an arrival count alongside normalized rate |
| Multi-load | 1 boolean | Reconstruct the three-in, two-stay detector latch independently |
| Review clock | 4 s | Elapsed simulation seconds modulo five on the one-second grid |

For vision, supply the same aggregate lane zones, passage and crossing counters, validity flags and synchronized signal clock. The modulo field needs only a local periodic timer aligned at reset. A missing stream is unavailable, never a measured empty road. Re-establish history before imitation after a dropout. No camera equivalence or dropout performance is claimed.

## Collection results

The run stopped at the episode cap after **677.60 s** (11 min 17.60 s). There were 590 recorded episodes and 10 ordinary matched replays. All ten pairs matched exactly under the comparison above. Every recorded episode supplied 900 callbacks. Regeneration verified every demand digest. Every retained request was legal, optional, reviewed and executed unchanged.

The 531,000 callbacks included 136,819 with both action types legal. **73,202 voluntary choices** remained, 26,798 below the approximate target. Counting non-review waits as expert decisions would inflate that figure. The collection averaged 108.0 retained decisions/s, 783.6 recorded callbacks/s and 52.2 recorded episodes/min including replay overhead. The sampled peak process-tree working set was 684.6 MiB (0.5 s timeout samples while waiting for workers, shared pages can count twice). The 590 compressed shards occupy 58.48 MiB plus 2.17 MiB for the manifest. A dense C input matrix for the retained rows alone would take 49.43 MiB. Parallel regression jobs overlapped parts of the run.

| Callback class | Count |
| --- | ---: |
| hold | 56,513 |
| switch | 16,689 |
| scheduled_wait | 63,315 |
| single | 13,271 |
| mandatory_destination | 20 |
| override | 345 |
| locked | 380,636 |
| invalid | 0 |
| terminal | 211 |

Among 150,364 unlocked callbacks, 13,476 (8.96%) had only one legal action. HOLD was masked at 4,107 (2.73%). These overlap. There were 345 on-grid and 129 between-callback overrides, comprising 374 fairness and 100 safety interventions. No service violations, collisions, teleports, uncleared releases or unaccounted vehicles occurred.

### Natural distribution

HOLD accounted for 77.20% and SWITCH for 22.80% of reviewed choices. The direction columns are requested voluntary switches. All profiles contributed 59 recorded episodes.

| Profile or group | Episodes | HOLD | SWITCH | SWITCH share | North | East | South | West |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| low | 59 | 392 | 2,226 | 85.03% | 558 | 553 | 555 | 560 |
| balanced | 59 | 1,710 | 2,195 | 56.21% | 537 | 547 | 559 | 552 |
| heavy | 59 | 15,898 | 258 | 1.60% | 37 | 75 | 75 | 71 |
| directional_imbalance | 59 | 1,940 | 1,918 | 49.71% | 675 | 423 | 406 | 414 |
| morning_rush | 59 | 1,865 | 2,124 | 53.25% | 592 | 509 | 516 | 507 |
| evening_rush | 59 | 1,812 | 2,134 | 54.08% | 504 | 500 | 624 | 506 |
| sudden_surge | 59 | 2,983 | 2,029 | 40.48% | 548 | 506 | 495 | 480 |
| near_saturation | 59 | 13,834 | 1,021 | 6.87% | 241 | 256 | 274 | 250 |
| mixed_traffic | 59 | 1,976 | 2,137 | 51.96% | 520 | 535 | 542 | 540 |
| uturn_heavy | 59 | 14,103 | 647 | 4.39% | 154 | 176 | 162 | 155 |
| development | 60 | 5,703 | 1,713 | 23.10% | 446 | 422 | 427 | 418 |
| audit | 60 | 5,667 | 1,668 | 22.74% | 441 | 410 | 427 | 390 |
| train | 470 | 45,143 | 13,308 | 22.77% | 3,479 | 3,248 | 3,354 | 3,227 |
| Overall | 590 | 56,513 | 16,689 | 22.80% | 4,366 | 4,080 | 4,208 | 4,035 |

There were 16,925 runs of consecutive one-second voluntary HOLDs. The median, 90th percentile and maximum lengths were 1, 9, 11 callbacks. Of all HOLDs, 39,588 (70.05%) immediately followed another. These contain evolving traffic and phase age. Preserve them. Congestion accounted for 46,263 reviews and the lane recovery condition applied to 41,493. Mandatory destination choices were particularly rare and excluded.

## How ambiguous are the labels?

For each audit row find its closest training row by exhaustive blocked search, requiring identical green direction and all five mask bits. No development reference, same-episode neighbor or trajectory split is allowed. Signed growth maps to [0,1]. Distance is the root mean square coordinate difference over each representation. The mask is a hard filter. Inspect 0.05 (tight), 0.10 (moderate) and 0.15 (looser) as fractions of full feature range. These are sensitivity checks, not calibrated equivalence radii. Correlation remains among queries and references can repeat. Counts are descriptive, not independent trials.

Duplicate groups require an identical float32 input and compatible mask in at least two different episodes across all groups. Distances below are minimum, P10, median, P90 and maximum. A+wait repeats A with scheduled waits restored to both pools as a timing diagnostic.

| Input | Matched / queries | Distances | Exact groups / conflicting | Overall agreement | Correct full action on SWITCH queries |
| --- | ---: | --- | ---: | ---: | ---: |
| A | 7,335 / 7,335 | 0.000070, 0.0416, 0.0625, 0.0969, 0.1626 | 0 / 0 | 87.93% | 71.04% |
| B | 7,335 / 7,335 | 0.000041, 0.0502, 0.0734, 0.1079, 0.1745 | 0 / 0 | 87.92% | 70.26% |
| C | 7,335 / 7,335 | 0.000052, 0.0496, 0.0832, 0.1420, 0.2065 | 0 / 0 | 88.14% | 69.78% |
| A+wait | 14,030 / 14,030 | 0.0001, 0.0359, 0.0525, 0.0843, 0.1626 | 0 / 0 | 83.12% | 38.73% |

| Input | Radius | Pairs | Query coverage | Agreement | HOLD vs SWITCH conflicts | Different destination |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 0.05 | 1,796 | 24.49% | 84.63% | 189 | 87 |
| A | 0.1 | 6,717 | 91.57% | 87.61% | 688 | 144 |
| A | 0.15 | 7,314 | 99.71% | 87.94% | 737 | 145 |
| B | 0.05 | 715 | 9.75% | 87.13% | 37 | 55 |
| B | 0.1 | 6,241 | 85.09% | 87.29% | 617 | 176 |
| B | 0.15 | 7,317 | 99.75% | 87.90% | 705 | 180 |
| C | 0.05 | 752 | 10.25% | 83.11% | 54 | 73 |
| C | 0.1 | 4,772 | 65.06% | 84.95% | 547 | 171 |
| C | 0.15 | 6,849 | 93.37% | 87.65% | 673 | 173 |
| A+wait | 0.05 | 6,171 | 43.98% | 77.86% | 1315 | 51 |
| A+wait | 0.1 | 13,378 | 95.35% | 82.64% | 2250 | 73 |
| A+wait | 0.15 | 14,009 | 99.85% | 83.10% | 2295 | 73 |

On the 4,543 audit queries with a neighbor within 0.10 in all three representations, agreement was A 85.38%, B 85.10%, C 84.57%. Adding dimensions changes which fields dominate distance. Compare both matched support and coverage.

Of A's 832 conflicts at 0.10, 523 differed in elapsed time, 89 were on opposite sides of their respective active congestion budgets, 155 differed in load mode, 245 differed in current productivity or the 15 s idle threshold and 199 differed in clock residue. With scheduled waits restored, 1,936 conflicts involved different review status. These overlapping counts identify plausible mechanisms. A near match across a threshold can be a normal decision boundary.

Base clipping affected 6,906 reviewed rows (9.43%). Among A pairs within 0.10, 139 of 935 pairs with clipping on either side disagreed, versus 693 of 5782 without clipping. The most frequent clipped fields were west.since_service (1171), east.since_service (1097), south.since_service (1008), east.growth (866), north.growth (841). No causal effect can be isolated from this comparison. Clipping flags are audit-only.

The controlled detector tests in [test_expert.py](../tests/test_expert.py) establish a representational limitation independently of nearest neighbors. At 15 s with three loaded approaches and one recent north discharge, changing only the hidden crossing age and productive duration changes HOLD to EAST with identical A and legal actions. Both are deliberate reviews. Separate tests change clock residue or preceding load while holding the current encoded observation fixed. These synthetic contracts show mechanisms, not population frequencies. No scarcity of duplicate vectors proves sufficiency. The independent sensor latch and modulo timer matched review status and congestion on every valid recorded callback.

## Next experiment

Use the **177-value C vector plus legal mask**, with the reconstructed review schedule as a deterministic wrapper. Continue updating the public history through every lock. At a non-review callback request HOLD as V5 does and leave compulsory service to the existing supervisor. For a single legal action respect the mask. Keep mandatory destination selection separate until it has adequate support. Test A with the same wrapper as a simpler baseline. C covers known omitted variables. Its overall agreement gain was only 0.21 percentage points over A, and it lost ground on common support and SWITCH queries. Keep A as a direct comparator. The five-second stack cannot reconstruct a 15-second load timer or multiple green endings. A recurrent model would add state management and is premature without measured residual errors.

Start with a small shared feed-forward trunk and two heads. Predict HOLD versus SWITCH when both are legal. Mask the destination head to legal rivals and apply its loss only to voluntary switches. Compare a masked five-class head under identical splits and seeds. Report SWITCH precision, recall and calibration, per-direction recall, confusion by scenario and false early terminations. Compare natural sampling and moderate inverse-frequency weighting first. Balanced batches expose more switches but distort priors. Recalibrate on natural development data. Scenario-balanced sampling can prevent long congested episodes dominating. If further reduction is needed, thin only the interiors of long HOLD runs during training and preserve endpoints, rare contexts and full sensor history. Avoid stacking aggressive weights, equal-class batches and downsampling. Leave development and audit distributions intact.

**Planning estimate only.** With 58,451 training rows, 20 epochs and batch size 128, expect 9,140 optimizer steps. The [existing CPU timing](dqn_training.md) of 3.2474 ms per 128-row DQN update implies about 29.7 s of update work at that rate. Allow roughly one to three minutes for a small in-memory supervised run with loading, validation and logging. The two-head architecture, feature width and loss differ, so this is an order-of-magnitude estimate. No supervised timing run was performed. Closed-loop SUMO evaluation is additional.

V5 demonstrations cover teacher-induced states. A student can change queue persistence and its own future inputs after one early switch. In a later authorized phase, evaluate closed-loop against V5, Legal-HOLD and V1 with matched demand checks, tracking inclusive delay, throughput, worst approach, queues, fairness, forced endings and clearance. Use the same interlocks, reserve fresh evaluation demand and compare against a single V5 reference per case. For dataset aggregation, run a shadow expert on student trajectories using only the executed public signal history. Query once per scheduled callback, retain legal voluntary corrections with provenance in the training group only, then reevaluate on untouched episodes. Audit examples used in this exploratory comparison are not a fresh final test.

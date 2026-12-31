# Phase 4.4.5 · AI V3 robustness and controlled aggregation

**Recommend AI V3.1-B for the next offline qualification step.** The selection rule favors its low initialization spread and compact input. Original B had the lowest mean delay. Aggregation reduced observed fairness interventions in both families but did not establish a delay improvement. No controller has been enabled or changed on the dashboard.

## Protocol fixed before expanded results

Use ten primary scenarios × ten fresh demand seeds, 900 s with no burn-in or drain. Keep the three historical validation seeds separate. Compare V1, V5, both B and C initializations and both refined B and C initializations on matched route digests. No optimization on this panel. Reject candidates with safety/accounting failures or avoidable service breaches. Rank the four student families by mean inclusive delay averaged over both initializations. Retain those within 0.5 s of the best (about 1% of prior delay), then within 1 s of the lowest worst-direction delay among survivors, then within 1 fairness intervention/h of the lowest remaining rate, then within 0.5 s of the smallest remaining absolute between-initialization mean delay gap. Prefer 95 inputs over 177, then the original over aggregation for equivalent candidates. These are practical tolerances, not tests of statistical equivalence.

Treat the ten profiles as a fixed, equally weighted design. Bootstrap 10,000 whole demand-seed columns using RNG 445, retaining every profile, controller and initialization for each sampled seed. Use paired percentile 95% intervals for mean differences. Report descriptive cell medians and sample SD separately from initialization sensitivity. No inference to unseen profile families or a larger population of learner seeds.

Use the first two expanded seeds for the scheduling ablation on all ten profiles and both original families and initializations. Compare normal timing, every eligible second, scheduled Legal-HOLD and scheduled largest legal rival queue (switch on review, N/E/S/W tie order). For the first expanded seed also compare bounded public speed noise and short sensor omissions on heavy and near saturation for B-42, C-42 and V5. Keep clearance and authorization intact. Run the three shift profiles on the first two new seeds. Use original traffic definitions for all comparisons.

For counterfactuals use original C-42, in order of ascending expanded seed and then time, first disagreement in each of four categories per profile (heavy, near saturation, U-turn heavy and directional imbalance). Categories are first missed switch in a run, subsequent missed switch on the same green, extra switch and different destination. Require a legal target and at least 120 s left. Replay both branches from reset, changing only the indexed proposal and continuing with the same student for 120 s. No branch outcomes or expanded labels enter fitting.

Collect one round of at most 20,000 legal voluntary V5 labels on fresh student-driven training demand, up to 200 episodes. Fit exactly four fresh supervised students, with the existing initialization, class weight formula, Adam settings and development stopping criterion. Match the original maximum optimizer updates per validation interval and keep all other budgets fixed. Do not fine-tune with RL.

## Reproducible commands

Use Python 3.13.2, PyTorch 2.11.0 CPU execution, NumPy 2.5.5 and local SUMO, TraCI and sumolib 1.29.0. These are the original commands for a clean phase output tree with the existing Phase 4.4.3 and 4.4.4 artifacts. The collector and fitter guard against overwriting the existing round. For a completed workspace use inspection and reporting only.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m training.aggregation
& $py -m benchmarks.refinement_panel
& $py -m benchmarks.refinement original --workers 8
& $py -m training.refinement train
& $py -m training.refinement inspect
& $py -m benchmarks.refinement refined --workers 8
& $py -m benchmarks.refinement branches --workers 1
& $py -m benchmarks.refinement_report
& $py -m benchmarks.refinement_latency
```

All outputs are under `outputs/imitation445/`. Panel jobs skip completed JSON cases. The report verifies identities, demand hashes, horizon, accounting, interlocks and checkpoint digests before selection. The [measured tables](expert_refinement_results.md) include primary, single-direction, isolated and reversal results, classification, scheduling, perturbed observations, paired intervals and all 16 counterfactuals. Local paired.csv preserves signed case differences including regressions for every learner seed against V1, V5 and its original student where applicable.

## One aggregation round

The seed screen covered existing output CSV seed columns, JSON seed fields, the expert manifest and project experiment references. Seeds 20010–20019 had no prior recorded use. The ten historical primary scenarios use identical generated route XML for all arms in each cell. Seeds 20000–20002 remain the separate [Phase 4.4.4 historical comparison](expert_guided_results.md). No reserved Phase 5 demand was used. An unrecorded external experiment cannot be ruled out.

From training range 10000–19999, exclude all recorded seeds, including all three original demonstration splits. The recorded exclusion set has 935 distinct seed values. Permute the remaining seeds with NumPy RNG 445. Cycle profiles and rotate B-42, B-123, C-42 and C-123 across rounds. Six worker processes each own a Runner, with serialized startup. Every episode uses fresh policy objects, unchanged detector settings, 900 s on the extended junction at 0.5 s steps, no warm-up or drain.

The frozen student alone requests actions. Shadow V5 sees the archived pre-action public frame after the student boundary executes, once at every integer second including locks. It follows the actual signal history and cannot change execution. Use the [same review clock and mask](expert_guided_ai.md). Keep only pre-terminal reviewed proposals with valid observations, HOLD plus a legal rival, a legal teacher target and a legal, accepted, unchanged student request without fallback or override. A later mandatory change does not alter a previous accepted label. Exclude ambiguous classifications such as mandatory destination choice. Save float32 sensor-v1, boolean mask, student request, expert class, episode index and time in round.npz. Round metadata holds source model digest, architecture, initialization, generation seed, scenario, demand seed, XML hash, episode counts and the original manifest digest. Only the public feature slice and mask enter the policy. Outcomes and counterfactual evidence never enter fitting.

Collection took **267.12 s** including startup, verification and storage. The final concurrent block brought the total to 162 complete simulations. Keep the first 20,000 eligible rows in allocation and timestamp order. The cap retained 22 rows of the penultimate episode and zero from the last, so 161 episodes contributed labels.

| Source | Episodes run | Retained | Disagreements |
| --- | ---: | ---: | ---: |
| B-42 | 41 | 4,922 | 449 |
| B-123 | 41 | 4,942 | 380 |
| C-42 | 40 | 5,039 | 556 |
| C-123 | 40 | 5,097 | 334 |

The round contains 18,281 agreements and 1,719 disagreements (8.60%). Students held 15,587 times, V5 recommended 14,910 HOLDs and 5,090 switches (N/E/S/W 1,283/1,244/1,313/1,250). This is a shared pooled correction set. Neither family receives a private subset.

## Four supervised refits

Append to the original 58,451 training examples, giving 78,451 rows. Existing development (7,416) and audit (7,335) examples remain unchanged. No development or audit episode is included in the new rows. The former selects checkpoints, the latter is descriptive and was previously examined. Reinitialize each model from its original seed. The [hierarchical model, masking and loss](expert_guided_ai.md) are unchanged. Both use 256/256/128 ReLU layers, two gate logits and four masked destination logits. B uses the first 95 features, C all 177. Recompute inverse-square-root weights from combined training counts for each head. Destination loss has unit weight and uses true switches only.

Adam 0.0003, batch 128, clip 10, deterministic CPU execution, one Torch thread. An unconstrained full pass would take 613 updates instead of 457. Shuffle complete permutations and carry the unused suffix forward. Score development macro-F1 after every 58,451 draws (456 full batches plus 83 rows). This keeps 457 updates per check, maximum 30 checks or 13,710 updates, patience five and earliest best tie. The old fitter defaults to complete original passes. Actual update counts vary through early stopping. The two original and two refined families share the same evaluation protocol.

| New model | Selected check | Total checks | Fitting seconds |
| --- | ---: | ---: | ---: |
| AI V3.1-B 42 | 9 | 14 | 54.54 |
| AI V3.1-B 123 | 13 | 18 | 59.53 |
| AI V3.1-C 42 | 21 | 26 | 90.68 |
| AI V3.1-C 123 | 16 | 21 | 66.62 |

Total fitting time **271.37 s**. B audit macro-F1 changed from 85.22/86.31% to 85.20/85.24%. C changed from 86.47/87.48% to 87.30/87.70%. These are imitation diagnostics only. No further fitting or RL took place.

## Review timing and detector probes

Two matched seed columns (20010 and 20011) gave 20 demands per checkpoint. Scheduled V5 averaged 46.59 s, V1 60.42 s, scheduled Legal-HOLD 62.39 s and scheduled queue switching 60.40 s. Legal-HOLD waits until forced, then selects the first legal N/E/S/W rival. On a scheduled review the queue policy always chooses the largest queued legal rival. Neither baseline learns from labels. This comparison separates the contributions of legal timing and decision quality.

Every-second inference preserves minimum service, mandatory single actions, masking, clearance and supervisory interventions. It queries the model at otherwise skipped optional callbacks. It reduced mean delay for B-42, B-123, C-42 and C-123 by 1.40, 1.93, 0.33 and 1.24 s respectively. It also reduced worst-direction delay for all four. Fairness interventions changed by −2.2, +0.2, −0.4 and +2.2 per hour. The modified policies switched at 1,796 of 7,214 off-clock reviews. Noncongested decisions between multiples of five were absent from training. This change exposes the student to new decision times and different downstream states. The small panel supports testing this further, not replacing the schedule in the controlled refits. Disagreement rates exclude off-clock intervals because V5 did not deliberately review them.

The heavy and near-saturation probes use seed 20010. Apply a shared deterministic zero-centered speed error sequence bounded by ±1 m/s before flooring at zero on nonempty approaches. Separately withhold the public stream for three seconds at 180, 450 and 720 s. Omitted callbacks request HOLD at proposal times. V5 skips detector updates during the gap and retains its last history. Students reset their experimental history on invalid integer samples. Supervisor legality uses actual measurements throughout and rear-clearance checks are untouched. These are policy-only perturbations. The sensor V5 arm supplies explicit requests through the same control adapter, including its scheduled waits.

B-42 and V5 retained the same mean delay to three decimals in these probes. Noise changed C-42 heavy delay from 115.994 to 109.080 s. Interruptions increased C-42 near-saturation delay from 51.922 to 53.556 s. Neither a beneficial noise effect nor detector robustness can be inferred from one realization. The existing sudden-surge and reversal profiles exercise abrupt arrivals. Heavy and near-saturation profiles stress sustained loading without introducing synthetic demand into the core comparison.

## Single-action counterfactuals

Use only the four prespecified profiles and original C-42. Each profile supplied one eligible example of each type. In the evidence table action 0 is HOLD, 1–4 are north/east/south/west, and Loaded is the public sensor latch. Recreate the original prefix from reset. Verify route digest, proposal and legality. The stored candidate hash includes the original immediate transition, so check it after the unmodified proposal. Independently require identical pre-action features, mask and signal transition history in the correction branch. Apply one legal alternative and continue with the same student for exactly 120 s. Subsequent actions can differ with state. No evaluation trajectory was used for training.

Each delta is corrected minus original. Delay is incremental stopped and insertion vehicle-seconds divided by cumulative demand due by the end of the window. Throughput is incremental crossings ×30, mean queue is integrated full queue divided by 120 s, worst waiting is the largest side's incremental stopped seconds divided by that side's cumulative due vehicles, and fairness is the intervention count increment. This short-window denominator differs from the full 900 s comparison.

**Seven corrections reduced delay and nine raised it.** Mean changes were +0.631 s delay, −45 veh/h, +0.343 queued vehicles, +0.666 s worst-direction waiting and −0.063 fairness interventions. Three of four repeated missed switches benefited from correction. In directional imbalance at 350 s a repeated miss correction saved 1.420 s and one fairness intervention. A destination correction at 115 s in that profile added 5.922 s. In near saturation the repeated miss correction saved 1.256 s but added 1.061 s worst-direction waiting. Cases share trajectories and are deliberately selected for disagreement. These results illustrate useful alternatives as well as genuine errors. They cannot estimate the average effect of switching to the teacher.

## Expanded results and selection

The run verified 1,192 complete panel cases. The core includes 100 demand cells × ten arms (two references and eight students). The other 192 comprise 60 shift cases, 120 wrapper controls and 12 perturbed observations. Counterfactual branches and aggregation episodes are separate. In addition to collection and fitting above, reference execution took 297.45 s, original and diagnostic execution 500.40 s, refined execution 399.72 s and successful branch replay 79.64 s. These are measured stage times, some concurrent. They exclude an interruption between runs, checks and report writing.

Use the [existing accounting](metrics.md). Delay is cumulative stopped plus insertion and pending delay divided by due vehicles. P95 and maximum waiting are in seconds, aggregated as means of within-episode statistics. Pending counts refer to the horizon. Peak queue includes all inbound lanes. Worst is the highest directional inclusive delay within each run. Rates and percentages are averaged across runs with defined denominators. Voluntary share excludes supervised terminations from its numerator. A compulsory ending can match the student's own proposal. Safety counts are actual overrides per episode. Disagreement is the share of legal, deliberate shadow reviews with different actions. The latency column times the model call with tensor conversion, masking and selection. V5 records the scripted callback. An unavailable metric is a dash. Timing and classification are separate from traffic scoring.

| Controller | Delay s | 95% interval | Difference vs V5 s (paired 95%) | Worst s | Fair/h | Learner gap s |
| --- | ---: | --- | --- | ---: | ---: | ---: |
| V1 — Fixed Timer | 61.051 | 59.320 to 62.548 | — | 77.047 | — | — |
| V5 — Congestion Aware | 47.070 | 45.629 to 48.522 | — | 57.433 | 1.88 | — |
| AI V3-B | 46.888 | 45.354 to 48.342 | −0.182 (−0.769 to +0.431) | 57.021 | 3.68 | 0.425 |
| AI V3-C | 46.905 | 45.687 to 48.044 | −0.165 (−0.692 to +0.353) | 56.747 | 2.58 | 0.729 |
| AI V3.1-B | 47.049 | 45.591 to 48.504 | −0.021 (−0.602 to +0.523) | 56.957 | 2.46 | 0.227 |
| AI V3.1-C | 47.009 | 45.706 to 48.232 | −0.060 (−0.539 to +0.392) | 57.039 | 2.10 | 0.475 |

The 177-feature model did not demonstrate a reliable delay advantage. C minus B was +0.017 s (−0.691 to +0.626) originally and −0.039 s (−0.492 to +0.444) after refinement. The historical three-seed validation numbers were 43.82 s B, 44.06 s C and 43.93 s V5. Those demand cells are excluded from these estimates. Comparing absolute means across different panels would confound controller and traffic differences.

* **AI V3.1-B minus B** increased delay by 0.161 s (−0.137 to +0.490), with higher delay in 55 of 100 cells. Sudden surge worsened by 1.276 s while near saturation improved by 0.750 s. Throughput fell 1.22 veh/h, missed greens increased 2.38 per episode and fairness interventions fell 1.22/h (−2.58 to +0.14).
* **AI V3.1-C minus C** increased delay by 0.104 s (−0.248 to +0.475), with higher delay in 54 cells. U-turn heavy worsened by 1.190 s and heavy improved by 0.862 s. Throughput fell 1.14 veh/h and worst-direction delay increased 0.292 s. Disagreement fell 1.522 percentage points (−1.840 to −1.187). Better agreement did not reliably improve traffic.
* All four families beat fixed time on the mean by about 14 seconds. AI V3.1-B minus V1 was −14.002 s (−15.509 to −12.752), yet seven cells regressed. All students and V5 averaged 0.355, 3.749 and 0.422 s respectively on single, isolated and reversal. Those scenarios offer few voluntary choices. The complete tables show regression counts, medians, standard deviations, timing, direction errors and per-profile changes.

There were zero collisions, teleports, unaccounted vehicles and uncleared releases. No supervised service deadline breaches occurred. Native fixed time does not enforce this deadline. Its 20.34 observed red exceedances per primary run are reported separately. Across the 848 normal student cases including shifts, there were 138 safety and 541 fairness interventions. These protections remained active for every arm under supervision.

### How the decision rule resolved the tradeoff

All four students survived the delay and worst-side tolerances. B exceeded the lowest fairness rate by 1.58/h. C's 0.7286 s learner gap narrowly exceeded the 0.7273 s cutoff. Both refined models survived. AI V3.1-B uses 95 inputs and 124,038 parameters versus 177 and 145,030 in AI V3.1-C, so the compact model wins the tie break. The selected family keeps both learner seeds. This is a practical recommendation under explicit tolerances, not a claim of statistical superiority. C's borderline exclusion, the small number of demand clusters and only two initializations warrant caution. Confidence intervals are descriptive and unadjusted for multiple contrasts and post-selection.

The separate interleaved timing probe rotated all eight checkpoints on identical development inputs, one Torch thread, 32 warm-ups and 1,024 measured calls per model. AI V3.1-B means were 527.12/526.91 µs (P95 805.84/811.02) versus 538.01/532.46 µs (P95 848.01/838.02) for AI V3.1-C. Timing varies with concurrent work. Parameter and sensor requirements are a clearer distinction than the small measured speed difference.

**Next step.** Retain the original models as comparators. Independently qualify the 95-input candidate under a broader timing ablation and longer detector outages before any proposed live dashboard integration or RL fine-tuning. Do not treat a shadow disagreement as an automatic correction. Use new development demand for future design decisions and keep final evaluation sealed. This study stops after one aggregation round.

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


# Phase 4.1 · JunctionIQ Gymnasium environment

The environment advances a single offline SUMO intersection. It contains no model, learning loop, replay buffer or dashboard dependency. Python 3.13.2, Gymnasium 1.4.0, NumPy 2.5.5, SUMO and TraCI 1.29.0 were used on Windows.

The separate [Phase 4.4.3 expert dataset](expert_demonstrations.md) uses this unchanged 95-value format as its base. Experimental sensor-v1 adds 82 values only in the offline loader. Existing Gymnasium spaces and checkpoints remain unchanged.

[AI V3 — Expert Guided](expert_guided_ai.md) uses the offline Runner and the same supervisor. It has its own supervised checkpoints and no changes to the Gymnasium interface.

## Run from the repository root

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
& $py scripts/check_environment.py
& $py -m junctioniq.environment --scenario heavy --seed 42 --duration 120
& $py -m junctioniq.environment --scenario balanced --seed 123 --duration 300 --gui
& $py -m pytest tests/test_rl_environment.py -q
& $py -m benchmarks.environment --workers 4
& $py -m benchmarks.environment_speed
```

The demo samples uniformly from legal actions. Use the existing SUMO tools directory described in the [README](../README.md). The optional human mode launches SUMO-GUI. SUMO draws as TraCI advances, so render() requires no extra work. Run speed measurements alone.

```python
from junctioniq.environment import JunctionEnv

with JunctionEnv(interval=1) as env:
    env.action_space.seed(42)
    x, info = env.reset(seed=42, options={"scenario": "heavy", "duration": 900})
    while True:
        a = env.action_space.sample(mask=info["action_mask"])
        x, reward, terminated, truncated, info = env.step(a)
        if info["discard"]:
            raise RuntimeError(info["reason"])
        if terminated or truncated:
            break
```

## Ownership and time

1. Reset closes any previous child, builds the extended-network demand with the existing 13-profile generator and starts a fresh Runner, supervisor, policy, encoder and cost ledger. Each environment owns one TraCI connection. No simulator is launched per action. Use a context manager for early exits.
2. Reset returns time zero with only HOLD. The first step accumulates the initial north minimum green, usually 10 s. This keeps the initial delay in the episode. Later proposals occur at global multiples of the configured interval (a positive multiple of 0.5 s) during eligible green. Even a single option has a defined mask.
3. Runner advances SUMO by 0.5 s, reads the **executed** signal, samples public detectors and updates episode accounting. On a decision boundary, external stepping pauses before the supervisor tick. No further motion is possible until resume. The caller observes the sample at time t and the submitted action enters the tick at exactly t. For example a legal change at 10 s starts yellow at 10 s. No interval is rewritten.
4. The existing [supervisor](controller_design.md) validates every half-second. The 10 s minimum, competing cap of 45 s, 3 s yellow, at least 6 s all-red, verified rear clearance, 90 s demand-bearing red target and timeout are unchanged. At intermediate boundaries it can override the policy, even between proposal epochs. After a switch the environment integrates yellow, all-red, any extension and the next minimum green in the same transition. Standard switches span at least 19 s. An unforced HOLD normally spans 1 s. Monitoring and cost accrual continue on every tick.
5. The default 900 s horizon is an external **truncation**. Empty gaps do not end the run. Preserve the final vector, mask and bootstrap flag before reset. At eligible horizon boundaries the returned vector precedes the final bookkeeping proposal, which runs through the standard controller to complete the supervisor ledger without moving traffic. At a horizon inside a locked interval the final mask contains only HOLD. For a continuing task, account for this forced continuation. Avoid treating that boundary as a free green decision. Set `finish_on_empty=True` for a finite workload that **terminates** when the final departure is past and SUMO expects no more vehicles. A genuine completion disables bootstrapping even when coincident with the limit.
6. A detected transport error or supervisor fault closes the child and truncates with `discard=True`, `bootstrap=False` and zero placeholders. Drop this incomplete transition. Setup errors and unexpected exceptions propagate after cleanup. Out-of-space input is rejected before simulation advances. A closed episode requires reset.

### Actions and masking

Discrete(5) follows the existing Action enum. The mask is an int8 vector in the same order, returned in reset and step info.

| Index | Proposal |
| --- | --- |
| 0 | HOLD |
| 1 | REQUEST_NORTH |
| 2 | REQUEST_EAST |
| 3 | REQUEST_SOUTH |
| 4 | REQUEST_WEST |

At a pending green, Engine.legal_green dry-runs the **current** boundary with HOLD on an isolated copy of the service ledger, counters and logs. It uses the same order-feasibility and deadline code as execution. No policy callback, clearance query, simulator step or future demand is involved. Remove the duplicate current-side request. No competition leaves HOLD. An urgent reservation can leave only the required rival. Outside a proposal boundary HOLD represents waiting. A sensor failure leaves the safety fallback in charge.

A masked in-range proposal still passes through the supervisor, which can reject, redirect or force a transition. A request for the current side cannot restart green. Info includes requested and immediately executed indices, mask validity, reason, override records during the elapsed interval, intervention flag, time_s and elapsed_s. A later override can therefore coexist with an initially accepted HOLD. Mask validity differs from the supervisor accepting a redundant same-side request.

## Numerical contract

The flat Box contains **95 float32 values**. The four 21-value blocks start at offsets 0, 21, 42 and 63 for north, east, south and west. Within each block divide raw values by the following constants and clip to [0,1], except signed growth in [-1,1]. The exact names are exported as `junctioniq.environment.NAMES`.

| Offset | Quantity | Divisor and units |
| --- | --- | --- |
| 0–2 | Lane vehicle counts in order 0, 1, 2 | 20 vehicles per lane |
| 3–5 | Stopped counts in the same order | 20 vehicles per lane |
| 6 | Furthest stopped rear | 100 m |
| 7 | Mean speed | 16 m/s |
| 8, 9 | Mean and maximum observed waiting | 90, 180 s |
| 10 | Entry rate, trailing 30 s or available prefix | 3600 vehicles/hour |
| 11 | Queue growth over up to 10 s | 2 vehicles/s |
| 12 | Presence within 15 m | 1 |
| 13 | Front entries per second over up to 10 s | 3 vehicles/s |
| 14 | Stopped rear reaches 90% of coverage | 1 |
| 15 | Continuous saturation | 90 s |
| 16 | Time since observed green | 90 s |
| 17 | Continuous observed demand | 900 s |
| 18 | Remaining flexibility, 90 minus observed demand-bearing red | 90 s |
| 19 | Last observed end-of-green queue on this approach | 60 vehicles |
| 20 | Block available | 1 |

Indices 84–87 encode green N/E/S/W, 88–91 yellow in the same order and 92 all-red, including extended clearance. Index 93 is elapsed phase seconds divided by 45. Index 94 is remaining mandatory seconds divided by 10. The two global times use the sampled signal. Only the active color indicator is set. No clock, horizon, scenario, seed, route, identity, full-network queue, pending insertion or internal clearance reading enters the vector. Supply only this vector and the legal mask to inference.

The 100 m detector allows about twenty 5 m footprints per lane. Mixed traffic can exceed this reference. Speed includes margin over 50 km/h. Rate and growth references describe one arrival per second, a change of two queued vehicles per second, and one crossing per lane per second. Time references use the service target, twice that target and the standard episode length. Counts sum to approach totals. Temporal rates, durations and the last green residual provide a compact alternative to frame stacking. Residual is historical evidence and can be stale. It cannot identify repeated vehicle-level misses. If an approach is flagged missing, lacks required detector groups or has nonfinite measurements, its entire block is zero including availability. Undefined last-event timestamps are omitted. Future vision adapters must supply the same public aggregate fields, units and flags. Missing critical signal timing cannot be safely inferred.

## Cost and information boundary

At half-second sample t, use the [existing episode population](metrics.md). Let W(t) be cumulative stopped vehicle-seconds of inserted vehicles including those already gone. SUMO speed below 0.1 m/s accrues 0.5 s except on the insertion sample. Let I(t) equal the sum of realized insertion delays **plus** the current age of each scheduled vehicle actually pending. All balances start at zero.

```text
D(t) = W(t) + I(t)
reward(t,u) = -((W(u)-W(t)) + (I(u)-I(t))) / scale
zone_reward(t,u) = -sum over half-steps in (t,u] of (0.5 * observed queue) / scale
```

Default scale is 100 vehicle-seconds per reward unit. A vehicle pending for one second and then inserted transfers that second from outstanding to realized delay. The combined balance is unchanged. Movement cannot erase a previous stop. Nonfinite or decreasing balances raise an error. No positive throughput bonus, separate switch charge or phase restart credit is used. Transition time already delays vehicles. Delay is summed, never averaged by transition length. With equal exogenous demand, maximizing undiscounted return minimizes delay per due vehicle. Absolute returns across different demand volumes are not comparable as per-vehicle rankings.

Use `JunctionEnv(reward=Reward(observed_only=True, scale=100))` for the detector queue integral. This proxy counts visible stationary samples, including first observations, and misses upstream stops and insertion delay. The default objective uses privileged accounting **only for training and evaluation**. Component info reports stopped_s, insertion_s, zone_s and selected cost_s in vehicle-seconds even in proxy mode. Keep info diagnostics, simulation objects and the scalar reward out of policy features.

## Seed protocol and reproducibility

Use 42 and 123 for development. Explicit Gym seeds map modulo 2³¹ to SUMO. None draws from the two development values via Gym's generator. Seed the action sampler separately. Gym's checker also exercises its own reset seeds, including 456, for API checks only. For future work allocate training seeds 10000–19999 and validation seeds 20000–20999 as a proposed convention. Keep final Phase 5 seeds disjoint, undisclosed and unused until evaluation. No training or validation split has been sampled. Demand XML is generated before selecting any actions and checked by SHA-256 across each matched group.

## Validation results

The five profiles below used both development seeds at 900 s, with no warm-up or drain. The 70 Gymnasium episodes produced 12,610 transitions and 126,000 SUMO ticks. Compare each episode to a separate direct Runner. For HOLD, first legal by ascending index and uniform random legal, replay the exact time-indexed requests. HOLD deliberately keeps requesting even when masked. The other two use the pre-action mask. The four controller references use fresh registry policies and their own cadence (5 s for cyclic, actuated and adaptive, 1 s for saturation). They receive the public structured observation at eligible boundaries. During skipped intervals the same policy instance still receives its regular callbacks through Engine. These equivalence checks do not reconstruct scripted controllers from compressed vectors.

All 70 demand hashes, episode summaries and complete supervisor transition sequences agreed with their matched runs. All runs passed collision, teleport, accounting, fallback, clearance and avoidable service violation checks. A separate rerun of the five existing main arms across all 13 profiles matched 650 Phase 3.5 archive rows including the four directions, excluding computation timing. All 22 Phase 3.1 cases matched apart from timing.

### Mean inclusive delay per due vehicle in seconds

| Profile | hold | first | random | V2 — Smart Cyclic | V3 — Traffic Responsive | V4 — Adaptive Priority | V5 — Congestion Aware |
| --- | --- | --- | --- | --- | --- | --- | --- |
| balanced | 38.601 | 35.76 | 34.729 | 35.168 | 33.388 | 27.755 | 27.755 |
| heavy | 118.342 | 121.293 | 150.154 | 117.026 | 116.412 | 125.119 | 110.952 |
| near_saturation | 57.464 | 55.63 | 80.679 | 50.369 | 56.686 | 58.562 | 50.922 |
| directional_imbalance | 84.775 | 86.686 | 91.983 | 73.751 | 32.923 | 35.165 | 35.165 |
| uturn_heavy | 85.904 | 89.265 | 103.719 | 86.351 | 84.606 | 84.483 | 83.54 |


### Mean undiscounted return at scale 100

| Profile | hold | first | random | V2 — Smart Cyclic | V3 — Traffic Responsive | V4 — Adaptive Priority | V5 — Congestion Aware |
| --- | --- | --- | --- | --- | --- | --- | --- |
| balanced | -119.665 | -110.178 | -107.49 | -108.515 | -103.308 | -85.73 | -85.73 |
| heavy | -1101.798 | -1129.283 | -1397.972 | -1089.528 | -1083.832 | -1164.87 | -1032.973 |
| near_saturation | -311.558 | -301.64 | -437.195 | -273.038 | -307.267 | -317.418 | -276.06 |
| directional_imbalance | -302.113 | -309.09 | -329.245 | -264.19 | -117.243 | -125.86 | -125.86 |
| uturn_heavy | -347.43 | -360.603 | -418.715 | -348.743 | -342.168 | -340.877 | -337.272 |


For every episode the unscaled cost matched inclusive delay to within 0.000001 vehicle-seconds. In each of the ten matched groups, descending reward and ascending demand-normalized delay had identical rankings. Heavy seed 42 adaptive included 10,345.5 realized and 12,407 outstanding insertion seconds within 114,917.5 total vehicle-seconds. The reward retained both portions.

### Why other penalties remain diagnostics

Across the 204 within-case, within-seed policy pairs with different costs, the zone integral reversed 16 orderings. Maximum cumulative wait moved against the preferred delay ranking 47 times and P95 did so 28 times. For heavy seed 42, saturation lowered mean delay from 113.01 to 109.83 s relative to actuation but increased maximum wait from 389.5 to 432.5 s.

As a sensitivity check, compare the four native-cadence scripted arms in the matched [Phase 3.5 tables](saturation_research.md). Among 56 pairs with different delays, the lower-delay arm had more vehicles over 180 stopped seconds in seven, higher maximum demand red in 17, more summed end-of-green detector queue in 13 and more completed green phases in 28. These are descriptive conflicts, not causal estimates. The residual proxy can count a vehicle more than once. A per-switch charge could discourage useful handovers, and time spent in clearance already affects delay. Keep the independent deadline constraint and report individual outcomes separately. A future fairness study should prespecify its tradeoff before changing the reward.

### Clipping audit

Each feature was measured on 12,680 vectors including reset and horizon. All unlisted features had zero clipping. Values below are percentages of vectors, so policies with more decisions contribute more samples. An initial 90 s scale for continuous demand clipped 49.27 to 65.25 percent by approach, since demand can persist across many services. The final 900 s reference eliminated this clipping on the repeated development matrix. The deadline feature retains its own 90 s scale.

| Feature (%) | North | East | South | West |
| --- | --- | --- | --- | --- |
| count2 | 0.0394 | 0.0 | 0.0 | 0.0 |
| growth | 1.8139 | 0.7729 | 0.8044 | 0.4416 |
| saturated_time | 0.0789 | 0.0946 | 0.1104 | 0.0237 |
| since_service | 1.3486 | 1.9637 | 1.7666 | 0.8833 |

## Environment performance

One sequential seed 42 random-legal episode per mode and profile, 900 simulated seconds each. Each pair had identical summary, transition trace and cost. Lean uses ordinary observation subscriptions without analytics or visualization. Full adds visual subscriptions, snapshot preparation, chart history and detailed analytics. Neither renders a browser or trains a model. Both retain subscriptions for physical clearance, episode accounting and every supervisor tick.

Each measurement has a fresh Python worker. Startup covers construction and first reset after imports. The measured episode begins with a second reset including teardown of the first child. Wall time covers that reset, sampling, stepping and automatic close. Rates include those costs. Ticks are 0.5 s simulator steps. Decisions count returned Gym transitions including the initial locked interval and single-legal-action states. Simulation rate is simulated seconds per wall second. Exchange time measures the TraCI 1.29.0 request/response function after reset, including SUMO computation and socket waits. The private timing hook is benchmark-only.

| Profile | Mode | transitions | startup_s | reset_s | wall_s | ticks_s | decisions_s | simulation_rate | exchange_s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| balanced | lean | 84.0 | 0.716 | 0.612 | 2.209 | 814.793 | 38.024 | 407.397 | 0.576 |
| balanced | full | 84.0 | 0.719 | 0.6 | 3.311 | 543.578 | 25.367 | 271.789 | 0.817 |
| heavy | lean | 77.0 | 0.727 | 0.621 | 6.232 | 288.82 | 12.355 | 144.41 | 2.234 |
| heavy | full | 77.0 | 0.714 | 0.623 | 11.714 | 153.663 | 6.573 | 76.832 | 3.456 |
| near_saturation | lean | 81.0 | 0.741 | 0.606 | 3.72 | 483.917 | 21.776 | 241.958 | 1.218 |
| near_saturation | full | 81.0 | 0.707 | 0.637 | 6.219 | 289.444 | 13.025 | 144.722 | 1.72 |
| directional_imbalance | lean | 74.0 | 0.812 | 0.605 | 2.945 | 611.152 | 25.125 | 305.576 | 0.886 |
| directional_imbalance | full | 74.0 | 0.81 | 0.602 | 4.964 | 362.636 | 14.908 | 181.318 | 1.344 |
| uturn_heavy | lean | 81.0 | 0.705 | 0.607 | 3.437 | 523.654 | 23.564 | 261.827 | 1.089 |
| uturn_heavy | full | 81.0 | 0.709 | 0.61 | 6.059 | 297.055 | 13.367 | 148.528 | 1.67 |


Encoding and mask preview are mean microseconds per returned observation including reset. Reward ledger sampling and supervisor processing are mean microseconds per simulator tick. Windows high-water working sets include native allocations in the Python process. SUMO peak is sampled immediately before teardown. Platforms without these counters leave memory fields empty.

| Profile | Mode | encode_us | reward_us | safety_us | preview_us | python_mib | sumo_mib |
| --- | --- | --- | --- | --- | --- | --- | --- |
| balanced | lean | 82.424 | 5.441 | 103.014 | 141.642 | 50.93 | 28.85 |
| balanced | full | 85.276 | 6.46 | 108.215 | 149.731 | 55.43 | 28.94 |
| heavy | lean | 88.956 | 14.492 | 112.004 | 160.612 | 52.59 | 30.29 |
| heavy | full | 97.791 | 18.182 | 117.749 | 176.858 | 58.25 | 30.39 |
| near_saturation | lean | 84.957 | 8.224 | 110.847 | 157.38 | 51.5 | 29.0 |
| near_saturation | full | 87.789 | 8.736 | 108.352 | 156.168 | 57.64 | 28.89 |
| directional_imbalance | lean | 85.615 | 7.354 | 103.819 | 153.729 | 51.29 | 28.78 |
| directional_imbalance | full | 89.34 | 8.632 | 109.583 | 155.112 | 55.84 | 28.82 |
| uturn_heavy | lean | 86.072 | 6.631 | 106.825 | 151.93 | 51.42 | 28.98 |
| uturn_heavy | full | 89.966 | 8.575 | 111.605 | 160.385 | 57.36 | 28.86 |


The five lean episodes took 18.54 s versus 32.27 s with instrumentation, a 42.5% reduction. Lean request/response time summed to 6.00 s versus 3.05 s for resets. On heavy it took 2.23 s versus 0.62 s. Balanced was close to even. Overall repeated communication and simulation cost more than starting processes. Local subscription decoding, accounting and other Python work also remain substantial.

### Environment-only estimates

Divide target transitions by the pooled rate of 397 transitions per five episodes. For the measured mix the rates were 21.41/s lean and 12.30/s full.

| Transitions | Lean hours | Full hours |
| --- | ---: | ---: |
| 100,000 | 1.30 | 2.26 |
| 500,000 | 6.49 | 11.29 |
| 1,000,000 | 12.97 | 22.58 |

These are single-worker estimates for this machine and action distribution. Frequent switching consumes long forced intervals, reducing the number of transitions per episode. Learned or more patient policies may have very different rates. These measurements exclude neural inference, gradients, replay, evaluation and checkpoint I/O. No training duration beyond the simulation component was measured.

## DQN integration and limits

[AI V1 — DQN](dqn_phase43.md), [AI V2 — Double DQN](double_dqn_phase441.md) and [AI V2.1 — Double DQN Exact](ddqn_phase442.md) use the same proposal and timing contract. The legal-HOLD reference selects the first valid action in index order. This differs from the earlier unmasked HOLD diagnostic.

[Phase 4.2](dqn_training.md) adds two opt-in constructor settings. `interval_gamma` weights each half-second reward from the beginning of the returned interval and retains the undiscounted value in info. `stop_at_locked_limit=True` disables bootstrapping at truncated boundaries without an eligible proposal. Both settings default to the original Phase 4.1 behavior.

Store current and next masks with the corresponding states, action, cost-derived reward, elapsed seconds and terminal flags. Exclude invalid actions from exploration and next-state maximization. Use the final observation before reset for bootstrappable time limits. For a discount per simulated second, the continuation factor is gamma raised to elapsed_s. The default reward is an undiscounted interval sum. Never train on discarded failure placeholders. Record overrides so that supervisor decisions remain distinguishable from agent requests.

The 100 m view remains partially observable. Residual counts cannot distinguish vehicles, a single unserved lane may remain hidden, and numerical clipping still merges extreme cases. Learned performance, camera noise, alternative networks and generalization to unseen seeds remain untested. The environment is simulation-only.

Generated files under `outputs/environment/` are local. The validation command writes `validation.csv` and `clipping.csv`. The performance command writes `speed.csv`. Detailed results use the existing metric and demand definitions from the [saturation study](saturation_research.md).

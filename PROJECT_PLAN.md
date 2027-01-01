# JunctionIQ roadmap

The planned controller evaluation through Phase 5 is complete. The [live dashboard](docs/dashboard.md) consumes the [local simulation backend](docs/backend.md) over REST and WebSockets. Keep route intentions and scheduled arrivals outside controller observations. Seeds 513701–513720 are now spent evaluation data.

| Phase | Scope | Evidence to review |
| --- | --- | --- |
| 0 | Environment preparation | Local tools, dependency checks and disposable TraCI run |
| 1 | SUMO intersection and simulation | One four-way left-hand junction, validated movements, seeded demand and repeatable headless run |
| 2.1 | Real-time backend | Single SUMO worker, multi-client WebSockets, REST controls and matched direct runs |
| 2.2.1 | Interactive live dashboard | React and PixiJS, shared controls, signal timing, queue and crossing metrics |
| 2.2.2 | Detailed analytics | Step-level records, live inspection, charts, demand edits and [fixed-time measurements](docs/metrics.md) |
| 2.2.3 | Dashboard polish and fairness | Expanded workspace, opt-in overlays, scoped reads, missed greens, approach residence, pending time and matched integration validation |
| 3.1 | Signal safety and service deadlines | [Independent state machine](docs/controller_design.md), scripted policies and [SUMO validation](docs/safety_validation.md) |
| 3.2 | V3 — Traffic Responsive | [Detector history, gap timing and matched results](docs/vehicle_actuated.md) |
| 3.3 | V4 — Adaptive Priority | [Aggregate discharge, deadline priority, component removal and matched results](docs/adaptive_controller.md) |
| 3.4 | Live controller integration | [Decisions, supervision, paired simulations and benchmark explorer](docs/dashboard.md) with [versioned endpoints](docs/backend.md) |
| 3.5 | V5 — Congestion Aware | [Matched replays, detector contrasts and experimental service budgets](docs/saturation_research.md) |
| 4.1 | RL environment | [Gymnasium interface, reward validation, equivalence and performance](docs/rl_environment.md) |
| 4.2 | AI V1 — DQN | [Masked learner, replay, checkpoints, short validation and hardware comparison](docs/dqn_training.md) |
| 4.3 | Initial DQN training | [Parallel collection, fairness investigation and matched validation](docs/dqn_phase43.md) |
| 4.4.1 | AI V2 — Double DQN | [Matched HOLD diagnostics, replay, legal-HOLD and paired deviations](docs/double_dqn_phase441.md) |
| 4.4.2 | AI V2.1 — Double DQN Exact | [Exact interval returns, matched comparison and V5 expert feasibility](docs/ddqn_phase442.md) |
| 4.4.3 | V5 demonstrations and observation audit | [Causal sensor features, disjoint labels and ambiguity measurements](docs/expert_demonstrations.md) |
| 4.4.4 | AI V3 — Expert Guided | [Six behavioral cloning fits, closed-loop validation and exposure diagnostics](docs/expert_guided_ai.md) |
| 4.4.5 | AI V3 robustness and controlled aggregation | [Matched uncertainty, scheduling ablation, counterfactuals and one supervised refinement round](docs/expert_guided_refinement.md) |
| 4.4.6 | Independent decision timing and qualification | [Frozen B-123 qualification, paired intervals and regression gates](docs/independent_qualification.md) |
| 4.5 | Live AI dashboard integration | [Frozen B-123, independent reviews, diagnostics and synchronized comparison](docs/dashboard.md#restore-the-qualified-model) |
| 4 (remaining) | Reinforcement learning | Future full-scale experiments through the same safety layer |
| 5 | Controller comparison and evaluation | [Frozen independent evaluation, paired intervals and full results](docs/final_evaluation.md) |
| UI | Dashboard organization | Resizable simulation sidebar, live pair differences and final results overview |
| 6 | Computer vision integration | Prerecorded traffic observations validated against the common schema |
| 7 | Traffic demand replay and robustness testing | Repeatable replay, demand shifts and missing observations |
| 8 | Documentation and finalization | Fresh setup, reproducible demonstration, limitations and final report |

## Phase 3 priorities

The native fixed-time baseline remains the comparison arm. Future policies may use the public observation and propose actions only. Retain transition checks, clearance fault handling and service reservations when testing adaptive green extension and waiting-time priority. Evaluate service by approach and outcomes by vehicle separately. Keep Phase 2 monitoring thresholds independent of service deadlines.

## Planned layout

Create directories as work reaches them.

```text
junctioniq/
    simulation/    SUMO lifecycle and state
    controllers/   policy decisions
    safety/        transition validation
    environment/   Gymnasium interface
    vision/        video observations
    api/           live data transport
    common/        shared contracts
frontend/          React application
scenarios/         network, route and SUMO configuration sources
training/          headless experiments
evaluation/        metrics and comparisons
tests/             automated checks
docs/              design and user guides
config/            reproducible settings
scripts/           setup and verification
```

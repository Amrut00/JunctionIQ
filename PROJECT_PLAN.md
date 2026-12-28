# JunctionIQ roadmap

Phases 0 through 2.2.1 are complete. The [live dashboard](docs/dashboard.md) consumes the [local simulation backend](docs/backend.md) over REST and WebSockets. Keep route intentions and scheduled arrivals outside controller observations. Reserve unseen seeds for Phase 5.

| Phase | Scope | Evidence to review |
| --- | --- | --- |
| 0 | Environment preparation | Local tools, dependency checks and disposable TraCI run |
| 1 | SUMO intersection and simulation | One four-way left-hand junction, validated movements, seeded demand and repeatable headless run |
| 2.1 | Real-time backend | Single SUMO worker, multi-client WebSockets, REST controls and matched direct runs |
| 2.2.1 | Interactive live dashboard | React and PixiJS, shared controls, signal timing, queue and crossing metrics |
| 2.2.2 | Detailed analytics | Planned expansion of the live analytics sidebar |
| 3 | Baseline controllers and signal safety | Fixed-time and adaptive rules with tested deterministic transitions |
| 4 | Reinforcement learning | Gymnasium contract tests and seeded headless DQN training through the same safety layer |
| 5 | Controller comparison and evaluation | Matched scenarios and seeds, metric definitions and variability across runs |
| 6 | Computer vision integration | Prerecorded traffic observations validated against the common schema |
| 7 | Traffic demand replay and robustness testing | Repeatable replay, demand shifts and missing observations |
| 8 | Documentation and finalization | Fresh setup, reproducible demonstration, limitations and final report |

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

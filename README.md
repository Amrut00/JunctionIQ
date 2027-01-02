# JunctionIQ

**An interactive traffic signal simulator for a four-way, left-hand-traffic junction.** Run SUMO locally, watch queues form and compare how six controllers serve the same vehicles. The dashboard connects individual decisions to their consequences for waiting time, throughput and fairness.

![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB) ![SUMO 1.29](https://img.shields.io/badge/SUMO-1.29-287D45) ![FastAPI](https://img.shields.io/badge/FastAPI-009688) ![React and TypeScript](https://img.shields.io/badge/React-TypeScript-3178C6)

## Key features

- **Simulation** · Explore rush hours, directional imbalance, sudden surges and U-turns. Pause, step or accelerate playback, change arrivals and inspect individual vehicles.
- **Decisions** · Follow a proposed action through the safety supervisor. Inspect legal moves, minimum intervals, overrides and the AI model’s masked scores.
- **Compare** · Run two independent simulations in lockstep. A shared route hash verifies that both receive identical demand.
- **Benchmarks** · Explore published results by scenario and approach. Compare queues, crossing rates, waiting distributions and confidence intervals without rerunning experiments.

## How it works

We built custom controllers that respond to vehicle presence, queue pressure and congestion. The strongest rule-based controller, V5, supplied demonstrations for expert-guided imitation learning. The deployed neural network uses 95 sensor features to decide whether to hold or switch, then selects a legal destination. It reviews each eligible simulated second independently of V5.

```mermaid
flowchart LR
    A[Seeded demand] --> B[SUMO]
    B --> C[Detector history]
    C --> D[Rule or neural policy]
    D --> E[Safety supervisor]
    E --> B
    B --> F[FastAPI and WebSocket]
    E --> F
    F --> G[React and PixiJS dashboard]
```

The supervisor enforces timing, clearance and service constraints for the five controlled policies. Fixed Timer uses SUMO’s native signal program.

## Quick start

Follow the [Windows installation and launch guide](USAGE.md#installation), then open the dashboard at `http://127.0.0.1:5173`. Choose **Heavy**, seed **42**, and run Fixed Timer alongside Congestion Aware in Compare. Watch how the queue and crossing charts change during a green extension.

All five conventional controllers and the published results work after setup. For live AI, [Download AI Model](https://github.com/Amrut00/JunctionIQ/releases/tag/model-v1.0.0) and follow the [PowerShell instructions](USAGE.md#optional-ai) to install CPU PyTorch and verify B-123.

## Measured results

The independent evaluation covered **1,560 validated simulations**, or **390 simulated traffic hours**, using **20 previously unseen demand seeds**. Rankings use mean inclusive delay per due vehicle across ten equally weighted primary scenarios. Three diagnostics were evaluated separately.

| Controller | Delay (s) | Throughput (vehicles/h) | P95 cumulative wait (s) |
|---|---:|---:|---:|
| AI V3.1-B — Expert Guided | **44.07** | **1,336.32** | **114.68** |
| V5 — Congestion Aware | 46.26 | 1,331.96 | 119.58 |
| V4 — Adaptive Priority | 48.77 | 1,311.30 | 124.98 |
| V3 — Traffic Responsive | 49.34 | 1,326.10 | 125.05 |
| V2 — Smart Cyclic | 58.29 | 1,301.76 | 154.14 |
| V1 — Fixed Timer | 59.92 | 1,294.52 | 158.56 |

AI had the lowest average delay in all ten primary scenarios. Mean delay was **26.45% lower than Fixed Timer** and **4.73% lower than V5**. CPU inference averaged **0.465 ms** per primary decision requiring a neural call.

These measurements describe one simulated junction. AI lost 51 of 200 primary cases to V5. One Fixed Timer release failed the geometric clearance check. No supervised release did.

## Future scope

Evaluate other junction geometries and test how noisy detector observations affect service fairness. JunctionIQ is an offline academic simulator with no connection to public signals.

[Usage](USAGE.md) · [Development history](PROGRESS.md) · [Evaluation methodology](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/final_evaluation.md) · [Full results](https://github.com/Amrut00/JunctionIQ/blob/b806983696df4c1d1960341dfd16e041fda7316f/docs/final_tables.md) · [Research archive](https://github.com/Amrut00/JunctionIQ/tree/b806983696df4c1d1960341dfd16e041fda7316f)

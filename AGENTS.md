# JunctionIQ engineering guidance

Build an offline academic traffic simulation. Never connect to public signal infrastructure. Use free local tools and avoid paid services, mandatory cloud APIs and unnecessary dependencies.

## Work in phases

Read PROJECT_PLAN.md and PROGRESS.md before editing. Inspect Git status and preserve user changes. Implement only the requested phase. Create modules when needed. Update PROGRESS.md after significant milestones with commands, measured results, issues and next steps.

## GitHub workflow

For each phase, inspect the current branch, status, latest commit and remote before editing. Keep repository documentation synchronized. Run relevant automated tests before committing. Review the working tree and staged diff, select only related changes and preserve existing user work. Never commit credentials, environments, datasets, generated traffic outputs or unnecessary binaries.

Commit completed, validated work with a meaningful Conventional Commit message. Push to the project's existing branch on https://github.com/Amrut00/JunctionIQ.git. Never force-push or overwrite unrelated changes. If histories diverge, reconcile them without losing work before publishing. Verify the remote branch hash against HEAD after pushing. Report the full commit hash, branch and final Git status.

## Boundaries

- Keep TraCI lifecycle and simulation time in simulation. Keep camera processing in vision. Define observation fields, units and missing-data semantics in common. Controllers must work with either source.
- Controllers request actions. Only the deterministic safety layer may authorize phase changes. Enforce compatible movements, minimum durations, yellow and clearance intervals. Handle invalid requests deterministically. Test transition sequences and boundary times for every controller.
- Keep training headless and independent of API clients and rendering speed. Stream real simulation snapshots to the dashboard. Keep benchmark logic separate from training.

## Quality and evidence

Use readable, typed Python interfaces, snake_case functions, PascalCase classes and explicit units. Prefer pathlib, context managers and bounded subprocess cleanup. Use the project interpreter and matching SUMO, traci and sumolib releases.

Run the README checks and add focused pytest cases for changed behavior, including failures. Use disposable integration resources. Record seeds, versions, scenario inputs, demand, warm-up, duration and metric definitions for experiments. Compare controllers on matched inputs. Never invent results or describe unrun checks as passing. Keep source scenarios under version control. Exclude secrets, datasets, generated outputs, binaries and checkpoints.

# Phase 3.1 · Signal safety in the offline SUMO experiment

## Entry points and ownership

The production API, dashboard and Runner default to the native static program. Its initial north green, phase order, durations and link definitions are untouched. It is the comparison arm and bypasses the experimental supervisor. [Vehicle actuation](vehicle_actuated.md) and [pressure and delay](adaptive_controller.md) can be selected in the [local simulation dashboard](dashboard.md). Each controller change starts a fresh generation.

For controlled tests the owner constructs an extended Runner with a **factory** returning a fresh policy on each launch, reset or scenario change. It must implement the Controller protocol. Only the runner and its private simulation adapter use TraCI. The synchronous policy receives a copy of a public Observation. The policy cannot authorize a transition. This interface assumes trusted, terminating Python code. It does not sandbox hostile plugins or interrupt a hung function.

```python
from junctioniq.controllers import Action
from junctioniq.safety import Timing
from junctioniq.simulation.runner import Runner

class HoldTest:
    name = "script-hold"

    def decide(self, observation):
        return Action.HOLD

with Runner(network="extended", scenario="heavy", seed=42,
            controller_factory=HoldTest, timing=Timing(), analytics=True) as run:
    run.step(360)
    report = run.analytics.records.report(run.analytics)
    print(report["control"]["counts"])
    print(report["control"]["transitions"][:3])
```

HOLD and REQUEST_NORTH, REQUEST_EAST, REQUEST_SOUTH and REQUEST_WEST are enum proposals. Repeating the current green leaves its clock intact. A cross-approach request starts yellow only if eligible. Requests during transitions are rejected and never queued. At release the reserved destination is checked against current demand and feasibility.

The worker samples the interval that just ran, validates its signal, updates accounting, evaluates the next interval and writes a changed state before another step. Every 0.5 s is a safety boundary. Normal decisions occur at multiples of 5 s, first at 5 s. The engine rejects unsolicited off-grid proposals. Mandatory transitions and deadline interventions continue between policy calls. Wall-clock measurements never drive decisions.

The [Gymnasium environment](rl_environment.md) can pause Runner after observation and before the policy tick. A preview uses an isolated copy of supervisor state and a HOLD proposal to obtain legal destinations. Resume applies the external request at that same boundary. Normal Runner calls continue to use the configured policy.

## Observation and clearance boundaries

The [common schema](../junctioniq/common/observations.py) contains time, source, validity, missing directions, counts, queues, extent, observed waits, rates, speeds and signal timing. The default detector covers the last 100 m. Aggregate vehicle presence is sufficient for the supervisor. The policy receives no vehicle IDs, future arrivals, intentions, destinations, full-lane truth, event plans, reward, reports or outcomes. The independent service ledger stays with the supervisor.

The adapter uses the validated network XML movement map, checks live link ownership and builds one complete state string. All controlled links from one approach receive G, then y, with every other signal r. This includes the shared right/U-turn lane. Index order is discovered during launch. Controlled runs use SUMO's persistent online state and verify its readback after each write, before stepping and via the executed subscription. Mismatch commands red and aborts the run. A transport failure propagates through bounded runner cleanup.

|Stage|Rule|
|---|---|
|Green|Start north. Serve at least 10 s. End by 45 s with observed competition, possibly earlier to protect deadlines. Rest indefinitely when unopposed. Competition detected after 45 s starts yellow at that boundary.|
|Yellow|Keep the outgoing side yellow for 3 s. Never reverse to green.|
|All red|Keep every link red for at least 6 s even if empty.|
|Waiting|After the minimum, maintain all red until a complete clearance check succeeds. Track additional elapsed seconds.|
|Fault|After 30 extra seconds without verification, abort in red. No timeout authorizes a handover.|

At release the simulation adapter compares the full junction context ID set to SUMO's active IDs. An internal lane or an outgoing front position shorter than the vehicle length blocks release. This extends the [trajectory audit](../benchmarks/extended.py) to live samples and includes vehicles entering during yellow. Missing or inconsistent IDs, unknown lanes, invalid geometry or a recorded teleport prevent certification. This uses privileged simulation data only within the worker for clearance and diagnostics. It assumes this isolated geometry, complete subscriptions and longitudinal rear projection. It is not a physical swept-area proof. No public signal infrastructure is supported.

## Service history and deadline feasibility

Service is the start of an approach green. The ledger records service count, start/end timestamps, allocated green, elapsed time since the last green ended (from episode origin before first service), red, uninterrupted observed presence, red with demand, remaining budget, overrides and missed targets. Presence persists while a vehicle creeps or other vehicles remain in view. A zero count ends the observed demand episode. Elapsed intervals accrue from first observation without backdating. Yellow counts toward service absence and is excluded from that side's red. This differs from [evaluation queue warnings](metrics.md) which use stopped vehicles across full lanes.

With continuous four-way demand and no extra clearance, a side has three other greens, three other yellows and four all-red intervals before service returns. The shortest red is **3 × (10 + 3) + 4 × 6 = 63 s**. The whole minimum cycle takes 76 s. From green end to next start is 66 s. The 90 s red objective leaves 27 s of slack. Equal greens of 19 s would consume all of that slack. The native 20 s fixed program yields 93 s red under continuous demand and remains unchanged. Timing rejects nonpositive, nonfinite or off-grid values, an incompatible green range, shortened yellow or clearance, and targets below the sustained minimum.

At each green boundary enumerate permutations of competing observed approaches. The earliest first start is remaining minimum green plus yellow plus clearance. Subsequent starts are at least 19 s apart. For each first choice, retain the order minimizing maximum projected lateness. Favor earliest deadlines, breaking ties cyclically after the outgoing approach. A proposed first choice that makes a feasible order impossible is overridden. When another half-second would exhaust feasibility, intervene immediately. At verified release recompute with zero initial delay. An approach already being served gets a fresh red budget after yellow. Its minimum return is covered by the configuration bound. If only the outgoing side still needs service the engine can return to it after full clearance.

Restricting decisions to a five-second grid could round each 19 s service spacing to 20 s or defer a critical transition by up to 4.5 s. Safety checks therefore use the simulation grid, even with a different policy interval. When all orders are late, minimize worst projected lateness. Blocked clearance marks projected individual or simultaneous deficits under the earliest feasible schedule. Crossing the target counts once per continuous demand-red episode. A marked violation is classified as clearance-constrained, an unmarked one as a missed reservation for investigation. These are online diagnostic attributions conditioned on observed demand and mandatory timings, not counterfactual proofs. Incompatible configurations are rejected before an episode. Individual vehicles can remain upstream or miss greens even when approach deadlines are met.

## Fallback and records

Invalid actions, missing decisions and policy exceptions reject the proposal. At the failed decision use cyclic demand service with a nominal 20 s green clamped to the configured bounds. Before then hold. Missing, stale or invalid observations retain the last observed ledger demand and conservatively consider all sides for fallback execution. Valid inputs resume through the same machine. No signal program is reloaded. Minimums, competition caps, reservations and clearance still apply. Exact timing of the nominal fallback depends on the decision grid.

The control report contains configuration, counts, service ledgers, extensions, faults and two bounded 4,096-entry deques exported as lists. Decisions include policy identity, requested and applied action, acceptance, current and resulting stages, requested and reserved destinations, timestamp, legal mask, demand, remaining budgets, candidate order lateness, override, fallback and execution reasons. A null acceptance denotes an autonomous safety tick. HOLD during clearance indicates no new request. Transitions record completed stage durations and reasons. Inspect the retained engine after an exception. Older log entries can roll off while episode counters remain.

## Variable greens

The native runner uses the subscribed next switch at the end of the executed step. Controlled runs use the actual green-to-yellow edge. The missed-green cohort is frozen from the preceding sample, excludes late arrivals and removes vehicles as soon as they leave the approach. Only an executed final green step increments counts, including an exact horizon boundary. Repeated holds do not end a green. Completed service metrics use sampled signals. Controlled visual remaining_s is null. mandatory_remaining_s and next_interval_colors describe the next interval separately from the signal just executed. A future green release time is unknown.

## Reproduction

Run from the Windows repository root with the prepared SUMO environment.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_safety.py tests/test_controlled.py tests/test_equity.py -q
.\.venv\Scripts\python.exe -m benchmarks.preliminary
.\.venv\Scripts\python.exe -m benchmarks.safety
```

The pure tests exercise half-step boundaries, repeated or malformed proposals, detector errors, adversarial policies, tight deadlines, clearance timeout and seeded randomized replay. The adapter tests also inject an unexpected state before stepping, check reset isolation and deliberately stall a bus on an internal lane. [Integration measurements](safety_validation.md) use only development seeds. Reserve unseen evaluation seeds for Phase 5.

## Sources and scope

- [SUMO traffic lights](https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html), [TraCI state changes](https://sumo.dlr.de/docs/TraCI/Change_Traffic_Lights_State.html) and [value retrieval](https://sumo.dlr.de/docs/TraCI/Traffic_Lights_Value_Retrieval.html) inform controlled-link grouping, persistent online states, subscriptions and verification.
- [FHWA Traffic Signal Timing Manual, chapter 5](https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter5.htm) informs the separation of green bounds, yellow and clearance. The numbers here are simulation assumptions based on this project's tests.
- [IIT Bombay, Vehicle Actuated Signals](https://www.civil.iitb.ac.in/tvm/nptel/576_VAS.html) motivates detector and timing interfaces. [Phase 3.2](vehicle_actuated.md) applies passage timing and gap-out under this supervisor.
- [Delay-Based Traffic Signal Control for Throughput Optimality and Fairness at an Isolated Intersection](https://escholarship.org/uc/item/2bz462g4) motivates tracking long service delays separately from queue size. Its delay-weighted scheduling rule and throughput results are not applied here.
- [Throughput-Optimal Scheduling for Multi-Hop Networked Transportation Systems With Switch-Over Delay](https://arxiv.org/abs/1701.03991) motivates accounting for switching cost. Phase 3.3 uses a bounded switching threshold inspired by this principle.
- [Reinforcement Learning Benchmarks for Traffic Signal Control (RESCO)](https://github.com/Pi-Star-Lab/RESCO) motivates reproducible comparisons with controlled observations and matched inputs. No RL environment or policy was implemented.

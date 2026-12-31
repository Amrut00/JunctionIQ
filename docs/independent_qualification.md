# Phase 4.4.6 · Independent decision timing and qualification

**Qualified for future dashboard integration in the offline simulator** — `outputs/imitation445/B-123/best.pt` in independent mode. No activation, training or change to the safety layer. [All measurements](independent_qualification_results.md) include individual and combined results for every scenario. The 654-case benchmark took 504.11 s with eight workers, including input checks and shutdown.

## Decision rule fixed before evaluation

Lock **AI V3.1-B, seed 123** using [prior development results](expert_refinement_results.md#expanded-development). Among safety-clean B checkpoints prefer the lower previous mean inclusive delay, breaking ties by lower worst-direction delay then fewer fairness interventions. B-123 led B-42 on all three (46.935 vs 47.162 s, 56.822 vs 57.093 s and 1.72 vs 3.20/h). No reselection using qualification data.

The primary contrast is independent minus scheduled on ten equally weighted profiles × ten new demand seeds. Average the two initializations within each matched cell first. Bootstrap 10,000 whole demand-seed blocks with replacement (NumPy RNG 446). Preserve all profiles and both arms in each block. Use the percentile 95% interval for the paired mean difference in seconds.

Require ≥1% lower primary delay and an upper interval endpoint strictly below zero. Also require the selected checkpoint's delay to improve. Apply the following maximum adverse changes to both the pooled and selected-checkpoint primary means. Throughput loss ≤0.5%, mean waiting +1 s, P95 +2 s, maximum +5 s, worst-direction delay +1 s, fairness interventions +1/h, and counts above 120/180/300 stopped seconds +1/+0.5/+0.25 vehicles per episode respectively. These engineering limits allow small timing variation and protect the tail. Require zero collisions, teleports, uncleared releases, accounting errors and avoidable service breaches including diagnostics. Any timing gate failure retains scheduled timing. A safety failure blocks qualification. Single, isolated and reversal are separate diagnostics.

## Protocol and reproduction

From the repository root with the original expert manifest, Phase 4.4.5 round metadata and checkpoints present, run the following in PowerShell. The first command skips finished cases. The second verifies their hashes, accounting and signal timing before computing the decision.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m benchmarks.qualification --workers 8
& $py -m benchmarks.qualification_report
& $py -m pytest tests/test_qualification.py tests/test_imitation.py tests/test_refinement.py tests/test_safety.py tests/test_saturation.py tests/test_controlled.py tests/test_equity.py tests/test_catalog.py -q
& $py -m benchmarks.safety
```

Use the same local Python 3.13.2, NumPy 2.5.5, CPU PyTorch 2.11.0 and SUMO/TraCI/sumolib 1.29.0 setup as Phase 4.4.5. The panel uses static demand on the extended junction, 900 simulated seconds without warm-up or drain. Before simulation, screen recorded seed fields in prior output CSV and JSON files and check project references. No recorded use of 20020–20029 was found. No Phase 5 demand is used. Each of 109 XML inputs is generated once and sent to all six arms. The report regenerates and checks SHA-256 values. The 600 primary runs cross ten profiles, ten demand seeds and six arms. Another 54 use single, isolated and reversal on 20020–20022. Diagnostics do not enter performance selection.

| Frozen file under outputs/imitation445 | SHA-256 |
| --- | --- |
| B-42/best.pt | `a42c6d4d44d8738d8b6ae4019e2190127849793cd601ad4570ae41843dd4d7de` |
| B-123/best.pt | `b01402a2c1fc8de274ccf68f94a610b2298bbdea8b6fd70ecd91877e1469412a` |

### What changes

Scheduled inference uses the pre-existing public sensor latch and modulo-five clock. Independent inference tracks base history at 0.5 s, encodes the same 95 values at eligible integer seconds and always enables review. Neither AI arm consults an expert. In both modes, the existing safety engine previews legality, the masked two-class gate selects HOLD or SWITCH and a masked four-direction head chooses a rival. A single legal action bypasses inference. Compulsory switching with multiple destinations uses neural destination selection regardless of the gate. Minimum green, yellow, all-red, extended clearance and between-callback supervision stay with the original Runner and Engine. No control interval follows the terminal sample at 900 s. All selections use frozen weights with no additional penalties.

[Full tables](independent_qualification_results.md) report means across runs, with pooled green-ending percentages. Delay, waiting and transition metrics are seconds. Delay includes insertion delay and pending age divided by due vehicles. Waiting is cumulative stopped time for inserted vehicles. Maxima, P95, peak queue, pending vehicles, missed opportunities and strict waiting exceedance counts are episode statistics averaged across the panel. Worst is the largest directional mean inclusive delay per case. Wasted is the existing unused-green counter. Fair/h counts fairness overrides per hour. Safety counts actual safety overrides per episode. Red >90 counts demand-bearing red threshold exceedances. Fixed time has no service supervisor. See [metrics](metrics.md).

Decision columns are totals across listed runs. Forced H and forced switch mean one legal action at a proposal boundary. Clock H is an optional scheduled wait. Neural H and neural switch are voluntary predictions. Required destination denotes mandatory switches with multiple legal rivals. Locked intervals have no pending choice. Hz is neural calls per simulated second over the entire horizon. Latency measures model execution, tensor conversion, masking and choice on CPU, excluding history, supervisor preview and simulator time. The reported P95 pools calls. Dashes indicate absent or undefined measures. Concurrent jobs may influence elapsed timing.

## Outcome

All gates passed. Across both learner seeds, mean delay fell from 46.227 to 44.609 s (3.50%). The paired mean difference was −1.618 s, 95% interval −2.258 to −1.034. Relative reductions were 26.27% versus V1 and 3.92% versus V5. All ten primary profile means improved over scheduled timing, although 25 of 100 profile–seed cells worsened. V5 still led on heavy and directional imbalance.

| Independent checkpoint | Delay s | Reduction vs scheduled | Paired change s (95%) | vs V1 | vs V5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| B-42 | 44.306 | 4.90% | −2.281 (−2.947 to −1.645) | −26.77% | −4.58% |
| B-123 | 44.913 | 2.08% | −0.955 (−1.816 to −0.134) | −25.77% | −3.27% |

Keep B-123 despite B-42's lower new mean. The selected model's worst-direction delay improved from 55.639 to 54.001 s. Its P95 wait fell 2.478 s. Throughput declined 0.60 veh/h and fairness overrides increased 0.04/h. Counts above 180 and 300 stopped seconds each rose by 0.12 vehicles per run. All remained inside the stated limits. Missed green opportunities rose from 157.82 to 171.77, pending vehicles from 10.41 to 10.60, and transition time from 321.54 to 342.13 s. Monitor those costs in future integration tests.

B-123 made 15,621 deliberate HOLD and 3,110 voluntary switch predictions over 100 primary cases. It bypassed inference at 1,544 compulsory HOLDs and 642 single-destination switches, used one mandatory neural destination choice and had zero scheduled waits. It averaged 187.32 calls per run at 425 µs each. Scheduled B-123 made 121.76 calls/run and waited 10,739 times for the clock.

No collisions, teleports, unaccounted vehicles, uncleared releases or supervised service breaches occurred. Independent B-123 had 22 safety overrides across 109 cases, including two on the primary panel. These were enforced protections. Fixed time does not implement the service deadline. Its observed demand-bearing red exceedances are reported separately.

The intervals describe ten development seed clusters and fixed profiles, with two learner initializations. No unseen Phase 5, real-world detector or dashboard latency claims follow. This qualification covers the offline controller only.

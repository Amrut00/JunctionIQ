# Phase 4.2 · Masked Deep Q-Learning

For the subsequent 50,000-transition experiment, see [Phase 4.3](dqn_phase43.md). It adds a separate parallel CPU trainer with global transition accounting, recoverable action traces and a wider validation panel. The smoke CLI and measurements below describe Phase 4.2.

This offline experiment validates a standard DQN implementation with [JunctionEnv](rl_environment.md). The production dashboard, controller registry, detection distance and supervisor constraints remain unchanged. These weights have no deployment role.

## Windows PowerShell

Start at the repository root with the existing SUMO tools and Python 3.13.2 environment. The RL requirements include the core pins and the CUDA 12.8 Windows build. No separate toolkit was needed here. The same wheel supports CPU execution. For a CPU-only installation use the core requirements and the CPU PyTorch index instead of the CUDA wheel.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements-rl.txt
& $py scripts/check_environment.py
& $py -m pip check
nvidia-smi
& $py -c "import torch as t; d='cuda' if t.cuda.is_available() else 'cpu'; print(t.__version__, t.version.cuda, d, t.ones(3,device=d).sum())"
& $py -m pytest -q --tb=short
```

For a fresh CPU-only virtual environment, replace the first install command with the following two commands.

```powershell
& $py -m pip install -r requirements.txt psutil==7.2.2 tensorboard==2.22.0
& $py -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
```

Run the capped experiment with an empty output directory. The example creates a new directory name each time.

```powershell
$run = 'outputs/smoke-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
& $py -m training.train --config training/smoke.json --device cpu --output $run --tensorboard
```

The serialized configuration uses the keys in [Config](../training/config.py). CLI overrides include `--budget`, `--seed`, `--threads`, `--scenarios balanced heavy`, `--evaluate` and `--checkpoint`. Frequencies count valid transitions except target synchronization, which counts updates. Device choices are cpu, cuda and auto. Auto selects CUDA if available. Use cpu explicitly for the single-environment recommendation.

For live monitoring in another PowerShell terminal, select the matching directory. Run the following monitoring commands separately.

```powershell
$py = '.\.venv\Scripts\python.exe'
$run = (Get-ChildItem outputs -Directory -Filter 'smoke-*' | Sort-Object Name -Descending | Select-Object -First 1).FullName
Get-Content "$run\progress.csv" -Tail 10 -Wait
```

```powershell
& $py -m tensorboard.main --logdir "$run\tensorboard" --host 127.0.0.1 --port 6006
```

Open http://127.0.0.1:6006 to inspect update loss, gradient norm, Q values, target values, epsilon, episode costs and greedy validation. The first progress row arrives at step 100. Without TensorBoard, CSV and JSON remain available. Evaluation accepts a full snapshot or model export. Resume an interrupted experiment with its saved configuration and remaining budget.

```powershell
& $py -m training.evaluate "$run\best-model.pt" --device cpu
& $py -m training.curves $run
& $py -m training.train --resume "$run\latest.pt" --device cpu --output $run --tensorboard
& $py -m benchmarks.dqn "$run\latest.pt"
```

After the first gradient updates, the curves command writes a self-contained `curves.svg` in the run directory. Run the benchmark only with warmed replay and the default ten profiles. It writes timings under `outputs/dqn_hardware`. It never saves its disposable benchmark learners. Generated artifacts stay outside version control.

## Algorithm selection

The shared learner accepts `"algorithm": "dqn"` (AI V1 — DQN, the default for old JSON files and checkpoints) or `"algorithm": "double_dqn"` (AI V2 — Double DQN). Both CLIs accept `--algorithm dqn` and `--algorithm double_dqn` for a fresh run. Resume with the saved algorithm. Both use the same independent target network, replay and update schedule. The formulation and measurements below describe the original standard learner. See [Phase 4.4.1](double_dqn_phase441.md) for masked online selection and paired target diagnostics.

[AI V2.1 — Double DQN Exact](ddqn_phase442.md) uses the same `double_dqn` algorithm and checkpoint format with `exact=true`. Every worker supplies `interval_gamma=0.995`. Replay stores the discounted interval reward. Operational reports keep undiscounted delay. The parallel action log includes raw and discounted rewards for this configuration.

## Model and update

The agent reads the observation width and action count from the environment. The default MLP uses 95 inputs, ReLU hidden layers of 256, 256 and 128 units with Kaiming uniform initialization, then five unrestricted linear Q values. There is no dropout, batch normalization or softmax. The online model has 123,909 trainable parameters, or 495,636 bytes of float32 weights and biases. The independent target starts as a frozen copy. The measured model-only export with configuration was 499,845 bytes.

| Setting | Default |
| --- | --- |
| Adam learning rate | 0.0003 |
| Batch / capacity / warmup | 128 / 100,000 / 2,000 |
| Regression / clipping | Huber with unit transition, global gradient norm 10 |
| Update cadence | Every 4 valid transitions starting at 2,000 |
| Hard target copy | Every 1,000 gradient updates |
| Epsilon | Linear from 1 to 0.05 over 80% of the configured budget, then fixed |
| Discount | 0.995 per simulated second |
| Episode horizon | 900 s, 0.5 s physics steps, one-second decision grid |

The [smoke configuration](../training/smoke.json) uses 3,200 transitions and a target interval of 250 updates so a real synchronization occurs during the test. The normal interval would require more than 5,000 transitions including warmup.

```text
r = -(incremental stopped vehicle-seconds + incremental insertion delay) / 100
y = r + bootstrap * gamma ** elapsed_s * max over legal a' of Q_target(s', a')
loss = mean smooth_L1(Q_online(s, requested_action), y)
```

Both maximization and valuation use the target network. No Double DQN selection is involved. Elapsed time includes any required green, yellow, clearance or extended clearance. Interval reward is never divided by duration. Default undiscounted interval cost with time-discounted continuation approximates exact discounting. Setting `"exact": true` instead uses the sum of half-step rewards weighted by gamma raised to 0, 0.5, 1.0 and so on, measured from the action boundary. Raw accounting is retained for evaluation and reconciliation. Neither objective adds throughput, phase or fairness shaping.

### Masks and boundaries

Use the supervisor preview available before the action. Uniform exploration draws from legal indices. Greedy selection, evaluation and inference exclude invalid outputs. A single legal index is deterministic. Empty decision masks and empty bootstrappable next masks raise errors. Terminal rows have zero continuation via a conditional selection that avoids multiplying negative infinity by zero.

Replay stores the requested action, the immediate execution and separate forced-choice and override indicators. Later supervision can intervene between decisions. Forced means the current mask had one choice. The 95 sensor values and mask are the only policy inputs. A genuine completion disables bootstrapping. Failure placeholders are discarded and the trainer stops with a recoverable snapshot. The successor vector and mask are stored before any reset.

At a time limit the training environment uses the opt-in `stop_at_locked_limit=True`. A final eligible green proposal can bootstrap from its actual mask, even if only one choice is legal. Inside yellow, all-red, mandatory green or another nondecision boundary, the interval ends with its full observed cost and bootstrap false. This finite cutoff avoids estimating a free decision at a forced state. It can understate remaining cost near the horizon. The wrapper follows the returned bootstrap flag. The Phase 4.1 default stays unchanged.

## Replay, episodes and artifacts

The preallocated CPU ring owns 78,600,000 bytes (74.96 MiB) for 100,000 slots. It stores both float32 states, both masks, requested and executed indices, scenario index, reward, duration, bootstrap, termination, truncation, intervention and forced flags. Replay saves the populated portion only and retains no autograd graph. Training shuffles complete cycles of the ten profiles with a separate seeded NumPy generator. Each batch draw first selects a represented scenario uniformly, then an entry uniformly with replacement. This limits bias from long sequences of HOLDs. Very small groups can be sampled repeatedly. Learning still advances on transitions and different profiles contribute different amounts of simulation time.

Development uses 42 and 123. Training demand seeds are drawn from 10000 through 19999. The learner initialization seed 42 is separate from the demand generator. Greedy validation uses seed 20000 from the validation range 20000 through 20999. Phase 5 seeds remain reserved. Scenario, seed, schedule and episode-only metrics stay out of the network.

The run directory records config and system metadata including Git HEAD and dirty status. CSV files cover progress, individual updates, episode summaries, evaluations, aggregate scores and checkpoint timing. Detailed missed greens use full validation instrumentation. Lightweight training omits those records. The trainer checks the undiscounted return against inclusive episode accounting, including unfinished demand. The best score minimizes the equal-profile mean of delay per due vehicle.

Full latest and best checkpoints contain both networks, Adam, replay, cursor, counters, configuration, exploratory and sampler generator states, remaining scenario order and Torch RNG states. Model-only exports contain online weights and configuration. Each file is written through a temporary file and atomic replacement. Ctrl+C requests a stop after the current operation. Evaluation can take time to finish. On resume, the original epsilon schedule follows the restored transition count. At an episode boundary, replay, model and sampler continuation were tested on CPU. Mid-episode checkpoints preserve completed experience and start the next sampled episode. SUMO and detector state are not serialized. Use the latest checkpoint with its original directory to retain the experiment history. Hardware and library changes can affect numerical reproducibility.

## Short learning validation

Windows, Intel Core i7-12700H target, NVIDIA RTX 3060 Laptop (6 GiB), driver 580.88, Python 3.13.2, Torch 2.11.0+cu128, Gymnasium 1.4.0 and SUMO 1.29.0. CUDA reported available and ran tensor arithmetic, gradient steps and checkpoint restoration. The driver advertises CUDA 13.0 and the installed Torch runtime uses 12.8. The run used the working tree based on b4fe6cf, recorded as dirty during development. A checkpoint-log keyword collision after the first validation was corrected and training resumed from the step-zero checkpoint. No traffic experience was lost.

CPU with one Torch thread collected 3,200 transitions in 19,985 simulated seconds, 22 complete episodes and 185 s of the next one. There were 576 single-choice transitions and 11 intervals with supervisor interventions (ten fairness and two safety events in total). All stored actions were legal. Of 22 time limits, three were eligible to bootstrap and 19 were locked. None of the episodes had a service violation, collision or teleport. The 805,953 vehicle-seconds of inclusive cost reconciled per episode to within 0.000001 vehicle-seconds before float32 replay conversion.

| Profile | Transitions | Simulated seconds |
| --- | ---: | ---: |
| Low | 582 | 1985 |
| Balanced | 231 | 1800 |
| Heavy | 180 | 1800 |
| Directional imbalance | 543 | 2700 |
| Morning rush | 171 | 1800 |
| Evening rush | 693 | 2700 |
| Sudden surge | 210 | 1800 |
| Near saturation | 200 | 1800 |
| Mixed traffic | 194 | 1800 |
| U-turn heavy | 196 | 1800 |

The first update occurred at transition 2,000. Online weights changed and the target copied at update 250 (transition 2,996). At the cap the optimizer had run 301 times and epsilon had reached 0.05. All updates had finite statistics. The maximum pre-clip norm was 12.954. The first and last 20-update averages were as follows.

| Window | Huber loss | Predicted Q | Target Q | Pre-clip norm |
| --- | ---: | ---: | ---: | ---: |
| First 20 | 3.338 | -0.435 | -3.911 | 1.565 |
| Last 20 | 0.872 | -3.806 | -4.386 | 3.881 |

The target changes after synchronization, so a loss change alone is not evidence of improved control. A separate deterministic terminal-reward test learned to choose the legal +1 action over the legal -1 action despite a larger illegal Q value.

### Identical greedy validation

One 900 s episode per profile, no drain or warmup, validation demand seed 20000. Each cell shows initial / final. XML hashes matched, and independent CPU reload of the model export reproduced every final evaluation field. The exported model and full checkpoint also produced equal predictions on all 3,200 replay states.

| Profile | Delay per due vehicle (s) | Crossings | Misses | Pending | Maximum wait (s) | Fairness overrides |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Balanced | 54.18 / 38.68 | 248 / 260 | 124 / 18 | 0 / 0 | 236.5 / 127.5 | 2 / 7 |
| Heavy | 155.67 / 106.10 | 534 / 661 | 1271 / 787 | 161 / 70 | 547.5 / 358 | 3 / 20 |
| Near saturation | 93.87 / 55.80 | 387 / 470 | 448 / 162 | 1 / 0 | 492.5 / 175.5 | 0 / 20 |

Equal-profile mean delay decreased from 101.24 to 66.86 seconds. The supervisor redirected service much more often after learning. The final policy may rely on forced service. This single-seed comparison against random initialization cannot establish convergence, generalization or superiority over a reference controller.

## Hardware measurements

The first table reports means in microseconds after ten warmup calls and 80 timed calls. Forwards use device-resident tensors without gradients. An update includes batch transfer from NumPy, target calculation, backpropagation, clipping, optimizer and statistics. CUDA synchronizes before and after the timed loop. Each trial starts from independent copies of the same checkpoint including Adam state. Batch size was 128.

| Device | Torch threads | Single forward | Batch forward | Update |
| --- | ---: | ---: | ---: | ---: |
| CPU | 1 | 35.7 | 345.0 | 3247.4 |
| CPU | 2 | 36.8 | 232.6 | 2137.6 |
| CPU | 4 | 57.4 | 162.5 | 1980.5 |
| CUDA | 1 | 159.3 | 176.1 | 3107.4 |

The second experiment ran four 300 s development episodes (balanced, heavy, near saturation and directional imbalance, seed 42) per trial with one Torch thread, epsilon 0.25 and populated smoke replay. A central learner batches decisions and updates every four transitions. Spawned workers own isolated SUMO children. Wall time includes worker launch, TraCI reset, pipes, inference, learner updates and teardown, excluding the initial model load and warmup. Collection order changes exploration and the number of decisions per fixed simulation horizon. Compare both total wall time and throughput.

| Device | Workers | Steps / updates | Seconds | Steps/s | CPU % | GPU % | Peak RSS MiB | Peak Torch VRAM MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CPU | 1 | 298 / 74 | 6.04 | 49.35 | 8.7 | 3.5 | 1450 | 0 |
| CPU | 2 | 300 / 75 | 4.69 | 63.97 | 12.3 | 6.2 | 1527 | 0 |
| CPU | 4 | 293 / 73 | 3.95 | 74.25 | 16.8 | 6.5 | 1680 | 0 |
| CUDA | 1 | 298 / 74 | 6.65 | 44.84 | 9.2 | 13.4 | 1458 | 20.09 |
| CUDA | 2 | 300 / 75 | 5.06 | 59.31 | 14.0 | 20.6 | 1540 | 20.09 |
| CUDA | 4 | 293 / 73 | 4.40 | 66.58 | 16.2 | 20.4 | 1692 | 20.09 |

CPU and NVIDIA utilization are machine-wide, including unrelated desktop activity. RSS sums sampled process-tree working sets and may double-count shared pages. The learner process had already initialized CUDA for timing. VRAM is peak Torch allocation only, excluding the driver, CUDA context and other applications. The worker benchmark is separate from the single-environment training CLI.

**Recommendation.** Use CPU with one Torch thread for the current CLI. For a subsequent parallel trainer, validate four CPU workers first. They gave 1.50 times the throughput of one spawned worker. Two workers are a useful lower-memory option. Larger batches or networks could change the device comparison.

## Planning estimates only

The CLI smoke rate was 41.27 transitions/s excluding evaluations and including periodic checkpoint writes. The separate four-worker rate was 74.25/s. Estimates use the two rates plus 21.156 s per three-profile evaluation (mean of 22.642 and 19.670), initially and every 5,000 transitions. Allow 0.123 s per latest checkpoint every 1,000 transitions and another per evaluation for a potential best snapshot. This is conservative about writes. Populated smoke saves took 0.008 to 0.010 s. A temporary synthetic 100,000-slot replay write took a median 0.123 s across three trials with no additional training.

| Transitions | Current CLI hours | Four-worker projection hours |
| --- | ---: | ---: |
| 25,000 | 0.20 | 0.13 |
| 50,000 | 0.40 | 0.25 |
| 100,000 | 0.80 | 0.50 |
| 250,000 | 1.99 | 1.25 |
| 500,000 | 3.98 | 2.48 |
| 1,000,000 | 7.95 | 4.96 |

No long run was started. These are planning figures from short trials. The CLI run spent much of its time in replay warmup. A larger replay increases scenario-index sampling work. Changes in policy, demand, thermal throttling, disk load and validation frequency can change the rates. Recheck sustained performance before committing a long training budget.

"""Synchronous, supervised JunctionIQ Gymnasium environment."""
from time import perf_counter_ns

import gymnasium as gym
import numpy as np
from traci.exceptions import TraCIException, FatalTraCIError

from junctioniq.controllers import Action
from junctioniq.safety import Timing
from junctioniq.simulation.actuated import profile
from junctioniq.simulation.runner import Runner
from .features import Encoder, LOW, NAMES
from .reward import Ledger, Reward

ACTIONS = tuple(Action)


class Hold:
    name = "External"

    def decide(self, observation):
        return Action.HOLD


class JunctionEnv(gym.Env):
    metadata = {"render_modes": ["human"], "render_fps": 2}

    def __init__(self, *, interval=1, reward=Reward(), render_mode=None,
                 instrumented=False, controller_factory=Hold, interval_gamma=None,
                 stop_at_locked_limit=False):
        if interval_gamma is not None and not 0 < interval_gamma <= 1:
            raise ValueError("Invalid interval discount")
        self.interval_gamma = interval_gamma
        self.stop_at_locked_limit = stop_at_locked_limit
        if render_mode not in (None, "human"):
            raise ValueError("Use human for SUMO-GUI or None for headless")
        self.render_mode = render_mode
        self.timing = Timing(interval=interval)
        self.reward_config = reward
        self.instrumented = instrumented
        self.factory = controller_factory
        self.action_space = gym.spaces.Discrete(5)
        self.observation_space = gym.spaces.Box(LOW.copy(), np.ones_like(LOW), dtype=np.float32)
        self.runner = None
        self.finished = True

    def reset(self, *, seed=None, options=None):
        self.close()
        super().reset(seed=seed)
        options = dict(options or {})
        scenario = options.pop("scenario", "balanced")
        self.duration = options.pop("duration", 900)
        self.finish_on_empty = options.pop("finish_on_empty", False)
        if options:
            raise ValueError(f"Unknown reset options {list(options)}")
        demand_seed = int(self.np_random.choice([42, 123])) if seed is None else int(seed) % 2**31
        cfg, routes = profile(scenario, demand_seed, self.duration)
        self.encoder = Encoder()
        self.ledger = Ledger(self.reward_config)
        self.encoding_ns = self.reward_ns = self.preview_ns = 0
        self.runner = Runner(scenario=cfg, routes=routes, gui=self.render_mode == "human",
                             analytics=self.instrumented, mode="visual" if self.instrumented else "observe",
                             controller_factory=self.factory, timing=self.timing)
        try:
            self.runner.start()
            self.finished = False
            return self._state()
        except BaseException:
            self.close()
            raise

    def _state(self):
        r = self.runner
        start = perf_counter_ns()
        legal = (Action.HOLD,)
        if r.awaiting_action:
            legal = r.control.engine.legal_green(r.observation) or legal
        self.preview_ns += perf_counter_ns() - start
        self.mask = tuple(a in legal for a in ACTIONS)
        start = perf_counter_ns()
        vector = self.encoder.encode(r.observation)
        self.encoding_ns += perf_counter_ns() - start
        return vector, dict(action_mask=np.array(self.mask, dtype=np.int8), time_s=r.time)

    def step(self, action):
        if self.finished:
            raise gym.error.ResetNeeded("Reset before stepping")
        if isinstance(action, (bool, np.bool_)) or not self.action_space.contains(action):
            raise ValueError("Expected an action in Discrete(5)")
        try:
            return self._transition(int(action))
        except (TraCIException, FatalTraCIError, OSError, RuntimeError) as exc:
            fault = self.runner.control.engine.fault
            self.close()
            if not fault and isinstance(exc, RuntimeError):
                raise
            # Incomplete subscription or failed handover has no trustworthy successor.
            return np.zeros_like(LOW), 0., False, True, dict(
                action_mask=np.array([1, 0, 0, 0, 0], dtype=np.int8), requested=int(action),
                executed=None, valid=self.mask[int(action)], intervention=bool(fault), overrides=[],
                reason=fault or "SUMO_FAILURE", bootstrap=False, discard=True,
                elapsed_s=self.runner.time-self.start_s, time_s=self.runner.time)
        except BaseException:
            self.close()
            raise

    def _transition(self, index):
        r = self.runner
        engine = r.control.engine
        self.start_s = r.time
        before = self.ledger.balances()
        last, discounted = before, 0.
        valid = self.mask[index]
        requested = ACTIONS[index]
        executed, reason = Action.HOLD, "INITIAL_LOCK"
        overrides = []
        if r.awaiting_action:
            # Submit even masked enum requests to the same interlocks as scripted policies.
            r.resume(requested)
            event = engine.log[-1]
            executed, reason = event["applied"], event["reason"]
            if event["override"]:
                overrides.append((r.time, event["override"], event["execution"]))
        while True:
            obs = r.step(external=True)
            start = perf_counter_ns()
            self.ledger.sample(r.metrics, obs, r.dt)
            if self.interval_gamma is not None:
                discounted += self.interval_gamma ** (r.time-r.dt-self.start_s) * self.ledger.cost(last)[0]
                last = self.ledger.balances()
            self.reward_ns += perf_counter_ns() - start
            self.encoder.track(obs)
            terminated = bool(self.finish_on_empty and r.done)
            truncated = r.time >= self.duration and not terminated
            if not r.awaiting_action and engine.log:
                event = engine.log[-1]
                if event["time_s"] == r.time and event["override"]:
                    overrides.append((r.time, event["override"], event["execution"]))
            if r.awaiting_action or terminated or truncated:
                break
        vector, info = self._state()
        reward, components = self.ledger.cost(before)
        bootstrap = not terminated and not (
            truncated and self.stop_at_locked_limit and not r.awaiting_action)
        if self.interval_gamma is not None:
            info["undiscounted_reward"] = reward
            reward = discounted
        self.finished = terminated or truncated
        if self.finished:
            # Keep the pre-proposal observation for time-limit bootstrapping.
            if r.awaiting_action:
                r.resume()
                final = engine.log[-1]
                if final["override"]:
                    overrides.append((r.time, final["override"], final["execution"]))
            self.close()
        info.update(requested=index, executed=ACTIONS.index(executed), valid=valid,
                    intervention=bool(overrides), overrides=overrides, reason=reason,
                    elapsed_s=r.time-self.start_s, components=components,
                    bootstrap=bootstrap, discard=False)
        return vector, reward, terminated, truncated, info

    def render(self):
        """SUMO-GUI renders its own steps in human mode."""

    def close(self):
        self.finished = True
        if self.runner is not None:
            self.runner.close()

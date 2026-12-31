"""Masked DQN and Double DQN. No simulation dependencies."""
from copy import deepcopy

import numpy as np
import torch
from torch import nn

from .replay import Replay


def device_for(device):
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable. Select cpu or auto.")
    return torch.device(device)


def network(inputs, actions, hidden):
    layers = []
    for width in hidden:
        layer = nn.Linear(inputs, width)
        nn.init.kaiming_uniform_(layer.weight, nonlinearity="relu")
        nn.init.zeros_(layer.bias)
        layers.extend([layer, nn.ReLU()])
        inputs = width
    layers.append(nn.Linear(inputs, actions))
    return nn.Sequential(*layers)


def masked(q, mask):
    if not mask.any(dim=-1).all():
        raise ValueError("Empty legal mask")
    return q.masked_fill(~mask, -torch.inf)


def targets(rewards, elapsed, bootstrap, q, mask, gamma):
    # A terminal row has no continuation, even if its mask is entirely empty.
    legal = mask | ~bootstrap[:, None]
    best = masked(q, legal).amax(dim=1)
    return rewards + gamma**elapsed * torch.where(bootstrap, best, 0.)


@torch.no_grad()
def double_targets(rewards: torch.Tensor, elapsed: torch.Tensor, bootstrap: torch.Tensor,
                   online: torch.Tensor, target: torch.Tensor, mask: torch.Tensor,
                   gamma: float) -> torch.Tensor:
    result = rewards.clone()
    if bootstrap.any():
        chosen = masked(online[bootstrap], mask[bootstrap]).argmax(1, keepdim=True)
        value = target[bootstrap].gather(1, chosen).squeeze(1)
        result[bootstrap] += gamma**elapsed[bootstrap] * value
    return result


class Agent:
    def __init__(self, cfg, inputs, actions, device="auto"):
        self.cfg, self.device = cfg, device_for(device)
        torch.set_num_threads(cfg.threads)
        torch.manual_seed(cfg.seed)
        self.rng = np.random.default_rng(cfg.seed)
        self.online = network(inputs, actions, cfg.hidden).to(self.device)
        self.target = deepcopy(self.online).eval().requires_grad_(False)
        self.optimizer = torch.optim.Adam(self.online.parameters(), lr=cfg.lr)
        self.replay = Replay(cfg.capacity, inputs, actions)
        self.steps = self.updates = self.syncs = 0
        self.audit = None

    @torch.no_grad()
    def select(self, states, masks, epsilon=0.):
        masks = np.asarray(masks, dtype=bool)
        if not masks.any(axis=1).all():
            raise ValueError("Empty legal mask")
        explore = self.rng.random(len(masks)) < epsilon if np.any(epsilon) else np.zeros(len(masks), bool)
        chosen = np.empty(len(masks), dtype=int)
        self.explored = explore
        for i in np.flatnonzero(explore):
            chosen[i] = self.rng.choice(np.flatnonzero(masks[i]))
        if not explore.all():
            x = torch.as_tensor(np.asarray(states)[~explore], dtype=torch.float32, device=self.device)
            q = self.online(x)
            if not q.isfinite().all():
                raise FloatingPointError("Nonfinite action values")
            legal = torch.as_tensor(masks[~explore], device=self.device)
            chosen[~explore] = masked(q, legal).argmax(1).cpu().numpy()
        return chosen

    def observe(self, state, mask, action, result, scenario):
        if not self.replay.add(state, mask, action, result, scenario):
            return None
        self.steps += 1
        if self.steps >= self.cfg.warmup and self.steps % self.cfg.frequency == 0:
            return self.update(self.replay.sample(self.cfg.batch, self.rng))

    def update(self, batch):
        def tensor(k):
            return torch.as_tensor(batch[k], device=self.device)

        with torch.no_grad():
            args = tensor("reward"), tensor("elapsed"), tensor("bootstrap")
            target = self.target(tensor("next_state"))
            mask = tensor("next_mask")
            if self.cfg.algorithm == "double_dqn":
                online = self.online(tensor("next_state"))
                y = double_targets(*args, online, target, mask, self.cfg.gamma)
            else:
                y = targets(*args, target, mask, self.cfg.gamma)
        predicted = self.online(tensor("state")).gather(1, tensor("action").long()[:, None]).flatten()
        if self.audit is not None and self.cfg.algorithm == "double_dqn":
            self.audit(batch, predicted.detach(), y, online, target, mask, self.cfg.gamma)
        loss = nn.functional.smooth_l1_loss(predicted, y)
        self.optimizer.zero_grad(set_to_none=True)
        loss.backward()
        norm = nn.utils.clip_grad_norm_(self.online.parameters(), self.cfg.clip, error_if_nonfinite=True)
        metrics = torch.stack([loss.detach(), predicted.detach().mean(), y.mean(), norm]).cpu().numpy()
        if not np.isfinite(metrics).all():
            raise FloatingPointError("Nonfinite DQN statistics")
        self.optimizer.step()
        self.updates += 1
        if self.updates % self.cfg.sync == 0:
            self.target.load_state_dict(self.online.state_dict())
            self.syncs += 1
        return dict(zip(("loss", "q", "target", "grad"), map(float, metrics)))

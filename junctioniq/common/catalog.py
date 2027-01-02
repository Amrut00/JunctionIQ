"""Presentation only. Stable identifiers remain the authority for actions and storage."""
from math import isfinite

NAMES = {
    "native": "V1 — Fixed Timer",
    "cyclic": "V2 — Smart Cyclic",
    "actuated": "V3 — Traffic Responsive",
    "adaptive": "V4 — Adaptive Priority",
    "saturation": "V5 — Congestion Aware",
    "dqn": "AI V1 — DQN",
    "double_dqn": "AI V2 — Double DQN",
    "double_dqn_exact": "AI V2.1 — Double DQN Exact",
}
# Published equal-profile validation means. The study report checks these against matched runs.
DELAY_S = {"native": 57.47, "cyclic": 56.62, "actuated": 48.06, "adaptive": 46.53,
           "saturation": 43.93, "dqn": 58.59, "double_dqn": 59.06, "double_dqn_exact": 58.85}
CRITERION = ("Best Overall uses the lowest mean inclusive delay per due vehicle across ten equally "
             "weighted profiles and validation seeds 20000–20002. Versions indicate development order.")


def winner(scores: dict[str, float]) -> str:
    if not scores or not all(isfinite(v) and v >= 0 for v in scores.values()):
        raise ValueError("Invalid validation scores")
    return min(scores, key=scores.get)


BEST = winner(DELAY_S)


def badges(key: str) -> list[str]:
    labels = []
    if key == "native":
        labels.append("Baseline")
    if key == BEST:
        labels.append("Best Overall")
    if key in ("saturation", "double_dqn_exact"):
        labels.append("Latest")
    if key in ("saturation", "dqn", "double_dqn", "double_dqn_exact"):
        labels.append("Experimental")
    return labels


def validation() -> dict:
    return dict(criterion=CRITERION, rows=[
        dict(id=k, name=NAMES[k], badges=badges(k), delay_s=v) for k, v in DELAY_S.items()
    ])

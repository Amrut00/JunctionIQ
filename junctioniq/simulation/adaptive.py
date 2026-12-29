"""Offline pressure and delay demonstration with optional JSON decisions."""
import argparse

from junctioniq.controllers.adaptive import Adaptive
from .actuated import PROFILES, demo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=PROFILES, default="balanced")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--duration", type=float, default=900)
    parser.add_argument("--speed", type=float)
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    demo(args, Adaptive, Adaptive.name, args.trace)


if __name__ == "__main__":
    main()

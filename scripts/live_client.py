"""Watch a local JunctionIQ session without changing it."""
import argparse
import json

from websockets.sync.client import connect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--once", action="store_true", help="Exit after the initial state")
    args = parser.parse_args()
    with connect(f"ws://127.0.0.1:{args.port}/ws", proxy=None) as socket:
        for raw in socket:
            msg = json.loads(raw)
            data, kind = msg["data"], msg["kind"]
            if kind == "static":
                detail = f'{data["config"]["name"]} {len(data["geometry"]["movements"])} movements'
            elif kind == "analytics":
                detail = f'queue={data["intersection"]["queue"]} crossed={data["intersection"]["crossed"]}'
            elif kind == "frame":
                detail = (f'{data["state"]} {data["speed"]}x {data["signal"]["stage"]} '
                          f'vehicles={len(data["vehicles"])}')
            else:
                detail = data
            print(msg["generation"], msg["seq"], msg["time_s"], kind, detail, flush=True)
            if args.once and kind in ("frame", "status"):
                break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass

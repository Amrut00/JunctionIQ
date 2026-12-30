"""Validate the local Windows toolchain using a disposable SUMO network."""

import importlib
import os
import platform
import struct
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "1.29.0"
HOME = ROOT / "tools" / RELEASE / "sumo"
TOOLS = ("sumo", "sumo-gui", "netconvert", "netgenerate", "netedit")


def check_packages():
    for pin in (ROOT / "requirements.txt").read_text().splitlines():
        if not pin.strip() or pin.startswith("#"):
            continue
        name, expected = pin.split("==")
        importlib.import_module(name.replace("-", "_"))
        actual = version(name)
        print(name, actual)
        if actual != expected:
            raise RuntimeError(f"Expected {pin}. Reinstall requirements.txt")


def check_tools(home):
    binaries = {name: home / "bin" / f"{name}.exe" for name in TOOLS}
    missing = [str(path) for path in binaries.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError("Extract SUMO as documented in README. Missing " + ", ".join(missing))
    env = dict(os.environ, SUMO_HOME=str(home))
    for path in binaries.values():
        result = subprocess.run([path, "--version"], env=env, capture_output=True,
                                text=True, timeout=15, check=True)
        header = result.stdout.splitlines()[0]
        print(path.name, header)
        if RELEASE not in header.split():
            raise RuntimeError(f"Expected SUMO {RELEASE} in {home}")
    return binaries, env


def smoke(binaries, env):
    import sumolib
    import traci

    with TemporaryDirectory(prefix="junctioniq-") as tmp:
        net = Path(tmp) / "tiny.net.xml"
        subprocess.run([binaries["netgenerate"], "--grid", "--grid.number", "2",
                        "-o", net], env=env, cwd=tmp, timeout=20, check=True)
        port = sumolib.miscutils.getFreeSocketPort()
        if not port:
            raise RuntimeError("No free local TraCI port")
        cmd = [binaries["sumo"], "-n", net, "--remote-port", str(port),
               "--no-step-log", "--seed", "42"]
        proc = subprocess.Popen(cmd, cwd=tmp, env=env)
        conn = None
        try:
            conn = traci.connect(port, host="127.0.0.1", proc=proc,
                                 numRetries=5, waitBetweenRetries=0.25)
            print("TraCI", conn.getVersion(), "PID", proc.pid)
            edges = conn.edge.getIDCount()
            junctions = conn.junction.getIDCount()
            times = [conn.simulation.getTime()]
            for _ in range(5):
                conn.simulationStep()
                times.append(conn.simulation.getTime())
            print(f"Edges (including internal)={edges}, junctions={junctions}, seconds={times}")
            if not edges or not junctions or times != list(range(6)):
                raise RuntimeError("Unexpected network or simulation clock")
        finally:
            try:
                if conn is not None:
                    conn.close(wait=False)
            finally:
                try:
                    proc.wait(timeout=5 if conn is not None else 0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                print(f"PID {proc.pid} exit={proc.returncode}")
        if proc.returncode:
            raise RuntimeError("SUMO did not exit cleanly")
    if Path(tmp).exists():
        raise RuntimeError("Temporary directory remains")
    print("Temporary directory removed")


def main():
    bits = struct.calcsize("P") * 8
    print(sys.executable, platform.python_version(), f"{bits}-bit", flush=True)
    if sys.version_info[:2] != (3, 13) or bits != 64:
        raise RuntimeError("Use the project's Python 3.13 x64 environment")
    print("Inherited SUMO_HOME:", os.getenv("SUMO_HOME") or "(unset)")
    print("Child SUMO_HOME:", HOME)
    check_packages()
    smoke(*check_tools(HOME))
    print("Environment OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Environment check failed: {type(exc).__name__}: {exc}. See README.md for setup.")

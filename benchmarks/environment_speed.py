"""Sequential wall-clock measurements in isolated workers. No model or renderer."""
from concurrent.futures import ProcessPoolExecutor
import os
from time import perf_counter

from benchmarks.actuated import save
from benchmarks.environment import CASES, OUT, drive
from junctioniq.environment import JunctionEnv


def peak_mib(pid):
    """Windows process high-water working set (includes native libraries)."""
    if os.name != "nt":
        return None
    import ctypes as c
    from ctypes import wintypes as w

    class Counters(c.Structure):
        _fields_ = [("cb", w.DWORD), ("faults", w.DWORD), ("peak", c.c_size_t),
                    ("remaining", c.c_size_t*7)]

    kernel = c.windll.kernel32
    kernel.OpenProcess.restype = w.HANDLE
    handle = kernel.OpenProcess(0x410, False, pid)
    if handle:
        try:
            data = Counters()
            data.cb = c.sizeof(data)
            if c.windll.psapi.GetProcessMemoryInfo(w.HANDLE(handle), c.byref(data), data.cb):
                return round(data.peak / 2**20, 2)
        finally:
            kernel.CloseHandle(w.HANDLE(handle))


class TimedEnv(JunctionEnv):
    def close(self):
        if self.runner and self.runner.conn:
            self.sumo_peak = peak_mib(self.runner.proc.pid)
        super().close()

    def reset(self, **kwargs):
        result = super().reset(**kwargs)
        connection = self.runner.conn
        send = connection._sendExact
        self.exchange_s = 0.

        def timed():
            start = perf_counter()
            try:
                return send()
            finally:
                self.exchange_s += perf_counter()-start

        connection._sendExact = timed
        return result


def measure(case):
    name, full = case
    start = perf_counter()
    with TimedEnv(instrumented=full) as env:
        env.reset(seed=42, options=dict(scenario=name))
        startup = perf_counter()-start
        # Measure fresh reset including teardown of the preceding child.
        row, timing, _, outcome = drive(env, name, 42, "random")
        timing.update(startup_s=startup, exchange_s=env.exchange_s,
                      python_mib=peak_mib(os.getpid()), sumo_mib=env.sumo_peak)
        return dict(scenario=name, full=full, transitions=row["transitions"], **timing), outcome, row


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for name in CASES:
        for full in (False, True):
            with ProcessPoolExecutor(max_workers=1) as pool:
                timing, outcome, row = pool.submit(measure, (name, full)).result()
            if full:
                assert (outcome, row) == expected
            else:
                expected = outcome, row
            results.append(timing)
            print(timing, flush=True)
            save(OUT/"speed.csv", results)

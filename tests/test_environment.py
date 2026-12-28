import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import traci

from scripts import check_environment as check


def test_pinned_imports():
    check.check_packages()


def test_missing_tools_report_paths():
    with TemporaryDirectory() as tmp:
        with pytest.raises(FileNotFoundError, match="netgenerate.exe"):
            check.check_tools(Path(tmp))


def test_failed_connection_cleans_up(monkeypatch):
    inherited = os.getenv("SUMO_HOME")
    binaries, env = check.check_tools(check.HOME)
    assert os.getenv("SUMO_HOME") == inherited
    assert env["SUMO_HOME"] == str(check.HOME)
    children = []

    def fail_connect(port, *, proc, **kwargs):
        children.append(proc)
        raise ConnectionError("simulated disconnect")

    monkeypatch.setattr(traci, "connect", fail_connect)
    with pytest.raises(ConnectionError, match="simulated disconnect"):
        check.smoke(binaries, env)
    child, = children
    assert child.poll() is not None
    assert not Path(child.args[2]).parent.exists()

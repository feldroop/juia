"""Unit tests for the psutil-backed process layer.

These use the test runner's own process as a known-live target and a short-lived
child for the exited case; no application under test is involved.
"""

import os
import subprocess
import sys
from pathlib import Path

import psutil
import pytest

from juia._process import (
    ProcessIdentity,
    capture,
    exit_code,
    find_processes_by_image,
    is_running,
    kill,
    wait,
)
from juia.exceptions import ProcessNotFoundError


def test_capture_of_a_live_process() -> None:
    identity = capture(os.getpid())

    assert identity.pid == os.getpid()
    assert identity.create_time is not None
    assert is_running(identity)
    assert exit_code(identity) is None
    assert wait(identity, 0) is None


def test_capture_rejects_invalid_pids() -> None:
    with pytest.raises(ProcessNotFoundError):
        capture(0)
    with pytest.raises(ProcessNotFoundError):
        capture(-1)


def test_capture_rejects_an_exited_process() -> None:
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()

    with pytest.raises(ProcessNotFoundError):
        capture(child.pid)


def test_pid_reuse_identity_mismatch_is_treated_as_gone() -> None:
    identity = capture(os.getpid())
    assert identity.create_time is not None
    stale = ProcessIdentity(identity.pid, identity.create_time + 1.0)

    assert is_running(stale) is False
    assert exit_code(stale) is None
    assert wait(stale, 0) is None
    assert kill(stale) is False  # never signals the unrelated/reused pid


def test_find_processes_by_image_path_and_name() -> None:
    # The venv's ``python.exe`` is a launcher; the real image path is the base
    # interpreter, so ask the OS for the path of the running process.
    executable = psutil.Process(os.getpid()).exe()
    by_path = find_processes_by_image(executable)
    by_name = find_processes_by_image(Path(executable).name)

    assert any(info.pid == os.getpid() for info in by_path)
    assert any(info.pid == os.getpid() for info in by_name)


def test_find_processes_by_unknown_image_is_empty() -> None:
    assert find_processes_by_image("juia-no-such-image.exe") == []

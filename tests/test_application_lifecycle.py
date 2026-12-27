"""Unit tests for the Application process lifecycle (start/kill/close/...).

The process layer (``juia._process`` / ``juia._com.win32``) and
``subprocess.Popen`` are faked, so these run without touching a single real
process. What is verified instead is the *contract*: every method reads the
handle's current process identity at call time (the handle is the logical
application, not one process lifetime), the graceful-close escalation works, and
the launched-process fast path is used while -- and only while -- it is still the
attached process.
"""

import logging
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

import pytest

import juia.application as app_module
from juia import Application, _observe, config
from juia._process import ProcessIdentity, ProcessInfo
from juia.exceptions import (
    ApplicationNotAttachedError,
    ApplicationStartError,
    ApplicationStillRunningError,
    ProcessAccessDeniedError,
    ProcessNotFoundError,
    WaitTimeoutError,
)

if TYPE_CHECKING:
    from os import PathLike


class FakeProcessBackend:
    """Answers and records every ``_process`` / ``_com.win32`` call."""

    def __init__(self) -> None:
        self.running_pids: set[int] = {111}
        self.create_times: dict[int, float] = {}
        self.exit_codes: dict[int, int] = {}
        # What wait reports per pid (absent -> timeout/unavailable).
        self.wait_results: dict[int, int | None] = {}
        self.terminated_pids: list[int] = []
        self.liveness_calls: list[int] = []
        self.windows: dict[int, list[int]] = {111: [101, 102]}
        self.posted: list[int] = []
        self.images: list[str | PathLike[str]] = []
        self.matches: list[ProcessInfo] = []

    # -- juia._process surface ------------------------------------------------

    def capture(self, pid: int) -> ProcessIdentity:
        if pid not in self.running_pids:
            raise ProcessNotFoundError(f"No running process with pid {pid}.")
        return ProcessIdentity(pid, self.create_times.get(pid, float(pid)))

    def identity_after_start(self, pid: int) -> ProcessIdentity:
        return ProcessIdentity(pid, self.create_times.get(pid, float(pid)))

    def is_running(self, identity: ProcessIdentity) -> bool:
        self.liveness_calls.append(identity.pid)
        expected = self.create_times.get(identity.pid, float(identity.pid))
        return identity.pid in self.running_pids and identity.create_time == expected

    def exit_code(self, identity: ProcessIdentity) -> int | None:
        return self.exit_codes.get(identity.pid)

    def wait(self, identity: ProcessIdentity, _timeout_ms: int | None = None) -> int | None:
        return self.wait_results.get(identity.pid)

    def kill(self, identity: ProcessIdentity) -> bool:
        self.terminated_pids.append(identity.pid)
        self.running_pids.discard(identity.pid)
        self.exit_codes[identity.pid] = 1
        return True

    def find_processes_by_image(self, executable: str | PathLike[str]) -> list[ProcessInfo]:
        self.images.append(executable)
        return self.matches

    # -- juia._com.win32 surface ----------------------------------------------

    def top_level_window_handles(self, pid: int) -> list[int]:
        return self.windows.get(pid, [])

    def post_close(self, hwnd: int) -> bool:
        self.posted.append(hwnd)
        return True


class FakePopen:
    """Stand-in for ``subprocess.Popen`` (pid, poll/wait/kill, returncode)."""

    _next_pid = 5000
    created: ClassVar[list[FakePopen]] = []

    def __init__(
        self,
        args: list[str],
        *,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        **kwargs: object,
    ) -> None:
        self.args = args
        FakePopen._next_pid += 1
        self.pid = FakePopen._next_pid
        self.cwd = cwd
        self.env = env
        self.kwargs = kwargs
        self.returncode: int | None = None
        self.kill_calls = 0
        FakePopen.created.append(self)

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, *, timeout: float | None = None) -> int:
        if self.returncode is None:
            raise subprocess.TimeoutExpired(self.args, timeout or 0.0)
        return self.returncode

    def kill(self) -> None:
        self.kill_calls += 1
        self.returncode = 1


@pytest.fixture
def backend(monkeypatch: pytest.MonkeyPatch) -> FakeProcessBackend:
    """Install the fake process layer and Win32 window helpers."""
    fake = FakeProcessBackend()
    import juia._com.win32 as win32_module
    import juia._process as process_module

    monkeypatch.setattr(process_module, "capture", fake.capture)
    monkeypatch.setattr(process_module, "identity_after_start", fake.identity_after_start)
    monkeypatch.setattr(process_module, "is_running", fake.is_running)
    monkeypatch.setattr(process_module, "exit_code", fake.exit_code)
    monkeypatch.setattr(process_module, "wait", fake.wait)
    monkeypatch.setattr(process_module, "kill", fake.kill)
    monkeypatch.setattr(process_module, "find_processes_by_image", fake.find_processes_by_image)
    monkeypatch.setattr(win32_module, "top_level_window_handles", fake.top_level_window_handles)
    monkeypatch.setattr(win32_module, "post_close", fake.post_close)
    return fake


@pytest.fixture
def fake_popen_cls(monkeypatch: pytest.MonkeyPatch) -> type[FakePopen]:
    """Route Application.start's subprocess.Popen to FakePopen."""
    FakePopen.created.clear()
    monkeypatch.setattr(app_module.subprocess, "Popen", FakePopen)
    return FakePopen


def _attached(pid: int) -> Application:
    app = Application()
    app.attach(pid)
    return app


# -- is_running -----------------------------------------------------------------


def test_is_running_is_false_while_unattached() -> None:
    assert Application().is_running() is False


def test_is_running_reads_the_live_pid(backend: FakeProcessBackend) -> None:
    app = _attached(111)
    assert app.is_running() is True
    backend.running_pids.discard(111)
    assert app.is_running() is False
    backend.running_pids.add(222)
    app.attach(222)
    assert app.is_running() is True
    assert backend.liveness_calls == [111, 111, 222]


def test_is_running_tracks_a_restart_via_reattach(backend: FakeProcessBackend) -> None:
    app = _attached(111)
    assert app.is_running() is True
    backend.running_pids.discard(111)
    backend.running_pids.add(222)
    app.attach(222)
    assert app.is_running() is True
    assert backend.liveness_calls == [111, 222]


def test_pid_reuse_counts_as_not_running(backend: FakeProcessBackend) -> None:
    app = _attached(111)
    backend.create_times[111] = 999.0  # the pid now belongs to a different process
    assert app.is_running() is False
    app.kill()
    assert backend.terminated_pids == []  # never touch the reused pid


@pytest.mark.usefixtures("backend")
def test_attach_validates_a_missing_pid() -> None:
    with pytest.raises(ProcessNotFoundError):
        Application().attach(999)


# -- exit_code / wait_for_exit --------------------------------------------------


@pytest.mark.usefixtures("backend")
def test_exit_code_is_none_while_running_or_unattached() -> None:
    app = Application()
    assert app.exit_code is None
    app.attach(111)
    assert app.exit_code is None  # still running


def test_exit_code_of_exited_process(backend: FakeProcessBackend) -> None:
    app = _attached(111)
    backend.running_pids.clear()
    backend.exit_codes[111] = 7
    assert app.exit_code == 7


def test_wait_for_exit_returns_the_exit_code(backend: FakeProcessBackend) -> None:
    backend.wait_results[111] = 7
    app = _attached(111)
    assert app.wait_for_exit(timeout=0.01) == 7


@pytest.mark.usefixtures("backend")
def test_wait_for_exit_raises_on_timeout() -> None:
    with pytest.raises(WaitTimeoutError):
        _attached(111).wait_for_exit(timeout=0.01)


def test_wait_for_exit_raises_when_unattached() -> None:
    with pytest.raises(ApplicationNotAttachedError):
        Application().wait_for_exit(timeout=0.01)


def test_wait_for_exit_of_an_already_gone_process_is_not_a_timeout(
    backend: FakeProcessBackend,
) -> None:
    """Exited before the wait started: no timeout error, but the code may be gone."""
    app = _attached(111)
    backend.running_pids.clear()
    assert app.wait_for_exit(timeout=0.01) is None


def test_wait_for_exit_of_an_already_gone_process_with_known_code(
    backend: FakeProcessBackend,
) -> None:
    app = _attached(111)
    backend.running_pids.clear()
    backend.exit_codes[111] = 3
    assert app.wait_for_exit(timeout=0.01) == 3


# -- kill -----------------------------------------------------------------------


def test_kill_terminates_the_live_pid(backend: FakeProcessBackend) -> None:
    _attached(111).kill()
    assert backend.terminated_pids == [111]


def test_kill_follows_a_restart(backend: FakeProcessBackend) -> None:
    app = _attached(111)
    backend.running_pids = {222}
    app.attach(222)
    app.kill()
    assert backend.terminated_pids == [222]


def test_kill_is_a_noop_for_an_exited_process(backend: FakeProcessBackend) -> None:
    app = _attached(111)
    backend.running_pids.clear()
    app.kill()
    assert backend.terminated_pids == []


def test_kill_raises_when_unattached() -> None:
    with pytest.raises(ApplicationNotAttachedError):
        Application().kill()


@pytest.mark.usefixtures("backend")
def test_kill_raises_when_termination_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    import juia._process as process_module

    monkeypatch.setattr(process_module, "kill", lambda _identity: False)
    app = _attached(111)
    with pytest.raises(ProcessAccessDeniedError, match="process_id=111"):
        app.kill()


# -- close ----------------------------------------------------------------------


def test_close_posts_wm_close_to_every_top_level_window(
    backend: FakeProcessBackend,
) -> None:
    backend.wait_results[111] = 0  # it exits as requested
    app = _attached(111)
    assert app.close(timeout=0.01) is True
    assert backend.posted == [101, 102]
    assert backend.terminated_pids == []


def test_close_targets_the_live_pids_windows(backend: FakeProcessBackend) -> None:
    backend.windows = {111: [11], 222: [22]}
    app = _attached(111)
    backend.running_pids = {222}
    app.attach(222)
    app.close(timeout=0.01, kill_if_close_fails=False)
    assert backend.posted == [22]


def test_close_escalates_to_kill_on_timeout(backend: FakeProcessBackend) -> None:
    app = _attached(111)
    assert app.close(timeout=0.01) is False
    assert backend.terminated_pids == [111]


def test_close_can_leave_the_process_running(backend: FakeProcessBackend) -> None:
    app = _attached(111)
    assert app.close(timeout=0.01, kill_if_close_fails=False) is False
    assert backend.terminated_pids == []


def test_close_raises_when_unattached() -> None:
    with pytest.raises(ApplicationNotAttachedError):
        Application().close()


def test_close_logs_when_wm_close_cannot_be_posted(
    backend: FakeProcessBackend,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    import juia._com.win32 as win32_module

    monkeypatch.setattr(win32_module, "post_close", lambda _hwnd: False)
    backend.wait_results[111] = 0  # exits anyway, so close returns True
    app = _attached(111)

    with caplog.at_level(logging.WARNING, logger="juia.application"):
        assert app.close(timeout=0.01) is True

    assert "Could not post WM_CLOSE" in caplog.text
    assert "process_id=111" in caplog.text


# -- attach by executable image --------------------------------------------------


def test_attach_by_image_picks_the_first_match(backend: FakeProcessBackend) -> None:
    backend.matches = [ProcessInfo(111, r"C:\a\b.exe"), ProcessInfo(222, r"C:\c\b.exe")]
    app = Application()
    app.attach("b.exe")
    assert app.process_id == 111


def test_attach_by_image_uses_index_to_disambiguate(
    backend: FakeProcessBackend,
) -> None:
    backend.running_pids = {111, 222}
    backend.matches = [ProcessInfo(111, r"C:\a\b.exe"), ProcessInfo(222, r"C:\c\b.exe")]
    app = Application()
    app.attach("b.exe", index=1)
    assert app.process_id == 222


def test_attach_by_pathlike_image(backend: FakeProcessBackend) -> None:
    backend.matches = [ProcessInfo(111, r"C:\a\b.exe")]
    app = Application()
    app.attach(Path("b.exe"))
    assert app.process_id == 111
    assert backend.images == [Path("b.exe")]


@pytest.mark.usefixtures("backend")
def test_attach_by_unknown_image_raises() -> None:
    with pytest.raises(ProcessNotFoundError):
        Application().attach("missing.exe")


def test_attach_by_image_with_bad_index_raises(backend: FakeProcessBackend) -> None:
    backend.matches = [ProcessInfo(111, r"C:\a\b.exe")]
    app = Application()
    with pytest.raises(ProcessNotFoundError):
        app.attach("b.exe", index=1)
    with pytest.raises(ProcessNotFoundError):
        app.attach("b.exe", index=-1)


# -- start (the launched-process fast path) --------------------------------------


@pytest.mark.usefixtures("fake_popen_cls")
def test_start_launches_and_attaches(backend: FakeProcessBackend) -> None:
    app = Application()
    returned = app.start("myapp.exe", "--flag")
    assert returned is app
    assert app.is_running() is True
    # The retained child answered; the Win32-by-pid fallback was never consulted.
    assert backend.liveness_calls == []


@pytest.mark.usefixtures("backend", "fake_popen_cls")
def test_start_applies_app_start_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    config.delays.app_start = 1.5
    pauses: list[float] = []
    monkeypatch.setattr(_observe, "pause", pauses.append)

    Application().start("myapp.exe")

    assert pauses == [1.5]


def test_start_wraps_launch_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    def _missing(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError(2, "The system cannot find the file specified", "missing.exe")

    monkeypatch.setattr(app_module.subprocess, "Popen", _missing)

    with pytest.raises(ApplicationStartError, match=r"missing\.exe"):
        Application().start("missing.exe")


def test_start_forwards_command_and_popen_options(fake_popen_cls: type[FakePopen]) -> None:
    env = {"A": "1"}
    app = Application()
    app.start("myapp.exe", "--flag", "two words", cwd="C:\\work", env=env)
    created = fake_popen_cls.created[-1]
    assert created.args == ["myapp.exe", "--flag", "two words"]
    assert created.cwd == "C:\\work"
    assert created.env is env


def test_start_kill_and_wait_use_the_launched_process(
    fake_popen_cls: type[FakePopen], backend: FakeProcessBackend
) -> None:
    app = Application()
    app.start("myapp.exe")
    app.kill()
    created = fake_popen_cls.created[-1]
    assert created.kill_calls == 1
    assert app.wait_for_exit(timeout=0.01) == 1
    assert app.exit_code == 1
    assert backend.terminated_pids == []  # Popen.kill() handled it


def test_close_after_start_posts_to_the_launched_pids_windows(
    fake_popen_cls: type[FakePopen], backend: FakeProcessBackend
) -> None:
    app = Application()
    app.start("myapp.exe")
    created = fake_popen_cls.created[-1]
    backend.windows[created.pid] = [77]
    created.returncode = 0  # it exits gracefully once asked
    assert app.close(timeout=0.01) is True
    assert backend.posted == [77]
    assert created.kill_calls == 0


@pytest.mark.usefixtures("backend")
def test_close_after_start_escalates_to_popen_kill(
    fake_popen_cls: type[FakePopen],
) -> None:
    app = Application()
    app.start("myapp.exe")
    created = fake_popen_cls.created[-1]
    assert app.close(timeout=0.01) is False  # never exits on its own
    assert created.kill_calls == 1


@pytest.mark.usefixtures("fake_popen_cls")
def test_wait_for_exit_after_start_raises_on_timeout() -> None:
    app = Application()
    app.start("myapp.exe")
    with pytest.raises(WaitTimeoutError):
        app.wait_for_exit(timeout=0.01)


@pytest.mark.usefixtures("fake_popen_cls")
def test_exit_code_is_none_while_the_started_process_runs() -> None:
    app = Application()
    app.start("myapp.exe")
    assert app.exit_code is None


def test_live_pid_does_not_reuse_a_recycled_launched_pid(
    fake_popen_cls: type[FakePopen], backend: FakeProcessBackend
) -> None:
    """A dead launched child must not let a recycled pid match unrelated windows."""
    app = Application()
    app.start("myapp.exe")
    created = fake_popen_cls.created[-1]
    created.returncode = 1
    backend.running_pids.add(created.pid)  # simulates pid reuse by another process

    assert app._live_pid() is None


# -- the logical-application story ------------------------------------------------


@pytest.mark.usefixtures("backend")
def test_lifecycle_follows_a_restart(fake_popen_cls: type[FakePopen]) -> None:
    """One handle, two process generations: start -> kill -> start again."""
    app = Application()
    app.start("myapp.exe")
    first = fake_popen_cls.created[-1]
    assert app.process_id == first.pid

    app.kill()
    assert app.wait_for_exit(timeout=0.01) == 1

    app.start("myapp.exe")
    second = fake_popen_cls.created[-1]
    assert second is not first
    assert app.process_id == second.pid
    assert app.is_running() is True
    assert app.exit_code is None  # fresh process, no stale code


def test_attach_requires_the_launched_process_to_be_closed(
    fake_popen_cls: type[FakePopen], backend: FakeProcessBackend
) -> None:
    app = Application()
    app.start("myapp.exe")
    first = fake_popen_cls.created[-1]

    with pytest.raises(ApplicationStillRunningError):
        app.attach(111)
    assert app.process_id == first.pid

    app.kill()
    app.attach(111)
    assert app.process_id == 111
    assert app.is_running() is True
    assert backend.liveness_calls == [111]


def test_start_requires_the_previous_launched_process_to_be_closed(
    fake_popen_cls: type[FakePopen],
) -> None:
    app = Application()
    app.start("myapp.exe")
    first = fake_popen_cls.created[-1]

    with pytest.raises(ApplicationStillRunningError):
        app.start("myapp.exe")
    assert len(fake_popen_cls.created) == 1  # the failed start launched nothing

    app.kill()
    app.start("myapp.exe")
    assert app.process_id != first.pid

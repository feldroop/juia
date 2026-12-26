"""Unit tests for Application-scoped locators (mutable pid handle + fake Uia).

These verify the core contract of :class:`juia.Application`: locators built from
a handle read the handle's *current* process id at resolution time, so
re-attaching the handle (after a restart) re-targets every existing locator
without rebuilding it. All resolution goes through :class:`FakeUia`.
"""

import threading

import pytest

from juia import Application, ControlType, Locator, Matches, Window
from juia._process import ProcessIdentity
from juia.enums import PropertyId, TreeScope
from juia.exceptions import (
    ApplicationNotAttachedError,
    ElementNotFoundError,
    ProcessNotFoundError,
)
from juia.timing import WaitConfig
from tests._fakes import FakeUia, patch_uia

_RUNNING = {111, 222, 333}


@pytest.fixture(autouse=True)
def _fake_processes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the fake pids in these tests look like live processes."""
    import juia._process as process_module

    def capture(pid: int) -> ProcessIdentity:
        if pid not in _RUNNING:
            raise ProcessNotFoundError(f"No running process with pid {pid}.")
        return ProcessIdentity(pid, float(pid))

    def is_running(identity: ProcessIdentity) -> bool:
        return identity.pid in _RUNNING

    monkeypatch.setattr(process_module, "capture", capture)
    monkeypatch.setattr(process_module, "is_running", is_running)


def _condition_properties(condition: object) -> set[object]:
    """Collect the PropertyIds recorded inside a FakeUia condition tuple."""
    if not isinstance(condition, tuple) or not condition:
        return set()
    if condition[0] == "prop" and isinstance(condition[1], tuple):
        return {condition[1][0]}
    if condition[0] == "and" and isinstance(condition[1], list):
        result: set[object] = set()
        for part in condition[1]:
            result |= _condition_properties(part)
        return result
    return set()


def _recorded_pids(uia: FakeUia) -> list[object]:
    return [value for prop, value in uia.property_calls if prop is PropertyId.PROCESS_ID]


def test_building_window_locator_does_no_com(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    created: list[bool] = []

    def make_uia() -> FakeUia:
        created.append(True)
        return uia

    import juia._com.uia as uia_mod

    monkeypatch.setattr(uia_mod, "get_uia", make_uia)

    app = Application()
    locator = app.window(name="MyApp")

    assert isinstance(locator, Locator)
    # Declaring the handle and the locator performs no COM work at all.
    assert created == []


def test_find_reads_live_pid_at_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "MyApp"}])
    patch_uia(monkeypatch, uia)

    app = Application()
    locator = app.window(name="MyApp")
    app.attach(111)

    window = locator.find(wait=WaitConfig(0.0))

    assert isinstance(window, Window)
    assert _recorded_pids(uia) == [111]
    element, scope, condition = uia.find_all_args[-1]
    # The search runs from the desktop root, over top-level windows only.
    assert element == {"root": True}
    assert scope is TreeScope.CHILDREN
    assert PropertyId.PROCESS_ID in _condition_properties(condition)


def test_window_accepts_string_matcher_criteria(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia(results=[{PropertyId.CLASS_NAME: "Chrome_WidgetWin_1"}])
    patch_uia(monkeypatch, uia)

    app = Application()
    app.attach(111)
    window = app.window(class_name=Matches(r"^Chrome_")).find(wait=WaitConfig(0.0))

    assert window.class_name == "Chrome_WidgetWin_1"


def test_reattach_retargets_the_same_locator(monkeypatch: pytest.MonkeyPatch) -> None:
    """The crux: after a restart, attach() re-targets stored locators."""
    uia = FakeUia(results=[{PropertyId.NAME: "MyApp"}])
    patch_uia(monkeypatch, uia)

    app = Application()
    locator = app.window(name="MyApp")

    app.attach(111)
    locator.find(wait=WaitConfig(0.0))
    app.attach(222)
    locator.find(wait=WaitConfig(0.0))

    assert _recorded_pids(uia) == [111, 222]


def test_unattached_resolution_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "MyApp"}])
    patch_uia(monkeypatch, uia)

    with pytest.raises(ApplicationNotAttachedError):
        Application().window(name="MyApp").find(wait=WaitConfig(0.0))


class _FakeProcess:
    """Structural stand-in for ``subprocess.Popen`` (only ``pid`` is used)."""

    pid: int = 333


def test_attach_accepts_a_process_like_object() -> None:
    app = Application()
    app.attach(_FakeProcess())
    assert app.process_id == 333


def test_two_applications_use_their_own_pid(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "MyApp"}])
    patch_uia(monkeypatch, uia)

    first = Application()
    second = Application()
    first_locator = first.window(name="MyApp")
    second_locator = second.window(name="MyApp")

    first.attach(111)
    second.attach(222)
    first_locator.find(wait=WaitConfig(0.0))
    second_locator.find(wait=WaitConfig(0.0))

    assert _recorded_pids(uia) == [111, 222]


def test_child_search_is_not_process_scoped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the top-level window search is pid-scoped; children are infinite."""
    uia = FakeUia(results=[{PropertyId.NAME: "Search"}])
    patch_uia(monkeypatch, uia)

    app = Application()
    app.attach(111)

    app.window(name="Main").child(ControlType.EDIT, name="Search").find(wait=WaitConfig(0.0))

    window_call, child_call = uia.find_all_args
    assert PropertyId.PROCESS_ID in _condition_properties(window_call[2])
    assert PropertyId.PROCESS_ID not in _condition_properties(child_call[2])


def test_repr_shows_live_pid_and_unattached_marker() -> None:
    app = Application()
    locator = app.window(name="MyApp")

    assert "process_id=<unattached>" in repr(locator)

    app.attach(111)

    assert "process_id=111" in repr(locator)


def test_not_found_error_includes_live_pid(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia(results=[])
    patch_uia(monkeypatch, uia)

    app = Application()
    app.attach(111)

    with pytest.raises(ElementNotFoundError, match="process_id=111"):
        app.window(name="MyApp").find(wait=WaitConfig(0.0))


def test_attach_is_safe_under_concurrent_reads() -> None:
    """The pid is lock-guarded: attach() and reads may interleave freely."""
    app = Application()
    errors: list[BaseException] = []

    def writer() -> None:
        for pid in (111, 222, 333):
            app.attach(pid)

    def reader() -> None:
        for _ in range(200):
            try:
                _ = app.process_id
            except ApplicationNotAttachedError:
                pass  # a read before the first attach is expected
            except BaseException as exc:
                errors.append(exc)

    threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []

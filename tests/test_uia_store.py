"""Unit tests for the per-thread ``Uia`` connection store.

``get_uia`` returns one connection per thread -- the single source used by both
entry points (the desktop and ``Application``) -- created on first use and reused
thereafter. These tests install a fake ``_Uia`` factory and a fresh per-thread
cache, so no COM stack is involved.
"""

import threading

import pytest  # noqa: TC002 -- used in runtime annotations (pytest.MonkeyPatch)

import juia._com.uia as uia_mod
from tests._fakes import FakeUia


def _isolate(monkeypatch: pytest.MonkeyPatch) -> list[FakeUia]:
    """Give the store a fresh per-thread cache and a recording fake factory."""
    monkeypatch.setattr(uia_mod, "_thread_state", threading.local())
    monkeypatch.setattr(uia_mod, "_ensure_com_initialized", lambda: None)
    created: list[FakeUia] = []

    def make_uia() -> FakeUia:
        fake = FakeUia()
        created.append(fake)
        return fake

    monkeypatch.setattr(uia_mod, "_Uia", make_uia)
    return created


def test_get_uia_reuses_one_connection_per_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    created = _isolate(monkeypatch)

    first = uia_mod.get_uia()
    second = uia_mod.get_uia()

    assert first is second
    assert len(created) == 1


def test_get_uia_gives_each_thread_its_own_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created = _isolate(monkeypatch)
    connections: list[object] = []

    def worker() -> None:
        connections.append(uia_mod.get_uia())

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(created) == 2
    assert connections[0] is not connections[1]

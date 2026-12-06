"""Unit tests for the wait strategies (no COM required)."""

from __future__ import annotations

import time

from simple_uia.timing import FixedDelay, NoWait, Poll


def test_no_wait_produces_once() -> None:
    calls = 0

    def produce() -> int:
        nonlocal calls
        calls += 1
        return calls

    result = NoWait().wait_for(produce, lambda _: False)
    assert result == 1
    assert calls == 1


def test_fixed_delay_sleeps_then_produces_once() -> None:
    start = time.perf_counter()
    result = FixedDelay(0.05).wait_for(lambda: "x", lambda _: False)
    elapsed = time.perf_counter() - start
    assert result == "x"
    assert elapsed >= 0.05


def test_poll_stops_when_satisfied() -> None:
    attempts = 0

    def produce() -> int:
        nonlocal attempts
        attempts += 1
        return attempts

    # Satisfied once produce returns 3.
    result = Poll(timeout=1.0, interval=0.001).wait_for(produce, lambda v: v >= 3)
    assert result == 3
    assert attempts == 3


def test_poll_returns_last_result_on_timeout() -> None:
    result = Poll(timeout=0.05, interval=0.01).wait_for(lambda: [], lambda found: len(found) >= 1)
    assert result == []

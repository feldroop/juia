"""Unit tests for wait configuration and the internal polling loop."""

import math
from types import SimpleNamespace

import pytest

from juia import timing
from juia.timing import (
    WaitConfig,
    _poll,
    _resolve_expect_wait_config,
    _resolve_wait_config,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _use_clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    clock = FakeClock()
    monkeypatch.setattr(
        timing,
        "time",
        SimpleNamespace(monotonic=clock.monotonic, sleep=clock.sleep),
    )
    return clock


# -- WaitConfig --------------------------------------------------------------


def test_wait_config_defaults() -> None:
    config = WaitConfig()
    assert config.timeout == 5.0
    assert config.interval == 0.1
    assert config.settle == 0.0


def test_wait_config_accepts_positional_arguments() -> None:
    config = WaitConfig(2.0, 0.05, 0.2)
    assert config.timeout == 2.0
    assert config.interval == 0.05
    assert config.settle == 0.2


def test_wait_config_allows_zero_timeout() -> None:
    assert WaitConfig(timeout=0.0).timeout == 0.0


def test_wait_config_allows_interval_larger_than_timeout() -> None:
    config = WaitConfig(timeout=0.1, interval=1.0)
    assert config.interval == 1.0


def test_wait_config_allows_settle_larger_than_timeout() -> None:
    config = WaitConfig(timeout=0.1, settle=1.0)
    assert config.settle == 1.0


@pytest.mark.parametrize("timeout", [-0.1, math.inf, math.nan])
def test_wait_config_rejects_invalid_timeout(timeout: float) -> None:
    with pytest.raises(ValueError, match="timeout"):
        WaitConfig(timeout=timeout)


@pytest.mark.parametrize("interval", [0.0, -0.1, math.inf, math.nan])
def test_wait_config_rejects_invalid_interval(interval: float) -> None:
    with pytest.raises(ValueError, match="interval"):
        WaitConfig(interval=interval)


@pytest.mark.parametrize("settle", [-0.1, math.inf, math.nan])
def test_wait_config_rejects_invalid_settle(settle: float) -> None:
    with pytest.raises(ValueError, match="settle"):
        WaitConfig(settle=settle)


def test_resolve_wait_config_uses_current_default(monkeypatch: pytest.MonkeyPatch) -> None:
    custom = WaitConfig(2.0, 0.05)
    monkeypatch.setattr(timing, "default_wait_config", custom)
    assert _resolve_wait_config(wait=None) is custom
    override = WaitConfig(1.0, 0.01)
    assert _resolve_wait_config(wait=override) is override


def test_resolve_expect_wait_config_uses_its_own_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    custom = WaitConfig(2.0, 0.05, 0.2)
    monkeypatch.setattr(timing, "default_wait_config", WaitConfig(60.0, 1.0))
    monkeypatch.setattr(timing, "default_expect_wait_config", custom)
    assert _resolve_expect_wait_config(wait=None) is custom
    override = WaitConfig(1.0, 0.01)
    assert _resolve_expect_wait_config(wait=override) is override


def test_wait_and_expectation_defaults_are_distinct() -> None:
    assert timing.default_wait_config is not timing.default_expect_wait_config
    assert timing.default_wait_config == timing.default_expect_wait_config


# -- _poll -------------------------------------------------------------------


def test_poll_returns_immediately_when_satisfied(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> int:
        nonlocal attempts
        attempts += 1
        return attempts

    poll = _poll(
        produce,
        lambda value: value >= 1,
        wait=WaitConfig(1.0, 0.1),
    )
    assert (poll.value, poll.satisfied) == (1, True)
    assert attempts == 1
    assert clock.sleeps == []


def test_poll_retries_until_satisfied(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    values = iter([1, 2, 3])

    poll = _poll(
        lambda: next(values),
        lambda value: value >= 3,
        wait=WaitConfig(1.0, 0.1),
    )
    assert (poll.value, poll.satisfied) == (3, True)
    assert clock.sleeps == [0.1, 0.1]


def test_poll_timeout_zero_tries_once(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> str:
        nonlocal attempts
        attempts += 1
        return "miss"

    poll = _poll(
        produce,
        lambda value: value == "hit",
        wait=WaitConfig(0.0, 0.1),
    )
    assert (poll.value, poll.satisfied) == ("miss", False)
    assert attempts == 1
    assert clock.sleeps == []


def test_poll_does_not_sleep_past_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> bool:
        nonlocal attempts
        attempts += 1
        return False

    poll = _poll(
        produce,
        lambda value: value,
        wait=WaitConfig(0.25, 0.1),
    )
    assert (poll.value, poll.satisfied) == (False, False)
    assert attempts == 3
    assert clock.sleeps == pytest.approx([0.1, 0.1, 0.05])
    assert clock.now == pytest.approx(0.25)


def test_poll_measures_interval_from_attempt_start(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)

    def produce() -> bool:
        clock.now += 0.04
        return False

    poll = _poll(
        produce,
        lambda value: value,
        wait=WaitConfig(0.15, 0.1),
    )
    assert poll.satisfied is False
    assert clock.sleeps[0] == pytest.approx(0.06)
    # One retry starts at t=0.10 and consumes the remaining time; its sleep is
    # clamped to the deadline.
    assert clock.sleeps[1] == pytest.approx(0.01)
    assert clock.now == pytest.approx(0.15)


def test_poll_requires_condition_to_stay_satisfied_for_settle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> bool:
        nonlocal attempts
        attempts += 1
        return True

    poll = _poll(
        produce,
        bool,
        wait=WaitConfig(timeout=1.0, interval=0.1, settle=0.2),
    )
    assert (poll.value, poll.satisfied) == (True, True)
    assert attempts == 3
    assert clock.sleeps == pytest.approx([0.1, 0.1])
    assert clock.now == pytest.approx(0.2)


def test_poll_resets_settle_window_when_condition_lapses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _use_clock(monkeypatch)
    values = iter([True, True, False, True, True, True])

    poll = _poll(
        lambda: next(values),
        bool,
        wait=WaitConfig(timeout=2.0, interval=0.25, settle=0.5),
    )
    assert (poll.value, poll.satisfied) == (True, True)
    assert clock.sleeps == pytest.approx([0.25] * 5)
    assert clock.now == pytest.approx(1.25)


def test_poll_settle_counts_against_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> bool:
        nonlocal attempts
        attempts += 1
        return True

    poll = _poll(
        produce,
        bool,
        wait=WaitConfig(timeout=0.15, interval=0.1, settle=0.2),
    )
    assert (poll.value, poll.satisfied) == (True, False)
    assert attempts == 2
    assert clock.sleeps == pytest.approx([0.1, 0.05])


def test_poll_settle_with_zero_timeout_tries_once(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)

    poll = _poll(
        lambda: True,
        bool,
        wait=WaitConfig(timeout=0.0, interval=0.1, settle=0.1),
    )
    assert (poll.value, poll.satisfied) == (True, False)
    assert clock.sleeps == []

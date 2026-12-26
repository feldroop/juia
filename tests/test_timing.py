"""Unit tests for wait configuration and the polling API."""

import math
from types import SimpleNamespace

import pytest

from juia import PollResult, WaitConfig, WaitDefaults, poll, timing
from juia.timing import _resolve_wait_config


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


@pytest.mark.parametrize(
    ("timeout", "settle"),
    [(0.0, 0.1), (0.1, 0.1), (0.1, 1.0)],
)
def test_wait_config_rejects_settle_not_less_than_timeout(timeout: float, settle: float) -> None:
    with pytest.raises(ValueError, match="settle"):
        WaitConfig(timeout=timeout, settle=settle)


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


def test_wait_defaults_start_with_independent_default_configs() -> None:
    defaults = WaitDefaults()
    assert defaults.find == WaitConfig()
    assert defaults.expect == WaitConfig()
    assert defaults.expect_screenshot == WaitConfig(interval=0.2, settle=0.2)
    assert defaults.poll == WaitConfig()
    configs = (defaults.find, defaults.expect, defaults.expect_screenshot, defaults.poll)
    assert len({id(config) for config in configs}) == len(configs)


def test_module_defaults_has_one_config_per_operation_family() -> None:
    assert isinstance(timing.defaults, WaitDefaults)
    configs = (
        timing.defaults.find,
        timing.defaults.expect,
        timing.defaults.expect_screenshot,
        timing.defaults.poll,
    )
    assert len({id(config) for config in configs}) == len(configs)


def test_resolve_wait_config_uses_given_default_and_prefers_override() -> None:
    default = WaitConfig(2.0, 0.05)
    assert _resolve_wait_config(wait=None, default=default) is default
    override = WaitConfig(1.0, 0.01)
    assert _resolve_wait_config(wait=override, default=default) is override


# -- poll --------------------------------------------------------------------


def test_poll_returns_immediately_when_satisfied(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> int:
        nonlocal attempts
        attempts += 1
        return attempts

    result = poll(
        produce,
        lambda value: value >= 1,
        wait=WaitConfig(1.0, 0.1),
    )
    assert (result.value, result.satisfied) == (1, True)
    assert attempts == 1
    assert clock.sleeps == []


def test_poll_retries_until_satisfied(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    values = iter([1, 2, 3])

    result = poll(
        lambda: next(values),
        lambda value: value >= 3,
        wait=WaitConfig(1.0, 0.1),
    )
    assert (result.value, result.satisfied) == (3, True)
    assert clock.sleeps == [0.1, 0.1]


def test_poll_timeout_zero_tries_once(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> str:
        nonlocal attempts
        attempts += 1
        return "miss"

    result = poll(
        produce,
        lambda value: value == "hit",
        wait=WaitConfig(0.0, 0.1),
    )
    assert (result.value, result.satisfied) == ("miss", False)
    assert attempts == 1
    assert clock.sleeps == []


def test_poll_does_not_sleep_past_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> bool:
        nonlocal attempts
        attempts += 1
        return False

    result = poll(
        produce,
        lambda value: value,
        wait=WaitConfig(0.25, 0.1),
    )
    assert (result.value, result.satisfied) == (False, False)
    assert attempts == 3
    assert clock.sleeps == pytest.approx([0.1, 0.1, 0.05])
    assert clock.now == pytest.approx(0.25)


def test_poll_measures_interval_from_attempt_start(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)

    def produce() -> bool:
        clock.now += 0.04
        return False

    result = poll(
        produce,
        lambda value: value,
        wait=WaitConfig(0.15, 0.1),
    )
    assert result.satisfied is False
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

    result = poll(
        produce,
        bool,
        wait=WaitConfig(timeout=1.0, interval=0.1, settle=0.2),
    )
    assert (result.value, result.satisfied) == (True, True)
    assert attempts == 3
    assert clock.sleeps == pytest.approx([0.1, 0.1])
    assert clock.now == pytest.approx(0.2)


def test_poll_resets_settle_window_when_condition_lapses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _use_clock(monkeypatch)
    values = iter([True, True, False, True, True, True])

    result = poll(
        lambda: next(values),
        bool,
        wait=WaitConfig(timeout=2.0, interval=0.25, settle=0.5),
    )
    assert (result.value, result.satisfied) == (True, True)
    assert clock.sleeps == pytest.approx([0.25] * 5)
    assert clock.now == pytest.approx(1.25)


def test_poll_confirms_settle_before_the_next_interval_tick(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> bool:
        nonlocal attempts
        attempts += 1
        return True

    result = poll(
        produce,
        bool,
        wait=WaitConfig(timeout=0.5, interval=1.0, settle=0.2),
    )
    assert (result.value, result.satisfied) == (True, True)
    assert attempts == 2
    assert clock.sleeps == pytest.approx([0.2])
    assert clock.now == pytest.approx(0.2)


def test_poll_lapse_at_settle_confirmation_restarts_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _use_clock(monkeypatch)
    values = iter([True, False])

    result = poll(
        lambda: next(values),
        bool,
        wait=WaitConfig(timeout=1.0, interval=1.0, settle=0.2),
    )
    assert (result.value, result.satisfied) == (False, False)
    assert clock.sleeps == pytest.approx([0.2, 0.8])
    assert clock.now == pytest.approx(1.0)


def test_poll_settle_must_confirm_before_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _use_clock(monkeypatch)
    attempts = 0

    def produce() -> bool:
        nonlocal attempts
        attempts += 1
        return attempts >= 3

    result = poll(
        produce,
        bool,
        wait=WaitConfig(timeout=0.5, interval=0.1, settle=0.3),
    )
    assert (result.value, result.satisfied) == (True, False)
    assert clock.sleeps == pytest.approx([0.1, 0.1, 0.1, 0.1, 0.1])
    assert clock.now == pytest.approx(0.5)


def test_poll_returns_poll_result(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_clock(monkeypatch)
    result = poll(lambda: "value", lambda value: value == "value")
    assert isinstance(result, PollResult)
    assert (result.value, result.satisfied) == ("value", True)


def test_poll_uses_defaults_poll_when_wait_is_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing.defaults, "poll", WaitConfig(0.0, 0.1))
    attempts = 0

    def produce() -> int:
        nonlocal attempts
        attempts += 1
        return attempts

    result = poll(produce, lambda value: value > 1)
    assert (result.value, result.satisfied) == (1, False)
    assert attempts == 1


def test_poll_per_call_wait_overrides_defaults_poll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing.defaults, "poll", WaitConfig(60.0, 0.1))
    _use_clock(monkeypatch)
    values = iter([False, True])
    result = poll(lambda: next(values), bool, wait=WaitConfig(1.0, 0.1))
    assert (result.value, result.satisfied) == (True, True)


def test_poll_propagates_produce_and_predicate_exceptions() -> None:
    def fail() -> bool:
        raise RuntimeError("produce failed")

    with pytest.raises(RuntimeError, match="produce failed"):
        poll(fail, bool)

    def predicate(_value: object) -> bool:
        raise ValueError("predicate failed")

    with pytest.raises(ValueError, match="predicate failed"):
        poll(lambda: True, predicate)

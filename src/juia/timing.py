"""Waiting and polling configuration.

Finders, expectations, and :func:`poll` poll until a result satisfies them or
the configured timeout elapses. Their timing is controlled by a
:class:`WaitConfig` passed per call (``wait=...``) or by the process-wide
:data:`defaults` object, which has one config per operation family.

Input pacing (mouse/keyboard delays) is separate and lives in those modules.
"""

import math
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable

_DEFAULT_TIMEOUT: Final = 5.0
_DEFAULT_INTERVAL: Final = 0.1
_DEFAULT_SETTLE: Final = 0.0
_SCREENSHOT_INTERVAL: Final = 0.2
_SCREENSHOT_SETTLE: Final = 0.2


@dataclass(frozen=True, slots=True)
class WaitConfig:
    """Time budget and polling settings for a wait, in seconds.

    ``timeout`` is the maximum total time to wait. A timeout of ``0`` means
    "try once, without retrying". ``interval`` is the delay between attempt
    starts; the first attempt always happens immediately. ``settle`` is how
    long a satisfied condition must remain satisfied before the wait succeeds;
    ``0`` means it succeeds on the first satisfying attempt. A non-zero
    ``settle`` must be less than ``timeout`` so the confirming probe can occur
    before the deadline.
    """

    timeout: float = _DEFAULT_TIMEOUT
    interval: float = _DEFAULT_INTERVAL
    settle: float = _DEFAULT_SETTLE

    def __post_init__(self) -> None:
        if not math.isfinite(self.timeout) or self.timeout < 0:
            raise ValueError("timeout must be a finite non-negative number")
        if not math.isfinite(self.interval) or self.interval <= 0:
            raise ValueError("interval must be a finite positive number")
        if not math.isfinite(self.settle) or self.settle < 0:
            raise ValueError("settle must be a finite non-negative number")
        if self.settle > 0 and self.settle >= self.timeout:
            raise ValueError("settle must be 0 or less than timeout")


@dataclass(slots=True)
class WaitDefaults:
    """Process-wide default wait configurations, grouped by operation family.

    Fields are read at call time; assign a new :class:`WaitConfig` to a field to
    change that family's default process-wide. An explicit ``wait=`` argument
    always overrides the default.
    """

    #: Used by ``find``, ``find_all``, ``exists``, and locator resolution in ``expect``.
    find: WaitConfig = field(default_factory=WaitConfig)
    #: Used by non-screenshot assertions on ``expect(...)``.
    expect: WaitConfig = field(default_factory=WaitConfig)
    #: Used by screenshot expectations on ``expect(...)``, not ``take_screenshot()``.
    expect_screenshot: WaitConfig = field(
        default_factory=lambda: WaitConfig(interval=_SCREENSHOT_INTERVAL, settle=_SCREENSHOT_SETTLE)
    )
    #: Used by the public :func:`poll` helper.
    poll: WaitConfig = field(default_factory=WaitConfig)


#: Process-wide wait defaults. Read at call time.
defaults: WaitDefaults = WaitDefaults()


def _resolve_wait_config(*, wait: WaitConfig | None, default: WaitConfig) -> WaitConfig:
    return default if wait is None else wait


@dataclass(frozen=True, slots=True)
class PollResult[T]:
    """Last value produced by a poll and whether it satisfied the wait."""

    value: T
    satisfied: bool


def poll[T](
    produce: Callable[[], T],
    is_satisfied: Callable[[T], bool],
    *,
    wait: WaitConfig | None = None,
) -> PollResult[T]:
    """Call ``produce`` until ``is_satisfied`` holds for the settle duration.

    The first attempt happens immediately. After each attempt the call sleeps
    until the next attempt or settle confirmation is due, clamped so it never
    sleeps past the deadline. Timing uses ``wait``, or :attr:`defaults.poll`
    when omitted.

    Returns the last produced value and whether it satisfied the wait. A timeout
    is reported as ``PollResult(satisfied=False)`` rather than raised; exceptions
    from ``produce`` or ``is_satisfied`` propagate unchanged.
    """
    config = _resolve_wait_config(wait=wait, default=defaults.poll)
    return _poll(produce, is_satisfied, wait=config)


def _poll[T](
    produce: Callable[[], T],
    is_satisfied: Callable[[T], bool],
    *,
    wait: WaitConfig,
) -> PollResult[T]:
    """Call ``produce`` until satisfied for ``settle`` seconds or the deadline passes.

    The first attempt happens immediately. A satisfying result opens a
    stability window that must last ``wait.settle`` seconds; an unsatisfying
    result resets it. After an attempt, sleep until the next interval tick or,
    while waiting out a stability window, the settle confirmation time,
    whichever comes first. Never sleep past the deadline. Returns the last
    produced value and whether it was satisfied for the required duration.
    """
    deadline = time.monotonic() + wait.timeout
    satisfied_since: float | None = None
    while True:
        attempt_start = time.monotonic()
        result = produce()
        now = time.monotonic()
        if is_satisfied(result):
            if satisfied_since is None:
                satisfied_since = now
            if now - satisfied_since >= wait.settle:
                return PollResult(value=result, satisfied=True)
        else:
            satisfied_since = None

        remaining = deadline - now
        if remaining <= 0:
            return PollResult(value=result, satisfied=False)

        next_due = attempt_start + wait.interval
        if satisfied_since is not None:
            next_due = min(next_due, satisfied_since + wait.settle)
        sleep_for = min(max(next_due - now, 0.0), remaining)
        if sleep_for > 0:
            time.sleep(sleep_for)
        if time.monotonic() >= deadline:
            return PollResult(value=result, satisfied=False)

"""Waiting and polling configuration.

Finders and element-state waits poll until a result satisfies them or the
configured timeout elapses. Their timing is controlled by a :class:`WaitConfig`
passed per call (``wait=...``) or by the process-wide
:data:`default_wait_config`.

Input pacing (mouse/keyboard delays) is separate and lives in those modules.
"""

import math
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable

_DEFAULT_TIMEOUT: Final = 5.0
_DEFAULT_INTERVAL: Final = 0.1


@dataclass(frozen=True, slots=True)
class WaitConfig:
    """Time budget and polling interval for a wait, in seconds.

    ``timeout`` is the maximum total time to wait. A timeout of ``0`` means
    "try once, without retrying". ``interval`` is the delay between attempt
    starts; the first attempt always happens immediately.
    """

    timeout: float = _DEFAULT_TIMEOUT
    interval: float = _DEFAULT_INTERVAL

    def __post_init__(self) -> None:
        if not math.isfinite(self.timeout) or self.timeout < 0:
            raise ValueError("timeout must be a finite non-negative number")
        if not math.isfinite(self.interval) or self.interval <= 0:
            raise ValueError("interval must be a finite positive number")


#: Default configuration for polling waits. Read at call time; assign a new
#: :class:`WaitConfig` to change the default process-wide.
default_wait_config: WaitConfig = WaitConfig()


def _resolve_wait_config(*, wait: WaitConfig | None) -> WaitConfig:
    return default_wait_config if wait is None else wait


def _poll[T](
    produce: Callable[[], T],
    is_satisfied: Callable[[T], bool],
    *,
    wait: WaitConfig,
) -> tuple[T, bool]:
    """Call ``produce`` until satisfied or the deadline passes.

    The first attempt happens immediately. After a failed attempt, sleep only
    until the next attempt is due, clamped so it never sleeps past the deadline.
    Returns the last produced value and whether it was satisfied.
    """
    deadline = time.monotonic() + wait.timeout
    while True:
        attempt_start = time.monotonic()
        result = produce()
        if is_satisfied(result):
            return result, True

        now = time.monotonic()
        remaining = deadline - now
        if remaining <= 0:
            return result, False

        next_attempt_delay = max(wait.interval - (now - attempt_start), 0.0)
        sleep_for = min(next_attempt_delay, remaining)
        if sleep_for > 0:
            time.sleep(sleep_for)
        if time.monotonic() >= deadline:
            return result, False

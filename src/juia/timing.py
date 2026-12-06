"""Waiting and wait strategies.

Finders decide *how* to wait for results by composing a :class:`WaitStrategy`
rather than baking the behaviour into the elements themselves. Both
:meth:`Locator.find <juia.locator.Locator.find>` and
:meth:`Locator.find_all <juia.locator.Locator.find_all>` accept a
``wait=`` argument, so the polling/delay behaviour is fully customizable per
call (or globally via :data:`default_find_wait` / :data:`default_find_all_wait`).

Element-level waits (:meth:`~juia.element.Element.wait_until`,
:meth:`~juia.element.Element.wait_until_gone`) poll a live element's state;
they take a plain :class:`ElementCondition` (any
``Callable[[Element], bool]``) plus a couple of built-in conditions
(:class:`IsEnabled`, :class:`HasValue`, :class:`HasName`) for the common cases.
"""

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Callable

_DEFAULT_TIMEOUT: Final = 5.0
_DEFAULT_INTERVAL: Final = 0.1


@runtime_checkable
class WaitStrategy(Protocol):
    """Strategy controlling how a finder waits for its result.

    Implementations repeatedly call ``produce`` and use ``is_satisfied`` to decide
    when an acceptable result has been obtained. They always return the most
    recent result, even if it never became satisfactory (finders then decide
    whether an unsatisfactory result is an error).
    """

    def wait_for[T](self, produce: Callable[[], T], is_satisfied: Callable[[T], bool]) -> T: ...


class NoWait:
    """Produce the result exactly once, without waiting."""

    def wait_for[T](self, produce: Callable[[], T], is_satisfied: Callable[[T], bool]) -> T:  # noqa: ARG002
        return produce()


@dataclass(frozen=True, slots=True)
class FixedDelay:
    """Sleep for a fixed delay, then produce the result once."""

    delay: float

    def wait_for[T](self, produce: Callable[[], T], is_satisfied: Callable[[T], bool]) -> T:  # noqa: ARG002
        time.sleep(self.delay)
        return produce()


@dataclass(frozen=True, slots=True)
class Poll:
    """Poll until the result is satisfactory or ``timeout`` seconds elapse.

    Returns the last produced result regardless of satisfaction.
    """

    timeout: float = _DEFAULT_TIMEOUT
    interval: float = _DEFAULT_INTERVAL

    def wait_for[T](self, produce: Callable[[], T], is_satisfied: Callable[[T], bool]) -> T:
        deadline = time.perf_counter() + self.timeout
        while True:
            result = produce()
            if is_satisfied(result):
                return result
            if time.perf_counter() >= deadline:
                return result
            time.sleep(self.interval)


#: Default strategy for ``Locator.find``: poll until at least one match appears.
default_find_wait: WaitStrategy = Poll()

#: Default strategy for ``Locator.find_all``: return immediately.
default_find_all_wait: WaitStrategy = NoWait()

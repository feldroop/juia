"""Minimal native-window access through Win32 HWNDs.

This is an explicit escape hatch for UI that cannot be driven through UIA. It
does not participate in juia's UIA model: there are no locators, patterns,
expectations or fallback from `juia.element.Element`. A
`NativeWindow` is a live raw handle and its properties are one-shot
reads.

The module only knows HWND-level windows. It cannot see custom-drawn content or
controls without their own HWND. Finding is immediate; use
`juia.timing.poll` to wait for a window. Mouse and keyboard input stay in
`juia.mouse` and `juia.keyboard`.

See `docs/decisions/native-windows.md` for implementation notes.
"""

import logging
import math
from dataclasses import dataclass
from typing import NoReturn

from juia import mouse as _mouse
from juia._com import win32 as _win32
from juia.conditions import StringMatch, _string_matches
from juia.exceptions import (
    NativeWindowError,
    NativeWindowNotAvailableError,
    NativeWindowTimeoutError,
)
from juia.geometry import Point, Rectangle
from juia.mouse import MouseButton

_log = logging.getLogger(__name__)

#: Bounded wait for the text/message helpers that do not take a timeout argument.
_MESSAGE_TIMEOUT = 1.0


@dataclass(frozen=True, slots=True)
class NativeWindow:
    """A live raw HWND.

    Construct directly from an existing handle or obtain one from
    `find_windows`. Handles are not durable identities: a closed HWND can
    later be reused by Windows, so resolve again instead of storing a
    `NativeWindow` across an application restart.
    """

    handle: int

    def __post_init__(self) -> None:
        if isinstance(self.handle, bool) or not isinstance(self.handle, int) or self.handle <= 0:
            raise ValueError(f"handle must be a positive integer HWND (got {self.handle!r}).")

    def __repr__(self) -> str:
        return f"{type(self).__name__}(handle=0x{self.handle:X})"

    # -- Common properties ---------------------------------------------------

    @property
    def is_alive(self) -> bool:
        """Whether the handle still identifies an existing window.

        HWND reuse cannot be detected: a reused handle reports as alive.
        """
        value = _win32.is_window(self.handle)
        _log.debug("%r is_alive -> %s", self, value)
        return value

    @property
    def text(self) -> str:
        """The window caption or control text.

        Only cooperative windows/controls answer the text request. Long text is
        capped at 1,048,576 characters. Raises `NativeWindowNotAvailableError`
        if the window no longer exists, `NativeWindowTimeoutError` if it does not
        respond in time, and `NativeWindowError` on other failures.
        """
        self._require_alive()
        try:
            value = _win32.window_text(self.handle, _timeout_ms(_MESSAGE_TIMEOUT))
        except OSError as exc:
            _raise_native(self, "read text", exc)
        _log.debug("%r read text -> %r", self, value)
        return value

    @property
    def class_name(self) -> str:
        """The window class name.

        Raises `NativeWindowNotAvailableError` if the window no longer exists
        and `NativeWindowError` on other failures.
        """
        self._require_alive()
        try:
            value = _win32.window_class_name(self.handle)
        except OSError as exc:
            _raise_native(self, "read class_name", exc)
        _log.debug("%r read class_name -> %r", self, value)
        return value

    @property
    def control_id(self) -> int:
        """The dialog control identifier (`0` if it has none).

        Raises `NativeWindowNotAvailableError` if the window no longer exists
        and `NativeWindowError` on other failures.
        """
        self._require_alive()
        try:
            value = _win32.window_control_id(self.handle)
        except OSError as exc:
            _raise_native(self, "read control_id", exc)
        _log.debug("%r read control_id -> %d", self, value)
        return value

    @property
    def process_id(self) -> int:
        """The id of the process that owns the window.

        Raises `NativeWindowNotAvailableError` if the window no longer exists
        and `NativeWindowError` on other failures.
        """
        self._require_alive()
        try:
            value = _win32.window_process_id(self.handle)
        except OSError as exc:
            _raise_native(self, "read process_id", exc)
        _log.debug("%r read process_id -> %d", self, value)
        return value

    @property
    def rectangle(self) -> Rectangle:
        """The window rectangle in physical screen pixels.

        For top-level windows this can include invisible resize borders. Raises
        `NativeWindowNotAvailableError` if the window no longer exists and
        `NativeWindowError` on other failures.
        """
        self._require_alive()
        try:
            value = _win32.window_rectangle(self.handle)
        except OSError as exc:
            _raise_native(self, "read rectangle", exc)
        rect = Rectangle(*value)
        _log.debug("%r read rectangle -> %r", self, rect)
        return rect

    @property
    def is_visible(self) -> bool:
        """Whether the window and all its ancestors are visible.

        Raises `NativeWindowNotAvailableError` if the window no longer exists
        and `NativeWindowError` on other failures.
        """
        self._require_alive()
        try:
            value = _win32.is_window_visible(self.handle)
        except OSError as exc:
            _raise_native(self, "read is_visible", exc)
        _log.debug("%r read is_visible -> %s", self, value)
        return value

    @property
    def is_enabled(self) -> bool:
        """Whether the window itself is enabled; ancestors are not considered.

        Raises `NativeWindowNotAvailableError` if the window no longer exists
        and `NativeWindowError` on other failures.
        """
        self._require_alive()
        try:
            value = _win32.is_window_enabled(self.handle)
        except OSError as exc:
            _raise_native(self, "read is_enabled", exc)
        _log.debug("%r read is_enabled -> %s", self, value)
        return value

    # -- Actions -------------------------------------------------------------

    def click(
        self,
        button: MouseButton = MouseButton.LEFT,
        *,
        offset: Point | tuple[int, int] | None = None,
    ) -> None:
        """Physically click the window at its rectangle centre or a relative offset.

        `offset` is relative to the rectangle's top-left corner. Raises
        `ValueError` if `offset` is outside the rectangle, `NativeWindowError`
        if the rectangle is empty, and `NativeWindowNotAvailableError` if the
        window no longer exists.
        """
        point = self._point(offset)
        _log.debug("%r click button=%s offset=%s point=%s", self, button.name, offset, point)
        _mouse.click(button, point)

    def double_click(
        self,
        button: MouseButton = MouseButton.LEFT,
        *,
        offset: Point | tuple[int, int] | None = None,
    ) -> None:
        """Physically double-click the window at its rectangle centre or a relative offset.

        `offset` is relative to the rectangle's top-left corner. Raises
        `ValueError` if `offset` is outside the rectangle, `NativeWindowError`
        if the rectangle is empty, and `NativeWindowNotAvailableError` if the
        window no longer exists.
        """
        point = self._point(offset)
        _log.debug("%r double_click button=%s offset=%s point=%s", self, button.name, offset, point)
        _mouse.double_click(button, point)

    def hover(self, *, offset: Point | tuple[int, int] | None = None) -> None:
        """Move the cursor over the window at its centre or a relative offset.

        `offset` is relative to the rectangle's top-left corner. Raises
        `ValueError` if `offset` is outside the rectangle, `NativeWindowError`
        if the rectangle is empty, and `NativeWindowNotAvailableError` if the
        window no longer exists.
        """
        point = self._point(offset)
        _log.debug("%r hover offset=%s point=%s", self, offset, point)
        _mouse.hover(point)

    def activate(self) -> None:
        """Bring the window's top-level window to the foreground.

        A minimized window is restored asynchronously: the call returns once
        the restore is requested. Otherwise Windows is asked to foreground the
        window and the result is verified. Raises `NativeWindowError` if the
        window has no top-level window, the restore cannot be requested, or
        the foreground lock refuses the request; clicking remains the fallback.
        Raises `NativeWindowNotAvailableError` if the window no longer exists.
        """
        self._require_alive()
        try:
            root = _win32.root_window(self.handle)
        except OSError as exc:
            _raise_native(self, "find its top-level window", exc)
        if not root:
            self._require_alive()
            raise NativeWindowError(f"{self!r} has no top-level window to activate.")
        _log.debug("%r activate root=0x%X", self, root)
        try:
            if _win32.is_minimized(root):
                if not _win32.restore_window(root):
                    self._require_alive()
                    raise NativeWindowError(f"{self!r} could not request restoring its window.")
                return
            if _win32.get_foreground_window() == root:
                return
            accepted = _win32.set_foreground_window(root)
            if not accepted or _win32.get_foreground_window() != root:
                raise NativeWindowError(
                    f"{self!r} could not be activated: Windows kept another window foreground."
                )
        except OSError as exc:
            _raise_native(self, "activate", exc)

    def set_text(self, text: str) -> None:
        """Write caption/control text.

        Only cooperative windows/controls apply the text; this does not type
        the text and does not verify the resulting value. Raises
        `NativeWindowNotAvailableError` if the window no longer exists,
        `NativeWindowTimeoutError` if it does not respond in time, and
        `NativeWindowError` if the text is rejected or another failure occurs.
        """
        self._require_alive()
        try:
            _win32.set_window_text(self.handle, text, _timeout_ms(_MESSAGE_TIMEOUT))
        except OSError as exc:
            _raise_native(self, "set text", exc)
        _log.debug("%r set_text %r", self, text)

    def close(self) -> None:
        """Request a graceful close.

        Returns once the close request is queued. It neither waits for the
        window to disappear nor confirms that the application accepted the
        request. Raises `NativeWindowNotAvailableError` if the window no longer
        exists and `NativeWindowError` if the request cannot be queued.
        """
        self._require_alive()
        try:
            _win32.post_message(self.handle, _win32.WM_CLOSE, 0, 0)
        except OSError as exc:
            _raise_native(self, "post WM_CLOSE", exc)
        _log.debug("%r close (WM_CLOSE posted)", self)

    def send_message(
        self,
        message: int,
        wparam: int = 0,
        lparam: int = 0,
        *,
        timeout: float = _MESSAGE_TIMEOUT,
    ) -> int:
        """Send a message synchronously with a bounded wait and return its result.

        This is a raw escape hatch for scalar Win32 messages; pointer-carrying
        messages are not supported. `timeout` is in seconds and must be finite
        and greater than zero; it bounds cross-thread sends only (a window
        owned by the calling thread is called directly). Raises `ValueError`
        for an invalid timeout, `NativeWindowNotAvailableError` if the window
        no longer exists, `NativeWindowTimeoutError` if the send times out, and
        `NativeWindowError` on other failures.
        """
        timeout_ms = _timeout_ms(timeout)
        self._require_alive()
        try:
            result = _win32.send_message(self.handle, message, wparam, lparam, timeout_ms)
        except OSError as exc:
            _raise_native(self, f"send message 0x{message:X}", exc)
        _log.debug(
            "%r send_message 0x%X wparam=0x%X lparam=0x%X -> 0x%X",
            self,
            message,
            wparam,
            lparam,
            result,
        )
        return result

    def post_message(self, message: int, wparam: int = 0, lparam: int = 0) -> None:
        """Queue a message for the window without waiting.

        Raises `NativeWindowNotAvailableError` if the window no longer exists
        and `NativeWindowError` if the message cannot be queued.
        """
        self._require_alive()
        try:
            _win32.post_message(self.handle, message, wparam, lparam)
        except OSError as exc:
            _raise_native(self, f"post message 0x{message:X}", exc)
        _log.debug("%r post_message 0x%X wparam=0x%X lparam=0x%X", self, message, wparam, lparam)

    # -- Private helpers -----------------------------------------------------

    def _require_alive(self) -> None:
        if not _win32.is_window(self.handle):
            raise NativeWindowNotAvailableError(
                f"{self!r} no longer identifies an existing window."
            )

    def _point(self, offset: Point | tuple[int, int] | None) -> Point:
        rect = self.rectangle
        if rect.width <= 0 or rect.height <= 0:
            raise NativeWindowError(f"{self!r} has an empty rectangle {rect!r}.")
        if offset is None:
            return rect.center
        if isinstance(offset, tuple):
            offset = Point(*offset)
        if not (0 <= offset.x <= rect.width) or not (0 <= offset.y <= rect.height):
            raise ValueError(
                f"Offset {offset!r} is outside the window rectangle {rect!r} for {self!r}."
            )
        return Point(int(rect.left + offset.x), int(rect.top + offset.y))


def find_windows(
    *,
    within: NativeWindow | None = None,
    process_id: int | None = None,
    class_name: StringMatch | None = None,
    text: StringMatch | None = None,
    control_id: int | None = None,
    is_visible: bool | None = None,
    is_enabled: bool | None = None,
) -> list[NativeWindow]:
    """Return native windows matching all supplied criteria.

    Without `within` this enumerates top-level windows; with it, all native
    descendants of that window. The result is an immediate snapshot in Win32
    enumeration order. Use `juia.timing.poll` to wait for window
    appearance or disappearance.

    `text` matches the top-level window caption for top-level searches and
    control text for descendants; text reads are capped at 1,048,576
    characters. Candidates that disappear during the search are skipped. A
    candidate's read timeout propagates as `NativeWindowTimeoutError`. Raises
    `NativeWindowNotAvailableError` if `within` no longer exists.
    """
    if within is None:
        top_level = True
        handles = _win32.all_top_level_window_handles()
        scope = "top-level"
    else:
        within._require_alive()
        top_level = False
        handles = _win32.child_window_handles(within.handle)
        scope = f"descendants of {within!r}"

    matches = [
        NativeWindow(handle)
        for handle in handles
        if _matches(
            handle,
            top_level=top_level,
            process_id=process_id,
            class_name=class_name,
            text=text,
            control_id=control_id,
            is_visible=is_visible,
            is_enabled=is_enabled,
        )
    ]
    _log.debug("find_windows %s -> %d match(es)", scope, len(matches))
    return matches


# -- Private helpers ---------------------------------------------------------


def _timeout_ms(timeout: float) -> int:
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError(f"timeout must be finite and greater than 0 (got {timeout!r}).")
    return min(max(1, int(timeout * 1000)), 0xFFFFFFFF)


def _raise_native(window: NativeWindow, action: str, exc: OSError) -> NoReturn:
    if not _win32.is_window(window.handle):
        raise NativeWindowNotAvailableError(
            f"{window!r} no longer identifies an existing window."
        ) from exc
    if isinstance(exc, TimeoutError):
        raise NativeWindowTimeoutError(f"{window!r} {action}: {exc}") from exc
    raise NativeWindowError(f"{window!r} could not {action}: {exc}") from exc


def _matches(
    hwnd: int,
    *,
    top_level: bool,
    process_id: int | None,
    class_name: StringMatch | None,
    text: StringMatch | None,
    control_id: int | None,
    is_visible: bool | None,
    is_enabled: bool | None,
) -> bool:
    if not _win32.is_window(hwnd):
        return False  # the window disappeared during enumeration
    try:
        if not _properties_match(
            hwnd,
            process_id=process_id,
            class_name=class_name,
            control_id=control_id,
            is_visible=is_visible,
            is_enabled=is_enabled,
        ):
            return False
        if text is not None:
            if top_level:
                actual = _win32.window_caption(hwnd)
            else:
                actual = _win32.window_text(hwnd, _timeout_ms(_MESSAGE_TIMEOUT))
            if not _string_matches(actual, text):
                return False
    except OSError as exc:
        try:
            _raise_native(NativeWindow(hwnd), "read window properties", exc)
        except NativeWindowNotAvailableError:
            return False
    return True


def _properties_match(
    hwnd: int,
    *,
    process_id: int | None,
    class_name: StringMatch | None,
    control_id: int | None,
    is_visible: bool | None,
    is_enabled: bool | None,
) -> bool:
    if process_id is not None and _win32.window_process_id(hwnd) != process_id:
        return False
    if class_name is not None and not _string_matches(_win32.window_class_name(hwnd), class_name):
        return False
    if control_id is not None and _win32.window_control_id(hwnd) != control_id:
        return False
    if is_visible is not None and _win32.is_window_visible(hwnd) != is_visible:
        return False
    return is_enabled is None or _win32.is_window_enabled(hwnd) == is_enabled


__all__ = [
    "NativeWindow",
    "NativeWindowError",
    "NativeWindowNotAvailableError",
    "NativeWindowTimeoutError",
    "find_windows",
]

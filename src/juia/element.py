"""The live :class:`Element` type.

An ``Element`` is a UI Automation element that has been *resolved* to a live
native COM element. You obtain one by calling :meth:`Locator.find` (or
:meth:`Locator.find_all`) on a :class:`~juia.locator.Locator` spec.

``Element`` exposes the common live surface (properties, ``patterns``) and is the
base class for the typed controls (:class:`Button`, :class:`TextBox`, ...), which
add control-specific capabilities. Property reads always hit COM live; nothing is
memoized, so values reflect the current UI state.
"""

import logging
import sys
import time
from typing import TYPE_CHECKING, Self

from PIL import ImageGrab

from juia import draw, keyboard, mouse
from juia._com.win32 import SMTO_NORMAL, WM_NULL, send_message_timeout
from juia.conditions import Criteria
from juia.enums import ControlType, PatternId, PropertyId, TreeScope
from juia.exceptions import (
    ElementNotAvailableError,
    ElementNotFoundError,
    JuiaError,
    NoClickablePointError,
    PatternNotSupportedError,
    PropertyNotSupportedError,
    WaitTimeoutError,
    _raise_with_context,
)
from juia.geometry import Point, Rectangle
from juia.key_sequence import KeySequence, _ChordStep, _KeysStep, _TextStep
from juia.mouse import MouseButton, WheelDirection
from juia.patterns.registry import Patterns
from juia.properties import Properties
from juia.subtree import DEFAULT_MAX_DEPTH, TreeNode, collect_subtree, write_subtree
from juia.timing import Poll

_log = logging.getLogger(__name__)


if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import TextIO

    from PIL import Image

    from juia._com.uia import NativeElement, Uia
    from juia.locator import Locator


class Element:
    """A live UI Automation element and base class for typed controls."""

    def __init__(
        self,
        uia: Uia,
        native_element: NativeElement,
        *,
        criteria: Criteria | None = None,
    ) -> None:
        self._uia = uia
        self._native_element = native_element
        self._criteria = criteria
        self._patterns = Patterns(self)
        self._properties = Properties(self)

    # -- Element resolution from external sources ---------------------------

    @classmethod
    def from_point(cls, x: int, y: int) -> Element:
        """Return the element at screen coordinates ``(x, y)``.

        Wraps ``IUIAutomation::ElementFromPoint``. The point is in physical
        screen coordinates -- the same space as :func:`juia.mouse.get_position`
        and :class:`juia.geometry.Point`. Use this for hit-testing: "what is
        under the cursor right now?".

        Returns the element wrapped in its typed control class (e.g.
        :class:`Button`) when the control type is known, falling back to a
        generic :class:`Element`. Call against a subclass to force the wrapper
        type (rarely needed).
        """
        from juia._com.uia import get_uia

        _log.debug("Element.from_point(x=%d, y=%d)", x, y)
        uia = get_uia()
        try:
            native_element = uia.element_from_point(x, y)
        except JuiaError as exc:
            _raise_with_context(exc, f"while getting the element at screen point ({x}, {y})")
        if not native_element:
            raise ElementNotFoundError(f"No UIA element at screen point ({x}, {y}).")
        return cls._wrap(uia, native_element)

    @classmethod
    def from_handle(cls, hwnd: int) -> Element:
        """Return the UIA element for a Win32 window handle (``HWND``).

        Wraps ``IUIAutomation::ElementFromHandle``. Bridges from HWND-based code
        (e.g. :func:`win32gui.FindWindow`, ``GetForegroundWindow``) into UIA.
        The handle is the int form used by
        :attr:`~juia.enums.PropertyId.NATIVE_WINDOW_HANDLE`.

        Returns the element wrapped in its typed control class when known.
        """
        from juia._com.uia import get_uia

        _log.debug("Element.from_handle(hwnd=0x%X)", hwnd)
        uia = get_uia()
        try:
            native_element = uia.element_from_handle(hwnd)
        except JuiaError as exc:
            _raise_with_context(exc, f"while getting the element for HWND 0x{hwnd:X}")
        if not native_element:
            raise ElementNotFoundError(f"No UIA element for HWND 0x{hwnd:X}.")
        return cls._wrap(uia, native_element)

    @classmethod
    def focused(cls) -> Element:
        """Return the element that currently has keyboard focus.

        Wraps ``IUIAutomation::GetFocusedElement``. Useful for asserting which
        element receives synthesized input, or for "type into the focused field"
        flows. Returns the element wrapped in its typed control class when known.
        """
        from juia._com.uia import get_uia

        _log.debug("Element.focused()")
        uia = get_uia()
        try:
            native_element = uia.focused_element()
        except JuiaError as exc:
            _raise_with_context(exc, "while getting the focused element")
        if not native_element:
            raise ElementNotFoundError("No element currently has keyboard focus.")
        return cls._wrap(uia, native_element)

    @staticmethod
    def _wrap(uia: Uia, native_element: NativeElement) -> Element:
        """Wrap a native element in its typed control class, or a generic Element."""
        from juia._com.uia import control_type_of
        from juia.controls.registry import control_class_for

        if not native_element:
            raise ElementNotFoundError("No UIA element to wrap (null COM element).")
        element_cls = control_class_for(control_type_of(uia, native_element))
        return element_cls(uia, native_element)

    def __repr__(self) -> str:
        """A readable, zero-COM identity, e.g. ``Button(control_type=BUTTON, name='OK')``.

        Composed purely from the criteria that resolved this element (in-hand
        data), so it also works once the element has gone stale. This is the
        string log records use.
        """
        cls = type(self).__name__
        if self._criteria and not self._criteria.is_empty:
            return f"{cls}({self._criteria})"
        return cls

    # -- Properties ----------------------------------------------------------

    @property
    def properties(self) -> Properties:
        """Typed read access to this element's UIA properties.

        Returns a cached :class:`~juia.properties.Properties` exposing typed
        accessors for all standard element properties
        (``element.properties.name``, ``element.properties.is_enabled``, ...),
        plus the generic :meth:`~juia.properties.Properties.get` escape hatch
        for reading any property by id and
        :meth:`~juia.properties.Properties.supported` for discovery.
        """
        return self._properties

    # -- Shortcut properties (re-exposed from self.properties) ----------------
    #
    # The set of re-exposed properties is the locator ``child(...)`` kwargs (so
    # what you can match on, you can also read back) plus ``runtime_id`` and
    # ``bounding_rectangle`` (fundamental identity/geometry). Every accessor
    # here is a one-line delegate to ``self.properties.<name>``; the typed surface
    # (with full docstrings and the raise-on-unsupported contract) lives on
    # :class:`~juia.properties.Properties`. ``framework_id`` is deliberately not
    # re-exposed -- it was dropped from the locator kwargs.

    @property
    def name(self) -> str:
        """Shortcut for :attr:`self.properties.name`."""
        return self.properties.name

    @property
    def automation_id(self) -> str:
        """Shortcut for :attr:`self.properties.automation_id`."""
        return self.properties.automation_id

    @property
    def class_name(self) -> str:
        """Shortcut for :attr:`self.properties.class_name`."""
        return self.properties.class_name

    @property
    def help_text(self) -> str:
        """Shortcut for :attr:`self.properties.help_text`."""
        return self.properties.help_text

    @property
    def aria_role(self) -> str:
        """Shortcut for :attr:`self.properties.aria_role`."""
        return self.properties.aria_role

    @property
    def aria_properties(self) -> str:
        """Shortcut for :attr:`self.properties.aria_properties`."""
        return self.properties.aria_properties

    @property
    def control_type(self) -> ControlType | None:
        """Shortcut for :attr:`self.properties.control_type`."""
        return self.properties.control_type

    @property
    def is_enabled(self) -> bool:
        """Shortcut for :attr:`self.properties.is_enabled`."""
        return self.properties.is_enabled

    @property
    def is_offscreen(self) -> bool:
        """Shortcut for :attr:`self.properties.is_offscreen`."""
        return self.properties.is_offscreen

    @property
    def has_keyboard_focus(self) -> bool:
        """Shortcut for :attr:`self.properties.has_keyboard_focus`."""
        return self.properties.has_keyboard_focus

    @property
    def process_id(self) -> int:
        """Shortcut for :attr:`self.properties.process_id`."""
        return self.properties.process_id

    @property
    def native_window_handle(self) -> int:
        """Shortcut for :attr:`self.properties.native_window_handle`."""
        return self.properties.native_window_handle

    @property
    def runtime_id(self) -> tuple[int, ...]:
        """Shortcut for :attr:`self.properties.runtime_id`."""
        return self.properties.runtime_id

    @property
    def bounding_rectangle(self) -> Rectangle:
        """Shortcut for :attr:`self.properties.bounding_rectangle`."""
        return self.properties.bounding_rectangle

    def details(self) -> str:
        """Return a multi-line dump of this element's properties and patterns.

        A debugging aid (complements :meth:`print_subtree`): reads every
        supported, non-default element property via :func:`collect_properties`
        and lists the supported patterns. The output is a stable, sorted,
        human-readable string. Example::

            Element (BUTTON)
              automation_id: 'okBtn'
              class_name: 'Button'
              control_type: BUTTON
              is_enabled: True
              name: 'OK'
              process_id: 1234
              ...
              supported_patterns: invoke, value
        """
        from juia.properties import collect_properties

        props = self.properties
        try:
            ct = props.control_type
        except PropertyNotSupportedError:
            ct = None
        header = f"Element ({ct.name if ct else 'UNKNOWN'})"
        lines: list[str] = [header]
        for name, value in collect_properties(self._uia, self._native_element):
            lines.append(f"  {name}: {value}")
        patterns = self.patterns.supported()
        if patterns:
            pattern_names = ", ".join(p.name.lower() for p in patterns)
            lines.append(f"  supported_patterns: {pattern_names}")
        return "\n".join(lines)

    def take_screenshot(self, *, include_layered_windows: bool = True) -> Image.Image:
        """Capture this element's bounding rectangle as a Pillow image.

        Captures from the live screen at the element's current position using
        :func:`PIL.ImageGrab.grab`.  Multi-monitor setups are handled
        automatically (``all_screens=True``), so elements on any monitor --
        including those with negative coordinates -- are captured correctly.

        :param include_layered_windows: When ``True`` (the default), layered /
            transparent windows (WPF ``AllowsTransparency``, tooltips, Electron
            overlays) are included in the capture via the ``CAPTUREBLT`` flag.
            Pass ``False`` to skip them (slightly faster, but such windows may
            be missing).

        :raises ElementNotAvailableError: If the element has gone stale.
        :raises ValueError: If the bounding rectangle is empty (zero or
            negative width/height).

        .. note:: DPI handling.  juia makes the process per-monitor DPI aware
           at import, so the bounding rectangle is in physical pixels matching
           Pillow's physical-resolution capture.
        """
        rect = self.bounding_rectangle
        if rect.width <= 0 or rect.height <= 0:
            raise ValueError(f"{self!r} has an empty bounding rectangle: {rect!r}.")
        _log.debug(
            "%s take_screenshot rect=%s layered_windows=%s",
            self,
            rect,
            include_layered_windows,
        )
        return ImageGrab.grab(
            bbox=rect.to_int_box(),
            include_layered_windows=include_layered_windows,
            all_screens=True,
        )

    @property
    def patterns(self) -> Patterns:
        """Accessor for this element's control patterns.

        The :class:`Patterns` instance is created once in :meth:`__init__` and
        reused; acquiring a pattern handle still hits COM lazily on first access
        (and on every access, per UIA's dynamic-patterns model).
        """
        return self._patterns

    # -- Physical mouse interaction ------------------------------------------

    def clickable_point(self) -> Point:
        """Return a screen point suitable for clicking this element.

        Prefers UIA's ``GetClickablePoint`` (which accounts for the element being
        partially obscured); falls back to the centre of the bounding rectangle
        when UIA reports no clickable point. Raises :class:`NoClickablePointError`
        if neither is available (e.g. the element is off-screen with an empty
        rectangle).
        """
        try:
            point = self._uia.get_clickable_point(self._native_element)
        except NoClickablePointError:
            # UIA's explicit "no clickable point" HRESULT: fall through to the
            # bounding-rectangle centre, like the gotClickable=False case.
            point = None
        if point is not None:
            return Point(*point)
        rect = self.bounding_rectangle
        if rect.width <= 0 or rect.height <= 0:
            raise NoClickablePointError(
                f"{self!r} has no UIA clickable point and an empty bounding rectangle {rect!r}."
            )
        return rect.center

    def _click_point(self, offset: Point | tuple[int, int] | None) -> Point:
        """Resolves the screen point a mouse action should land on.

        ``None`` selects the clickable point; otherwise ``offset`` is taken
        relative to the bounding-rectangle top-left (and must be inside it).
        """
        if offset is None:
            return self.clickable_point()
        if isinstance(offset, tuple):
            offset = Point(*offset)
        rect = self.bounding_rectangle
        if not (0 <= offset.x <= rect.width) or not (0 <= offset.y <= rect.height):
            raise ValueError(
                f"Offset {offset!r} is outside the element's bounding rectangle {rect!r} "
                f"for {self!r}."
            )
        return Point(int(rect.left + offset.x), int(rect.top + offset.y))

    def click(
        self,
        button: MouseButton = MouseButton.LEFT,
        *,
        offset: Point | tuple[int, int] | None = None,
    ) -> None:
        """Physically click this element with a synthesized mouse click.

        Moves the cursor to the click point and clicks. By default the point is the
        element's :meth:`clickable_point`; pass ``offset`` to click a point relative
        to the top-left corner of the bounding rectangle instead (this bypasses the
        UIA clickable-point heuristic, and raises :class:`ValueError` if the offset
        is outside the rectangle).

        This does **not** focus the element first -- call :meth:`focus` explicitly
        if the target needs focus. For a lightweight, cursor-free action, prefer
        the pattern method (e.g. :meth:`Button.invoke`).
        """
        point = self._click_point(offset)
        _log.debug(
            "%s click button=%s offset=%s point=%s",
            self,
            button.name,
            offset,
            point,
        )
        mouse.click(button, point)

    def double_click(
        self,
        button: MouseButton = MouseButton.LEFT,
        *,
        offset: Point | tuple[int, int] | None = None,
    ) -> None:
        """Physically double-click this element (see :meth:`click`)."""
        point = self._click_point(offset)
        _log.debug(
            "%s double_click button=%s offset=%s point=%s",
            self,
            button.name,
            offset,
            point,
        )
        mouse.double_click(button, point)

    def right_click(self, *, offset: Point | tuple[int, int] | None = None) -> None:
        """Physically right-click this element (see :meth:`click`)."""
        point = self._click_point(offset)
        _log.debug(
            "%s right_click offset=%s point=%s",
            self,
            offset,
            point,
        )
        mouse.right_click(point)

    def hover(self, *, offset: Point | tuple[int, int] | None = None) -> None:
        """Move the cursor over this element and leave it there (no click).

        By default the cursor travels to the element's :meth:`clickable_point`;
        pass ``offset`` (relative to the bounding-rectangle top-left, as on
        :meth:`click`) to hover a specific spot instead. The travel is stepped
        and interpolated, so hover-tracking UIs (tooltips, hover-revealed menus)
        see the cursor arrive; to *observe* the reaction, wait for it with
        ``wait_until`` or a polling :meth:`~juia.locator.Locator.find` -- this
        method does not sleep for tooltips to appear.
        """
        point = self._click_point(offset)
        _log.debug("%s hover offset=%s point=%s", self, offset, point)
        mouse.hover(point)

    def scroll(
        self,
        direction: WheelDirection,
        lines: float = 1.0,
        *,
        offset: Point | tuple[int, int] | None = None,
    ) -> None:
        """Scroll the mouse wheel over this element.

        Moves the cursor to the element's hover point first (the window under
        the cursor receives the wheel event), then scrolls ``lines`` wheel
        notches (see :func:`juia.mouse.scroll` for the unit) in ``direction``
        (vertical or horizontal). ``offset`` selects a specific spot, as on
        :meth:`click`.

        This is the *physical* wheel; for scrollable UIA elements the cheaper,
        cursor-free alternative is the ``Scroll`` pattern.
        """
        point = self._click_point(offset)
        _log.debug(
            "%s scroll direction=%s lines=%s offset=%s point=%s",
            self,
            direction.name,
            lines,
            offset,
            point,
        )
        mouse.scroll(direction, lines, point=point)

    def drag_to(
        self,
        target: Element | Point | tuple[int, int],
        *,
        offset: Point | tuple[int, int] | None = None,
        button: MouseButton = MouseButton.LEFT,
    ) -> None:
        """Drag this element to ``target`` with a held mouse button.

        Presses ``button`` at this element's point (clickable point, or
        ``offset`` relative to the bounding-rectangle top-left, as on
        :meth:`click`), travels stepped to the target point, and releases
        there. ``target`` may be another :class:`Element` (dragged to *its*
        clickable point), a :class:`~juia.geometry.Point` in absolute screen
        coordinates, or an ``(x, y)`` tuple.

        This does **not** focus anything; like :meth:`click` it is a purely
        physical action on the cursor.
        """
        if isinstance(target, Element):
            end = target.clickable_point()
        elif isinstance(target, Point):
            end = target
        elif isinstance(target, tuple):
            end = Point(*target)
        else:
            raise TypeError(
                "drag_to target must be an Element, Point, or (x, y) tuple, "
                f"not {type(target).__name__}."
            )
        start = self._click_point(offset)
        _log.debug(
            "%s drag_to target=%s button=%s offset=%s start=%s end=%s",
            self,
            target,
            button.name,
            offset,
            start,
            end,
        )
        mouse.drag(start, end, button)

    # -- Debugging visuals ----------------------------------------------------

    def draw_bounding_rectangle(
        self,
        color: draw.Color = draw.Color.GREEN,
        *,
        thickness: int = 5,
    ) -> None:
        """Draw a colored outline around this element on the screen.

        A debugging aid: draws a hollow rectangle around the element's bounding
        rectangle via GDI. The drawing is **ephemeral** -- it persists until the
        screen region is repainted, which can happen at any time. Call
        ``time.sleep()`` afterwards if you want to pause, but be aware the
        outline may vanish earlier.

        :param color: The outline color (defaults to green).
        :param thickness: The outline width in pixels (default 5).

        :raises ElementNotAvailableError: If the element has gone stale.
        :raises ValueError: If the bounding rectangle is empty.

        .. note:: DPI handling.  juia makes the process per-monitor DPI aware
           at import, so the bounding rectangle and the screen DC share the same
           physical-pixel coordinate space.
        """
        rect = self.bounding_rectangle
        if rect.width <= 0 or rect.height <= 0:
            raise ValueError(f"{self!r} has an empty bounding rectangle: {rect!r}.")
        draw.draw_outline(rect, color, thickness=thickness)

    def draw_click_point(
        self,
        color: draw.Color = draw.Color.RED,
        *,
        radius: int = 10,
        offset: Point | tuple[int, int] | None = None,
    ) -> None:
        """Draw a filled circle at the point a click would land on.

        A debugging aid for visualizing click positions. By default marks the
        element's :meth:`clickable_point`; pass ``offset`` to mark a point
        relative to the top-left corner of the bounding rectangle instead (this
        mirrors :meth:`click`'s ``offset`` parameter, and raises
        :class:`ValueError` if the offset is outside the rectangle).

        The drawing is **ephemeral** -- it persists until the screen region is
        repainted.

        :param color: The fill color (defaults to red).
        :param radius: The circle radius in pixels (default 10).
        :param offset: A point relative to the bounding-rectangle top-left, or
            ``None`` (default) to use the clickable point.

        :raises ElementNotAvailableError: If the element has gone stale.
        :raises NoClickablePointError: If the element has no clickable point and
            an empty bounding rectangle (only when ``offset is None``).
        :raises ValueError: If ``offset`` is outside the bounding rectangle.
        """
        point = self._click_point(offset)
        draw.draw_point(point, color, radius=radius)

    # -- Focus & keyboard input ----------------------------------------------

    def focus(self) -> None:
        """Set keyboard focus to this element via UIA ``SetFocus``.

        Bounded and synchronous (no ``AttachThreadInput``/Win32 fallback). Needed
        before synthesized keyboard input lands on this element; :meth:`enter`
        and :meth:`enter_text` focus for you.
        """
        _log.debug("%s focus()", self)
        try:
            self._uia.set_focus(self._native_element)
        except JuiaError as exc:
            _raise_with_context(exc, f"while focusing {self!r}")

    def enter(
        self,
        sequence: KeySequence,
        *,
        clear_before: bool | None = None,
        pause: float | None = None,
    ) -> None:
        """Resolve a :class:`KeySequence` against this element.

        1. Focus via UIA ``SetFocus``.
        2. Clear per ``clear_before`` (see below) -- only via ``ValuePattern``,
           never synthesized Ctrl+A, so a hotkey-only sequence is safe.
        3. Resolve the sequence into ``SendInput`` batches, with ``pause``
           between each keystroke (default: :data:`keyboard.default_pause`).

        ``clear_before``:

        * ``None`` (default) -- clear via ``ValuePattern.SetValue("")`` *if* the
          element supports ValuePattern; otherwise no clearing.
        * ``False`` -- never clear.
        * ``True`` -- clear via ``ValuePattern.SetValue("")``; raise
          :class:`PatternNotSupportedError` if ValuePattern is absent.
        """
        _log.debug(
            "%s enter sequence=%r clear_before=%s pause=%s",
            self,
            sequence,
            clear_before,
            pause,
        )
        self.focus()
        self._maybe_clear(clear_before=clear_before)

        effective_pause = keyboard.default_pause if pause is None else pause
        for step in sequence.steps:
            if isinstance(step, _ChordStep):
                keyboard.hotkey(*step.keys, pause=effective_pause)
            elif isinstance(step, _TextStep):
                keyboard.type(step.text, pause=effective_pause)
            elif isinstance(step, _KeysStep):
                for key in step.keys:
                    if effective_pause > 0:
                        time.sleep(effective_pause)
                    keyboard.tap(key, pause=0.0)

    def enter_text(
        self,
        text: str,
        *,
        clear_before: bool | None = None,
        pause: float | None = None,
    ) -> None:
        """Shortcut for ``enter(KeySequence().text(text), ...)``.

        The common "type this text into this field" case.
        """
        self.enter(KeySequence().text(text), clear_before=clear_before, pause=pause)

    def _maybe_clear(self, *, clear_before: bool | None) -> None:
        """Clear the element per the tri-state ``clear_before`` semantics.

        Only ever uses ``ValuePattern.SetValue("")`` (the synchronous, safe
        clear); never falls back to synthesized Ctrl+A + Delete.
        """
        if clear_before is False:
            return

        patterns = self.patterns
        supports_value = patterns.supports(PatternId.VALUE)
        if clear_before:
            if not supports_value:
                raise PatternNotSupportedError(
                    f"clear_before=True requires the Value pattern, which {self!r} "
                    "does not support."
                )
            patterns.value.set_value("")
            return
        # clear_before is None: clear iff ValuePattern is supported.
        if supports_value:
            patterns.value.set_value("")

    # -- Waiting on element state --------------------------------------------

    def wait_until(
        self,
        condition: Callable[[Element], bool],
        *,
        timeout: float = 5.0,
        interval: float = 0.1,
    ) -> None:
        """Poll ``condition(self)`` until it returns ``True`` or ``timeout`` elapses.

        ``condition`` is any ``Callable[[Element], bool]`` -- a built-in
        (:class:`~juia.timing.IsEnabled`, :class:`~juia.timing.HasValue`,
        :class:`~juia.timing.HasName`) or a plain lambda for one-off predicates.
        Each poll reads live properties (nothing is cached), so transient states
        are visible immediately.

        :raises WaitTimeoutError: If the condition is not satisfied within
            ``timeout`` seconds.
        """
        result = Poll(timeout=timeout, interval=interval).wait_for(
            lambda: condition(self),
            lambda satisfied: satisfied,
        )
        _log.debug(
            "%s wait_until -> %s",
            self,
            "satisfied" if result else "unsatisfied",
        )
        if not result:
            raise WaitTimeoutError(
                f"Condition {condition!r} not satisfied for {self!r} within {timeout}s."
            )

    def wait_until_gone(
        self,
        *,
        timeout: float = 5.0,
        interval: float = 0.1,
    ) -> None:
        """Poll until this element's handle is no longer available.

        Probes :attr:`~juia.enums.PropertyId.RUNTIME_ID` on the held COM handle
        each interval; :class:`~juia.exceptions.ElementNotAvailableError` means
        the element was removed/closed and the wait succeeds.

        .. note:: "Gone" here means the live COM handle is stale. It detects
           removal of the specific element instance this :class:`Element` wraps;
           it does *not* check whether *any* element matching a set of criteria
           still exists (for that, resolve a :class:`~juia.locator.Locator` and
           check whether ``find_all()`` is empty).

        :raises WaitTimeoutError: If the element is still available after
            ``timeout`` seconds.
        """
        deadline = time.perf_counter() + timeout
        while True:
            try:
                self._uia.get_property(self._native_element, PropertyId.RUNTIME_ID)
            except ElementNotAvailableError:
                _log.debug("%s wait_until_gone -> gone", self)
                return
            except JuiaError as exc:
                _raise_with_context(exc, f"while waiting for {self!r} to disappear")
            if time.perf_counter() >= deadline:
                _log.debug(
                    "%s wait_until_gone -> still available",
                    self,
                )
                raise WaitTimeoutError(f"Element {self!r} still available after {timeout}s.")
            time.sleep(interval)

    def wait_until_responsive(self, *, timeout: float = 1.0) -> None:
        """Wait until this element's window is responsive (pumping messages).

        Sends a ``WM_NULL`` message via ``SendMessageTimeout`` with
        ``SMTO_NORMAL`` -- the canonical Win32 responsiveness probe -- to the
        nearest ancestor (including self) that has a native window handle. If
        the message is processed within ``timeout`` seconds, returns normally;
        otherwise raises :class:`WaitTimeoutError`.

        Most UIA elements (e.g. a button inside a window) have no HWND of their
        own, so this walks up the ControlView tree (via ``GetParentElement``)
        until it finds an ancestor with a non-zero ``NativeWindowHandle``. If
        none is found -- e.g. the element is the desktop root -- raises
        :class:`ValueError`.

        Mirrors FlaUI's ``Wait.UntilResponsive(element, timeout)`` but raises
        on timeout (juia convention) rather than returning ``bool``.

        :param timeout: Seconds to wait for the window to respond (default 1.0).
        :raises WaitTimeoutError: If the window did not process ``WM_NULL``
            within ``timeout`` seconds (timed out or is hung).
        :raises ValueError: If neither this element nor any ancestor exposes a
            native window handle (nothing to probe).
        """
        hwnd = self._find_responsive_handle()
        ret = send_message_timeout(hwnd, WM_NULL, 0, 0, SMTO_NORMAL, int(timeout * 1000))
        _log.debug(
            "%s wait_until_responsive hwnd=0x%X -> %s",
            self,
            hwnd,
            "responsive" if ret else "NOT responsive",
        )
        if not ret:
            raise WaitTimeoutError(
                f"Element {self!r} (hwnd={hwnd}) not responsive within {timeout}s."
            )

    def _find_responsive_handle(self) -> int:
        """Return the nearest ancestor's HWND, or raise ``ValueError``.

        Walks up the ControlView tree (self first) until an element with a
        non-zero ``NativeWindowHandle`` is found. Raises ``ValueError`` if the
        walk reaches the desktop root without finding one.
        """
        native_element = self._native_element
        try:
            while True:
                handle = int(
                    self._uia.get_property(native_element, PropertyId.NATIVE_WINDOW_HANDLE)
                )
                if handle:
                    return handle
                parent = self._uia.get_parent(native_element)
                if parent is None:
                    raise ValueError(
                        f"Element {self!r} and its ancestors have no native window handle; "
                        "cannot probe responsiveness."
                    )
                native_element = parent
        except JuiaError as exc:
            _raise_with_context(exc, f"while probing {self!r} for responsiveness")

    # -- Tree navigation ------------------------------------------------------

    def parent(self) -> Element:
        """Return this element's parent in the UIA ControlView tree.

        Wraps ``IUIAutomationTreeWalker::GetParentElement`` on the ControlView
        walker (the same view :meth:`wait_until_responsive` and the internal
        tree walk use -- not FlaUI's RawView-based ``Parent``). This is a live,
        immediate navigation step: no criteria are matched and no waiting is
        performed.

        The returned element is the *tree* parent, i.e. whichever ControlView
        node contains this one -- a group box, a pane, the document, or the
        top-level window. It is wrapped in its typed control class when the
        control type is known (like :meth:`from_point` / :meth:`focused`),
        statically typed as :class:`Element`.

        Criteria-based upward *search* (e.g. "nearest ancestor of type
        WINDOW") belongs in the locator world: use
        ``element.as_locator().child(...)`` constructions or resolve and walk.
        :meth:`parent` is deliberately the only primitive; ancestors and
        criteria-filtered relatives are trivially built from it later.

        :raises ElementNotFoundError: If the element has no parent (it is the
            desktop root). Chained ``parent().parent()`` calls are therefore
            safe -- the walk fails loudly instead of propagating ``None``.
        :raises ElementNotAvailableError: If the element has gone stale.
        """
        try:
            native_element = self._uia.get_parent(self._native_element)
        except JuiaError as exc:
            _raise_with_context(exc, f"while getting the parent of {self!r}")
        if native_element is None:
            raise ElementNotFoundError(f"{self!r} has no parent (it is the desktop root).")
        return self._wrap(self._uia, native_element)

    # -- Searching beneath this element --------------------------------------

    def as_locator(self) -> Locator[Self]:
        """Return a :class:`Locator` anchored to this exact live element.

        This is the inverse of :meth:`Locator.find`: the returned spec resolves
        directly back to *this* element (its ``find()`` returns the same element),
        and building children from it (``element.as_locator().child(...)``) searches
        beneath this element. Use it to run further searches under an element you
        already have, or to hand a spec to code that expects a :class:`Locator`.

        The anchor is this specific live element; if it has gone stale, resolving
        the returned locator fails just like any other stale-element access.
        """
        # Lazy import: `locator` -> `element` -> `locator` cycle.
        from juia.locator import Locator, _PinnedRoot

        return Locator(
            self._uia,
            type(self),
            root=_PinnedRoot(self),
            criteria=Criteria(),
            scope=TreeScope.DESCENDANTS,
        )

    # -- Subtree inspection --------------------------------------------------

    def collect_subtree(self, *, max_depth: int | None = DEFAULT_MAX_DEPTH) -> TreeNode:
        """Snapshot this element and its descendants into a :class:`TreeNode`.

        Descends at most ``max_depth`` levels (``None``, the default, captures the
        entire subtree). This performs the COM traversal; the returned data
        structure holds no live references.
        """
        try:
            return collect_subtree(self._uia, self._native_element, max_depth=max_depth)
        except JuiaError as exc:
            _raise_with_context(exc, f"while collecting the subtree of {self!r}")

    def print_subtree(
        self,
        *,
        max_depth: int | None = DEFAULT_MAX_DEPTH,
        stream: TextIO | None = None,
        ascii_only: bool = False,
    ) -> None:
        """Print an indented view of this element's subtree (a debugging aid).

        Collects the subtree (down to ``max_depth``; ``None``, the default,
        captures the entire subtree) and renders it to ``stream`` (defaulting to
        standard output). Analogous to pywinauto's ``print_control_identifiers``.

        By default the tree is drawn with pretty Unicode connectors and written as
        UTF-8, which is safe even on a Windows console whose codepage cannot encode
        every character (e.g. a zero-width space in a window title). Pass
        ``ascii_only=True`` for plain-ASCII connectors with any non-ASCII
        identifier characters escaped.
        """
        _log.debug(
            "%s print_subtree max_depth=%s",
            self,
            max_depth,
        )
        node = self.collect_subtree(max_depth=max_depth)
        write_subtree(node, stream if stream is not None else sys.stdout, ascii_only=ascii_only)

    # -- Identity ------------------------------------------------------------

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Element):
            return NotImplemented
        return self._uia.elements_equal(self._native_element, other._native_element)

    def __hash__(self) -> int:
        # RuntimeId uniquely identifies an element while it exists; hashing on it
        # keeps equal elements hash-equal (native COM hashcodes do not).
        runtime_id = self._uia.get_property(self._native_element, PropertyId.RUNTIME_ID)
        return hash(tuple(runtime_id)) if runtime_id is not None else 0

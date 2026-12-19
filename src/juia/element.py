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
from juia._properties import collect_properties
from juia.conditions import Criteria
from juia.enums import (
    AnnotationType,
    ControlType,
    FillType,
    HeadingLevel,
    LandmarkType,
    LiveSetting,
    OrientationType,
    PatternId,
    PropertyId,
    TreeScope,
    VisualEffects,
)
from juia.exceptions import (
    ElementNotAvailableError,
    ElementNotFoundError,
    JuiaError,
    NoClickablePointError,
    NotSupportedError,
    PatternNotSupportedError,
    PropertyNotSupportedError,
    WaitTimeoutError,
    _raise_with_context,
)
from juia.geometry import Point, Rectangle
from juia.key_sequence import KeySequence, _ChordStep, _KeysStep, _TextStep
from juia.mouse import MouseButton, WheelDirection
from juia.patterns.registry import Patterns
from juia.subtree import DEFAULT_MAX_DEPTH, TreeNode, collect_subtree, write_subtree
from juia.timing import Poll

_log = logging.getLogger(__name__)


if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import TextIO

    from PIL import Image

    from juia._com.uia import NativeElement, NativeValue, Uia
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
        try:
            ct = self.control_type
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
        condition: Callable[[], bool],
        *,
        timeout: float = 5.0,
        interval: float = 0.1,
    ) -> None:
        """Poll ``condition()`` until it returns ``True`` or ``timeout`` elapses.

        ``condition`` is any zero-argument callable that reads live state, e.g.
        ``lambda: edit.value == "done"``. Each poll reads live properties
        (nothing is cached), so transient states are visible immediately.

        :raises WaitTimeoutError: If the condition is not satisfied within
            ``timeout`` seconds.
        """
        result = Poll(timeout=timeout, interval=interval).wait_for(
            condition,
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

    # -- Properties ----------------------------------------------------------

    # -- Internal helper ------------------------------------------------------

    def _require(self, property_id: PropertyId) -> NativeValue:
        """Read a property, raising if the element does not support it.

        Uses ``GetCurrentPropertyValueEx(ignoreDefaultValue=True)`` and checks
        the result against the ``ReservedNotSupportedValue`` sentinel via
        ``IUIAutomation::CheckNotSupported``. Unlike
        :meth:`~juia._com.uia.Uia.get_property` (which returns a documented
        default for unsupported properties), this distinguishes "not supported"
        from "supported with a value", so accessors can raise on genuine
        non-support.
        """
        try:
            raw = self._uia.get_property_or_none(self._native_element, property_id)
        except NotSupportedError as exc:
            raise PropertyNotSupportedError(self._unsupported_message(property_id)) from exc
        except JuiaError as exc:
            _raise_with_context(exc, f"while reading property {property_id.name} of {self!r}")
        if raw is None:
            raise PropertyNotSupportedError(self._unsupported_message(property_id))
        _log.debug("%s read %s = %r", self, property_id.name, raw)
        return raw

    def _unsupported_message(self, property_id: PropertyId) -> str:
        return (
            f"Property {property_id.name} is not supported by {self!r}. "
            "Use element.supported() to list supported properties."
        )

    # -- Base properties (30000-30026) ---------------------------------------

    @property
    def runtime_id(self) -> tuple[int, ...]:
        """Opaque array of integers uniquely identifying this element.

        Stable only within a session and only on the same desktop. Treat as
        opaque and use only for equality comparison between two elements.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return tuple(int(v) for v in self._require(PropertyId.RUNTIME_ID))

    @property
    def bounding_rectangle(self) -> Rectangle:
        """Screen coordinates of the rectangle enclosing the element.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        left, top, width, height = self._require(PropertyId.BOUNDING_RECTANGLE)
        return Rectangle(left, top, left + width, top + height)

    @property
    def process_id(self) -> int:
        """OS process identifier (PID) of the application that owns this element.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.PROCESS_ID))

    # TODO: this should just error when the control type is unknown
    @property
    def control_type(self) -> ControlType | None:
        """The element's control type (e.g. ``BUTTON``, ``EDIT``).

        Returns ``None`` if the id is not a known :class:`~juia.enums.ControlType`
        member (custom control types). Note: this ``None`` is *not* a
        not-supported signal -- an unsupported property raises
        :class:`PropertyNotSupportedError`.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.CONTROL_TYPE)
        try:
            return ControlType(int(raw))
        except ValueError:
            return None

    @property
    def localized_control_type(self) -> str:
        """Localized, human-readable description of the control type (e.g. "button").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.LOCALIZED_CONTROL_TYPE))

    @property
    def name(self) -> str:
        """The element's name (matches on-screen label text, mnemonic stripped).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.NAME))

    @property
    def accelerator_key(self) -> str:
        """Shortcut key combination as a string (e.g. "Ctrl+O").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ACCELERATOR_KEY))

    @property
    def access_key(self) -> str:
        """The access key / mnemonic character (e.g. "F" for Alt+F).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ACCESS_KEY))

    @property
    def has_keyboard_focus(self) -> bool:
        """Whether this element currently has keyboard focus.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.HAS_KEYBOARD_FOCUS))

    @property
    def is_keyboard_focusable(self) -> bool:
        """Whether the element can accept keyboard focus.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_KEYBOARD_FOCUSABLE))

    @property
    def is_enabled(self) -> bool:
        """Whether the element is enabled and interactable.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_ENABLED))

    @property
    def automation_id(self) -> str:
        """Developer-assigned identifier string, stable across app instances.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.AUTOMATION_ID))

    @property
    def class_name(self) -> str:
        """Class name assigned by the control developer (e.g. "Edit" or "Button").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.CLASS_NAME))

    @property
    def help_text(self) -> str:
        """Help text associated with the element (e.g. placeholder text).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.HELP_TEXT))

    # TODO: how much effort would it be to make this return type nicer than an int?
    @property
    def culture(self) -> int:
        """Locale identifier (LCID) for the element's language/culture.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.CULTURE))

    @property
    def is_control_element(self) -> bool:
        """Whether the element appears in the control view of the UIA tree.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_CONTROL_ELEMENT))

    @property
    def is_content_element(self) -> bool:
        """Whether the element appears in the content view of the UIA tree.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_CONTENT_ELEMENT))

    @property
    def is_password(self) -> bool:
        """Whether the element contains protected/password content.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_PASSWORD))

    @property
    def native_window_handle(self) -> int:
        """The element's HWND (window handle), or 0 if the element has no HWND.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.NATIVE_WINDOW_HANDLE))

    # TODO: is this a generic str or could this be an enum?
    @property
    def item_type(self) -> str:
        """Type description for list items (e.g. "Document File", "Folder").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ITEM_TYPE))

    @property
    def is_offscreen(self) -> bool:
        """Whether the element is scrolled or collapsed out of view.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_OFFSCREEN))

    @property
    def orientation(self) -> OrientationType:
        """Orientation of the control (horizontal/vertical/none).

        Meaningful for scroll bars, sliders, and similar controls. Returns
        :attr:`~juia.enums.OrientationType.NONE` if the control has no
        orientation.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return OrientationType(int(self._require(PropertyId.ORIENTATION)))

    @property
    def framework_id(self) -> str:
        """Name of the underlying UI framework (e.g. "Win32", "WPF", "Chrome").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.FRAMEWORK_ID))

    @property
    def is_required_for_form(self) -> bool:
        """Whether the element must be filled out on a form.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_REQUIRED_FOR_FORM))

    @property
    def item_status(self) -> str:
        """Status text for an item (e.g. "Busy", "Connected").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ITEM_STATUS))

    # -- Newer properties (30100+) -------------------------------------------
    # These may not be supported by all elements; unsupported raises.

    # TODO: could this be an enum return type?
    @property
    def aria_role(self) -> str:
        """ARIA role string for the element (e.g. "button", "checkbox").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ARIA_ROLE))

    # TODO: could we make this return type nicer? at least with a dict?
    @property
    def aria_properties(self) -> str:
        """Formatted string of ARIA name=value pairs (e.g. "checked=true;disabled=false").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ARIA_PROPERTIES))

    @property
    def is_data_valid_for_form(self) -> bool:
        """Whether the entered/selected value is valid for the form rule.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_DATA_VALID_FOR_FORM))

    @property
    def provider_description(self) -> str:
        """Formatted string with provider source info including proxy info.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.PROVIDER_DESCRIPTION))

    @property
    def optimize_for_visual_content(self) -> bool:
        """Whether the provider exposes only visible elements (performance hint).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.OPTIMIZE_FOR_VISUAL_CONTENT))

    @property
    def is_peripheral(self) -> bool:
        """Whether the element is peripheral UI (popups, flyouts, context menus).

        Peripheral UI does not take focus when it appears.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_PERIPHERAL))

    @property
    def position_in_set(self) -> int:
        """1-based ordinal location within a set of sibling elements.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.POSITION_IN_SET))

    @property
    def size_of_set(self) -> int:
        """Count of sibling elements in the set this element belongs to.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.SIZE_OF_SET))

    @property
    def level(self) -> int:
        """1-based hierarchy depth (lists, headings, structured data).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.LEVEL))

    @property
    def annotation_types(self) -> tuple[AnnotationType, ...]:
        """Annotation types attached to a document element (comment, spelling error, ...).

        Returns a tuple of :class:`~juia.enums.AnnotationType` members.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.ANNOTATION_TYPES)
        return tuple(AnnotationType(int(v)) for v in raw)

    @property
    def landmark_type(self) -> LandmarkType:
        """Landmark type (main, navigation, search, ...).

        When the value is :attr:`~juia.enums.LandmarkType.CUSTOM`, use
        :attr:`localized_landmark_type` for a human-readable name.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return LandmarkType(int(self._require(PropertyId.LANDMARK_TYPE)))

    @property
    def localized_landmark_type(self) -> str:
        """Localized, human-readable landmark type name.

        Takes precedence over :attr:`landmark_type` when present.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.LOCALIZED_LANDMARK_TYPE))

    @property
    def full_description(self) -> str:
        """Localized, extended description text for the element.

        More detailed than :attr:`help_text`.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.FULL_DESCRIPTION))

    # TODO: could this return type be nicer with a color type?
    @property
    def fill_color(self) -> int:
        """Interior fill color as a Win32 COLORREF (``0x00BBGGRR``).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.FILL_COLOR))

    # TODO: could this return type be nicer with a color type?
    @property
    def outline_color(self) -> tuple[int, ...]:
        """Outline color(s) as COLORREF values (``0x00BBGGRR``).

        Returns a tuple because the outline can have multiple color values
        (one per edge).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.OUTLINE_COLOR)
        return tuple(int(v) for v in raw)

    @property
    def fill_type(self) -> FillType:
        """How the element's interior is filled (color, gradient, picture, ...).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return FillType(int(self._require(PropertyId.FILL_TYPE)))

    @property
    def visual_effects(self) -> VisualEffects:
        """Visual effects applied to the element (shadow, glow, bevel, ...).

        A bit field of :class:`~juia.enums.VisualEffects` members combinable
        with ``|``.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return VisualEffects(int(self._require(PropertyId.VISUAL_EFFECTS)))

    @property
    def outline_thickness(self) -> tuple[float, ...]:
        """Outline width(s) in the provider's logical units.

        Returns a tuple because the outline can have different thicknesses per
        edge.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.OUTLINE_THICKNESS)
        return tuple(float(v) for v in raw)

    @property
    def center_point(self) -> Point:
        """Center X,Y in the provider's logical page space.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return Point(*self._require(PropertyId.CENTER_POINT))

    @property
    def rotation(self) -> float:
        """Rotation angle of the element, in degrees.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return float(self._require(PropertyId.ROTATION))

    @property
    def size(self) -> tuple[float, float]:
        """Width and height of the element, in logical units.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.SIZE)
        return float(raw[0]), float(raw[1])

    @property
    def live_setting(self) -> LiveSetting:
        """How aggressively to notify the user of changes to a live region.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return LiveSetting(int(self._require(PropertyId.LIVE_SETTING)))

    @property
    def heading_level(self) -> HeadingLevel:
        """Heading level (1-9, or none) of the element.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return HeadingLevel(int(self._require(PropertyId.HEADING_LEVEL)))

    @property
    def is_dialog(self) -> bool:
        """Whether the element is a dialog window.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_DIALOG))

    # -- Generic property access & discovery ---------------------------------

    # TODO: rename to get_property
    def get(self, property_id: PropertyId) -> object:
        """Read any element property by id (a generic escape hatch).

        Wraps ``IUIAutomationElement::GetCurrentPropertyValue``. The typed
        ``@property`` accessors above are the curated, typed surface; this method
        is for reading any property -- including ones without a dedicated
        accessor (e.g. element-reference properties like ``LABELED_BY``) -- which
        is useful for debugging and inspection. The raw VARIANT value is returned
        with no type conversion. Unlike the typed accessors, this does not raise
        :class:`PropertyNotSupportedError`; it returns the UIA-documented default
        value for unsupported properties.
        """
        try:
            return self._uia.get_property(self._native_element, property_id)
        except JuiaError as exc:
            _raise_with_context(exc, f"while reading property {property_id.name} of {self!r}")

    # TODO: rename to supported_properties
    def supported(self) -> list[PropertyId]:
        """Return the property ids this element reports as supported.

        Wraps ``IUIAutomation::PollForPotentialSupportedProperties``. Custom
        property ids registered by third-party providers (not in
        :class:`~juia.enums.PropertyId`) are filtered out.
        """
        try:
            return self._uia.get_supported_properties(self._native_element)
        except JuiaError as exc:
            _raise_with_context(exc, f"while listing supported properties of {self!r}")

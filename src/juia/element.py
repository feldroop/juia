"""The live `Element` type.

An `Element` is a resolved UI Automation element bound to the live UI. Obtain
one by resolving a `juia.locator.Locator` with `find` or `find_all`.

`Element` exposes the common live surface (properties, `patterns`) and is the
base class for the typed controls (`Button`, `Edit`, ...), which add
control-specific capabilities. Property reads are live and reflect the current
UI state.

See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging
import sys
import time
import warnings
from typing import TYPE_CHECKING, Self

from PIL import ImageGrab

from juia import _observe, config, draw, keyboard, mouse
from juia._com.win32 import SMTO_NORMAL, WM_NULL, send_message_timeout
from juia._properties import collect_properties
from juia.conditions import _Criteria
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
from juia.subtree import (
    _DEFAULT_MAX_DEPTH,
    TreeNode,
    _collect_subtree,
    write_subtree,
)

_log = logging.getLogger(__name__)


if TYPE_CHECKING:
    from typing import TextIO

    from PIL import Image

    from juia._com.uia import NativeElement, NativeValue, Uia
    from juia.locator import Locator


class Element:
    """A live UI Automation element and base class for typed controls."""

    _uia: Uia
    _native_element: NativeElement
    _criteria: _Criteria | None
    _patterns: Patterns

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        raise TypeError("Element instances are created by juia; use find() or Element.from_*().")

    @classmethod
    def _from_native(
        cls,
        uia: Uia,
        native_element: NativeElement,
        *,
        criteria: _Criteria | None = None,
    ) -> Self:
        element = cls.__new__(cls)
        element._uia = uia
        element._native_element = native_element
        element._criteria = criteria
        element._patterns = Patterns(element)
        return element

    # -- Element resolution from external sources ---------------------------

    @classmethod
    def from_point(cls, x: int, y: int) -> Element:
        """Return the element at physical screen coordinates `(x, y)`.

        The point is in the same space as `juia.mouse.get_position` and
        `juia.geometry.Point` (see `docs/decisions/dpi-awareness.md`). Use this
        for hit-testing: "what is under the cursor right now?".

        Returns the element wrapped in its typed control class (e.g. `Button`)
        when one is registered for its control type, falling back to a generic
        `Element`. Call against a subclass to force the wrapper type (rarely
        needed).

        - Raises `ElementNotFoundError`: If UIA returns no element at the point.
        - Other `JuiaError`s from the UIA lookup propagate (e.g.
            `ElementNotAvailableError`).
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
        """Return the UIA element for a Win32 window handle (`HWND`).

        Bridges from HWND-based code into UIA. The handle is the int form used by
        `juia.enums.PropertyId.NATIVE_WINDOW_HANDLE`.

        Returns the element wrapped in its typed control class when one is
        registered for its control type, falling back to a generic `Element`.

        - Raises `ElementNotFoundError`: If UIA returns no element for the handle.
        - Other `JuiaError`s from the UIA lookup propagate (e.g.
            `ElementNotAvailableError`).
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

        Useful for asserting which element receives synthesized input, or for
        "type into the focused field" flows. Returns the element wrapped in its
        typed control class when one is registered for its control type,
        falling back to a generic `Element`.

        - Raises `ElementNotFoundError`: If UIA returns no focused element.
        - Other `JuiaError`s from the UIA lookup propagate (e.g.
            `ElementNotAvailableError`).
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
        from juia.controls.registry import _control_class_for

        if not native_element:
            raise ElementNotFoundError("No UIA element to wrap (null COM element).")
        element_cls = _control_class_for(control_type_of(uia, native_element))
        return element_cls._from_native(uia, native_element)

    def __repr__(self) -> str:
        """Return a readable identity built from the criteria that resolved this element.

        For example `Button(control_type=BUTTON, name='OK')`. It also works once
        the element has gone stale, and is the string log records use.
        """
        cls = type(self).__name__
        if self._criteria and not self._criteria.is_empty:
            return f"{cls}({self._criteria})"
        return cls

    def details(self) -> str:
        """Return a multi-line dump of this element's properties and patterns.

        A debugging aid (complements `print_subtree`): lists the supported,
        non-default properties and the supported patterns as a stable, sorted,
        human-readable string. Example:

        ```
        Element (BUTTON)
          automation_id: 'okBtn'
          class_name: 'Button'
          control_type: BUTTON
          is_enabled: True
          name: 'OK'
          process_id: 1234
          ...
          supported_patterns: invoke, value
        ```
        """
        try:
            header = f"Element ({self.control_type.name})"
        except PropertyNotSupportedError, ValueError:
            header = "Element (UNKNOWN)"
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

        Captures the live screen at the element's current position. All
        monitors are included, so elements on any monitor -- including those
        with negative coordinates -- are captured correctly. The capture is in
        physical screen pixels (see `docs/decisions/dpi-awareness.md`).

        - `include_layered_windows`: When `True` (the default), layered /
            transparent windows (WPF `AllowsTransparency`, tooltips, Electron
            overlays) are included in the capture. Pass `False` to skip them
            (slightly faster, but such windows may be missing).

        - Raises `ElementNotAvailableError`: If the element has gone stale.
        - Raises `ValueError`: If the bounding rectangle is empty (zero or
            negative width/height).
        - Emits a `UserWarning` when the mouse cursor lies inside the capture
            rectangle, since hover effects or tooltips may change the capture.
        """
        return self._take_screenshot(
            include_layered_windows=include_layered_windows,
            warn_cursor=True,
        )

    def _take_screenshot(
        self, *, include_layered_windows: bool = True, warn_cursor: bool = True
    ) -> Image.Image:
        rect = self.bounding_rectangle
        if rect.width <= 0 or rect.height <= 0:
            raise ValueError(f"{self!r} has an empty bounding rectangle: {rect!r}.")
        capture_rect = rect.to_int_rect()
        if warn_cursor:
            _warn_if_cursor_in_rect(capture_rect)
        _log.debug(
            "%s take_screenshot rect=%s layered_windows=%s",
            self,
            rect,
            include_layered_windows,
        )
        return ImageGrab.grab(
            bbox=capture_rect.to_int_box(),
            include_layered_windows=include_layered_windows,
            all_screens=True,
        )

    @property
    def patterns(self) -> Patterns:
        """Accessor for this element's control patterns.

        Patterns are typed capability objects resolved on demand when accessed;
        requesting an unsupported pattern raises `PatternNotSupportedError`.
        """
        return self._patterns

    # -- Physical mouse interaction ------------------------------------------

    def clickable_point(self) -> Point:
        """Return a physical screen point suitable for clicking this element.

        Prefers UIA's clickable-point heuristic (which accounts for the element
        being partially obscured); falls back to the center of the bounding
        rectangle. Raises `NoClickablePointError` if neither is available (e.g.
        the element is off-screen with an empty rectangle).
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

        `None` selects the clickable point; otherwise `offset` is taken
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
        element's `clickable_point`; pass `offset` to click a point relative
        to the top-left corner of the bounding rectangle instead (this bypasses the
        UIA clickable-point heuristic, and raises `ValueError` if the offset
        is outside the rectangle).

        This does **not** focus the element first -- call `focus` explicitly
        if the target needs focus. For a lightweight, cursor-free action, prefer
        the pattern method (e.g. `Button.invoke`).
        """
        point = self._click_point(offset)
        _log.debug(
            "%s click button=%s offset=%s point=%s",
            self,
            button.name,
            offset,
            point,
        )
        _observe.highlight_physical(self)
        mouse.click(button, point)

    def double_click(
        self,
        button: MouseButton = MouseButton.LEFT,
        *,
        offset: Point | tuple[int, int] | None = None,
    ) -> None:
        """Physically double-click this element (see `click`)."""
        point = self._click_point(offset)
        _log.debug(
            "%s double_click button=%s offset=%s point=%s",
            self,
            button.name,
            offset,
            point,
        )
        _observe.highlight_physical(self)
        mouse.double_click(button, point)

    def right_click(self, *, offset: Point | tuple[int, int] | None = None) -> None:
        """Physically right-click this element (see `click`)."""
        point = self._click_point(offset)
        _log.debug(
            "%s right_click offset=%s point=%s",
            self,
            offset,
            point,
        )
        _observe.highlight_physical(self)
        mouse.right_click(point)

    def hover(self, *, offset: Point | tuple[int, int] | None = None) -> None:
        """Move the cursor over this element and leave it there (no click).

        By default the cursor travels to the element's `clickable_point`;
        pass `offset` (relative to the bounding-rectangle top-left, as on
        `click`) to hover a specific spot instead. The travel is stepped
        and interpolated, so hover-tracking UIs (tooltips, hover-revealed menus)
        see the cursor arrive; to *observe* the reaction, wait for it with an
        expectation such as `expect(...).to_satisfy(...)` or a polling
        `juia.locator.Locator.find` -- this method does not sleep for
        tooltips to appear.
        """
        point = self._click_point(offset)
        _log.debug("%s hover offset=%s point=%s", self, offset, point)
        _observe.highlight_physical(self)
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
        the cursor receives the wheel event), then scrolls `lines` wheel
        notches (see `juia.mouse.scroll` for the unit) in `direction`
        (vertical or horizontal). `offset` selects a specific spot, as on
        `click`.

        This is the *physical* wheel; for scrollable UIA elements the cheaper,
        cursor-free alternative is the `Scroll` pattern.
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
        _observe.highlight_physical(self)
        mouse.scroll(direction, lines, point=point)

    def drag_to(
        self,
        target: Element | Point | tuple[int, int],
        *,
        offset: Point | tuple[int, int] | None = None,
        button: MouseButton = MouseButton.LEFT,
    ) -> None:
        """Drag this element to `target` with a held mouse button.

        Presses `button` at this element's point (clickable point, or
        `offset` relative to the bounding-rectangle top-left, as on
        `click`), travels stepped to the target point, and releases
        there. `target` may be another `Element` (dragged to *its*
        clickable point), a `juia.geometry.Point` in absolute screen
        coordinates, or an `(x, y)` tuple.

        This does **not** focus anything; like `click` it is a purely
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
        _observe.highlight_physical(self)
        mouse.drag(start, end, button)

    # -- Debugging visuals ----------------------------------------------------

    def draw_bounding_rectangle(
        self,
        color: draw.Color = draw.Color.GREEN,
        *,
        thickness: int = 5,
    ) -> None:
        """Draw a colored outline around this element on the screen.

        A debugging aid. The drawing is **ephemeral** -- it persists until the
        screen region is repainted, which can happen at any time. Call
        `time.sleep()` afterwards if you want to pause, but be aware the
        outline may vanish earlier.

        - Raises `ElementNotAvailableError`: If the element has gone stale.
        - Raises `ValueError`: If the bounding rectangle is empty.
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

        A debugging aid for visualizing click positions. By default, marks the
        element's `clickable_point`; pass `offset` to mark a point relative to
        the top-left corner of the bounding rectangle instead (mirrors `click`).

        The drawing is **ephemeral** -- it persists until the screen region is
        repainted.

        - Raises `ElementNotAvailableError`: If the element has gone stale.
        - Raises `NoClickablePointError`: If the element has no clickable point
            and an empty bounding rectangle (only when `offset is None`).
        - Raises `ValueError`: If `offset` is outside the bounding rectangle.
        """
        point = self._click_point(offset)
        draw.draw_point(point, color, radius=radius)

    # -- Focus & keyboard input ----------------------------------------------

    def focus(self) -> None:
        """Set keyboard focus to this element.

        Bounded and synchronous. Needed before synthesized keyboard input lands
        on this element; `enter` and `enter_text` focus for you.
        """
        _log.debug("%s focus()", self)
        _observe.before_pattern_action(self)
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
        """Focus this element, optionally clear it, then send a `KeySequence`.

        Focus is set first, then the element is cleared per `clear_before`, then
        the sequence is typed. `pause` is the delay between keystrokes
        (defaults to `juia.config.keyboard.default_pause`).

        Clearing only ever uses the element's Value pattern and never
        synthesized Ctrl+A/Delete, so a hotkey-only sequence is safe. After
        clearing, the method waits until the element reads as empty before
        sending keys, so async providers cannot apply the clear late.

        `clear_before`:

        * `None` (default) -- clear if the element supports the Value pattern;
          otherwise do not clear.
        * `False` -- never clear.
        * `True` -- clear; raise `PatternNotSupportedError` if the Value
          pattern is absent.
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

        effective_pause = config.keyboard.default_pause if pause is None else pause
        for step in sequence._steps:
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
        """Shortcut for `enter(KeySequence().text(text), ...)`.

        The common "type this text into this field" case.
        """
        self.enter(KeySequence().text(text), clear_before=clear_before, pause=pause)

    def _maybe_clear(self, *, clear_before: bool | None) -> None:
        """Clear the element per the tri-state `clear_before` semantics.

        Only ever uses `ValuePattern.SetValue("")`; never falls back to
        synthesized Ctrl+A + Delete. Waits until the clear is observable before
        returning, since providers such as Chromium apply SetValue asynchronously.
        """
        if clear_before is False:
            return

        patterns = self.patterns
        supports_value = patterns.supports(PatternId.VALUE)
        if not supports_value:
            if clear_before:
                raise PatternNotSupportedError(
                    f"clear_before=True requires the Value pattern, which {self!r} "
                    "does not support."
                )
            return
        patterns.value.set_value("")
        from juia.expect import expect

        expect(self).to_have_value("")

    # -- Waiting on window responsiveness ------------------------------------

    def wait_until_responsive(self, *, timeout: float = 1.0) -> None:
        """Wait until the window hosting this element is responsive.

        Probes the nearest ancestor (including this element) that has a native
        window handle (`HWND`). Returns normally when the window processes a
        message within `timeout` seconds. Most UIA elements (e.g. a button
        inside a window) have no HWND of their own, so this walks up the UIA
        ControlView tree until it finds one.

        - Raises `WaitTimeoutError`: If the window did not respond within
            `timeout` seconds (timed out or is hung).
        - Raises `ValueError`: If neither this element nor any ancestor exposes
            an `HWND` (nothing to probe).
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
        """Return the nearest ancestor's HWND, or raise `ValueError`.

        Walks up the ControlView tree (self first) until an element with a
        non-zero `NativeWindowHandle` is found. Raises `ValueError` if the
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

        This is a live, immediate navigation step: no criteria are matched and
        no waiting is performed.

        The returned element is the *tree* parent, i.e. whichever ControlView
        node contains this one -- e.g. a group box, a pane, the document, or the
        top-level window. It is wrapped in its typed control class when one is
        registered for its control type (like `from_point` / `focused`),
        statically typed as `Element`.

        TODO: is upward search possible? I am not sure.
        criteria-based upward *search* (e.g. "nearest ancestor of type WINDOW")
        belongs in the locator world: use `element.as_locator().child(...)`
        constructions or resolve and walk.

        - Raises `ElementNotFoundError`: If the element has no parent (it is the
            desktop root).
        - Raises `ElementNotAvailableError`: If the element has gone stale.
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
        """Return a `Locator` anchored to this exact live element.

        This is the inverse of `Locator.find`: the returned spec resolves
        directly back to *this* element (its `find()` returns the same element),
        and building children from it (`element.as_locator().child(...)`) searches
        beneath this element. Use it to run further searches under an element you
        already have, or to hand a spec to code that expects a `Locator`.

        The anchor is this specific live element; if it has gone stale, resolving
        the returned locator fails just like any other stale-element access.
        """
        # Lazy import: `locator` -> `element` -> `locator` cycle.
        from juia.locator import Locator, _PinnedRoot

        return Locator._create(
            self._uia,
            type(self),
            root=_PinnedRoot(self),
            criteria=_Criteria(),
            scope=TreeScope.DESCENDANTS,
        )

    # -- Subtree inspection --------------------------------------------------

    def collect_subtree(self, *, max_depth: int | None = _DEFAULT_MAX_DEPTH) -> TreeNode:
        """Snapshot this element and its descendants into a `TreeNode`.

        Descends at most `max_depth` levels (`None`, the default, captures the
        entire subtree). Reads the live subtree; the returned data structure
        holds no live references.
        """
        try:
            return _collect_subtree(self._uia, self._native_element, max_depth=max_depth)
        except JuiaError as exc:
            _raise_with_context(exc, f"while collecting the subtree of {self!r}")

    def print_subtree(
        self,
        *,
        max_depth: int | None = _DEFAULT_MAX_DEPTH,
        stream: TextIO | None = None,
        ascii_only: bool = False,
    ) -> None:
        """Print an indented view of this element's subtree (a debugging aid).

        Collects the subtree (down to `max_depth`; `None`, the default,
        captures the entire subtree) and renders it to `stream` (defaulting to
        standard output).

        By default, the tree is drawn with pretty Unicode connectors and written as
        UTF-8, which is safe even on a Windows console whose codepage cannot encode
        every character (e.g. a zero-width space in a window title). Pass
        `ascii_only=True` for plain-ASCII connectors with any non-ASCII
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

    # -- Internal helper ------------------------------------------------------

    def _require(self, property_id: PropertyId) -> NativeValue:
        """Read a property, raising if the element does not support it.

        Uses `GetCurrentPropertyValueEx(ignoreDefaultValue=True)` and checks
        the result against the `ReservedNotSupportedValue` sentinel via
        `IUIAutomation::CheckNotSupported`. Unlike
        `juia._com.uia.Uia.get_property` (which returns a documented
        default for unsupported properties), this distinguishes "not supported"
        from "supported with a value", so accessors can raise on genuine
        non-support.
        """
        if property_id != PropertyId.BOUNDING_RECTANGLE:
            _observe.before_read(self)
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
            "Use element.supported_properties() to list supported properties."
        )

    # -- Base properties (30000-30026) ---------------------------------------

    @property
    def runtime_id(self) -> tuple[int, ...]:
        """Opaque array of integers uniquely identifying this element.

        Stable only within a session and only on the same desktop. Treat as
        opaque and use only for equality comparison between two elements.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return tuple(int(v) for v in self._require(PropertyId.RUNTIME_ID))

    @property
    def bounding_rectangle(self) -> Rectangle:
        """Physical screen coordinates of the rectangle enclosing the element.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        left, top, width, height = self._require(PropertyId.BOUNDING_RECTANGLE)
        return Rectangle(left, top, left + width, top + height)

    @property
    def process_id(self) -> int:
        """OS process identifier (PID) of the application that owns this element.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.PROCESS_ID))

    @property
    def control_type(self) -> ControlType:
        """The element's control type (e.g. `BUTTON`, `EDIT`).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        - Raises `ValueError`: If the element reports a control-type id that is not
            a known `juia.enums.ControlType` member.
        """
        raw = self._require(PropertyId.CONTROL_TYPE)
        return ControlType(int(raw))

    @property
    def localized_control_type(self) -> str:
        """Localized, human-readable description of the control type (e.g. "button").

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.LOCALIZED_CONTROL_TYPE))

    @property
    def name(self) -> str:
        """The element's name (matches on-screen label text, mnemonic stripped).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.NAME))

    @property
    def accelerator_key(self) -> str:
        """Shortcut key combination as a string (e.g. "Ctrl+O").

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ACCELERATOR_KEY))

    @property
    def access_key(self) -> str:
        """The access key / mnemonic character (e.g. "F" for Alt+F).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ACCESS_KEY))

    @property
    def has_keyboard_focus(self) -> bool:
        """Whether this element currently has keyboard focus.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.HAS_KEYBOARD_FOCUS))

    @property
    def is_keyboard_focusable(self) -> bool:
        """Whether the element can accept keyboard focus.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_KEYBOARD_FOCUSABLE))

    @property
    def is_enabled(self) -> bool:
        """Whether the element is enabled and interactable.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_ENABLED))

    @property
    def automation_id(self) -> str:
        """Developer-assigned identifier string, stable across app instances.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.AUTOMATION_ID))

    @property
    def class_name(self) -> str:
        """Class name assigned by the control developer (e.g. "Edit" or "Button").

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.CLASS_NAME))

    @property
    def help_text(self) -> str:
        """Help text associated with the element (e.g. placeholder text).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.HELP_TEXT))

    @property
    def culture(self) -> int:
        """Locale identifier (LCID) for the element's language/culture.

        This is a Windows LCID integer (for example, `1033` for `en-US`).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.CULTURE))

    @property
    def is_control_element(self) -> bool:
        """Whether the element appears in the control view of the UIA tree.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_CONTROL_ELEMENT))

    @property
    def is_content_element(self) -> bool:
        """Whether the element appears in the content view of the UIA tree.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_CONTENT_ELEMENT))

    @property
    def is_password(self) -> bool:
        """Whether the element contains protected/password content.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_PASSWORD))

    @property
    def native_window_handle(self) -> int:
        """The element's HWND (window handle), or 0 if the element has no HWND.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.NATIVE_WINDOW_HANDLE))

    @property
    def item_type(self) -> str:
        """Type description for list items (e.g. "Document File", "Folder").

        The value is provider-defined and may be localized.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ITEM_TYPE))

    @property
    def is_offscreen(self) -> bool:
        """Whether the element is scrolled or collapsed out of view.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_OFFSCREEN))

    @property
    def orientation(self) -> OrientationType:
        """Orientation of the control (horizontal/vertical/none).

        Meaningful for scroll bars, sliders, and similar controls. Returns
        `juia.enums.OrientationType.NONE` if the control has no
        orientation.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return OrientationType(int(self._require(PropertyId.ORIENTATION)))

    @property
    def framework_id(self) -> str:
        """Name of the underlying UI framework (e.g. "Win32", "WPF", "Chrome").

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.FRAMEWORK_ID))

    @property
    def is_required_for_form(self) -> bool:
        """Whether the element must be filled out on a form.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_REQUIRED_FOR_FORM))

    @property
    def item_status(self) -> str:
        """Status text for an item (e.g. "Busy", "Connected").

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ITEM_STATUS))

    # -- Newer properties (30100+) -------------------------------------------
    # These may not be supported by all elements; unsupported raises.

    @property
    def aria_role(self) -> str:
        """ARIA role of the element (e.g. "button", "checkbox").

        The role token is reported by the provider; custom roles are possible.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ARIA_ROLE))

    @property
    def aria_properties(self) -> str:
        """ARIA properties as a provider-formatted string of name=value pairs.

        Pairs are separated by semicolons, e.g. `"checked=true;disabled=false"`.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ARIA_PROPERTIES))

    @property
    def is_data_valid_for_form(self) -> bool:
        """Whether the entered/selected value is valid for the form rule.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_DATA_VALID_FOR_FORM))

    @property
    def provider_description(self) -> str:
        """Formatted string with provider source info including proxy info.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.PROVIDER_DESCRIPTION))

    @property
    def optimize_for_visual_content(self) -> bool:
        """Whether the provider exposes only visible elements (performance hint).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.OPTIMIZE_FOR_VISUAL_CONTENT))

    @property
    def is_peripheral(self) -> bool:
        """Whether the element is peripheral UI (popups, flyouts, context menus).

        Peripheral UI does not take focus when it appears.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_PERIPHERAL))

    @property
    def position_in_set(self) -> int:
        """1-based ordinal location within a set of sibling elements.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.POSITION_IN_SET))

    @property
    def size_of_set(self) -> int:
        """Count of sibling elements in the set this element belongs to.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.SIZE_OF_SET))

    @property
    def level(self) -> int:
        """1-based hierarchy depth (lists, headings, structured data).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.LEVEL))

    @property
    def annotation_types(self) -> tuple[AnnotationType, ...]:
        """Annotation types attached to a document element (comment, spelling error, ...).

        Returns a tuple of `juia.enums.AnnotationType` members.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.ANNOTATION_TYPES)
        return tuple(AnnotationType(int(v)) for v in raw)

    @property
    def landmark_type(self) -> LandmarkType:
        """Landmark type (main, navigation, search, ...).

        When the value is `juia.enums.LandmarkType.CUSTOM`, use
        `localized_landmark_type` for a human-readable name.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return LandmarkType(int(self._require(PropertyId.LANDMARK_TYPE)))

    @property
    def localized_landmark_type(self) -> str:
        """Localized, human-readable landmark type name.

        Takes precedence over `landmark_type` when present.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.LOCALIZED_LANDMARK_TYPE))

    @property
    def full_description(self) -> str:
        """Localized, extended description text for the element.

        More detailed than `help_text`.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.FULL_DESCRIPTION))

    @property
    def fill_color(self) -> int:
        """Interior fill color as a Win32 COLORREF integer (`0x00BBGGRR`).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.FILL_COLOR))

    @property
    def outline_color(self) -> tuple[int, ...]:
        """Outline color(s) as Win32 COLORREF integers (`0x00BBGGRR`).

        Returns a tuple because the outline can have multiple color values
        (one per edge).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.OUTLINE_COLOR)
        return tuple(int(v) for v in raw)

    @property
    def fill_type(self) -> FillType:
        """How the element's interior is filled (color, gradient, picture, ...).

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return FillType(int(self._require(PropertyId.FILL_TYPE)))

    @property
    def visual_effects(self) -> VisualEffects:
        """Visual effects applied to the element (shadow, glow, bevel, ...).

        A bit field of `juia.enums.VisualEffects` members combinable
        with `|`.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return VisualEffects(int(self._require(PropertyId.VISUAL_EFFECTS)))

    @property
    def outline_thickness(self) -> tuple[float, ...]:
        """Outline width(s) in the provider's logical units.

        Returns a tuple because the outline can have different thicknesses per
        edge.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.OUTLINE_THICKNESS)
        return tuple(float(v) for v in raw)

    @property
    def center_point(self) -> Point:
        """Center X,Y in the provider's logical page space.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return Point(*self._require(PropertyId.CENTER_POINT))

    @property
    def rotation(self) -> float:
        """Rotation angle of the element, in degrees.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return float(self._require(PropertyId.ROTATION))

    @property
    def size(self) -> tuple[float, float]:
        """Width and height of the element, in logical units.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.SIZE)
        return float(raw[0]), float(raw[1])

    @property
    def live_setting(self) -> LiveSetting:
        """How aggressively to notify the user of changes to a live region.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return LiveSetting(int(self._require(PropertyId.LIVE_SETTING)))

    @property
    def heading_level(self) -> HeadingLevel:
        """Heading level (1-9, or none) of the element.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return HeadingLevel(int(self._require(PropertyId.HEADING_LEVEL)))

    @property
    def is_dialog(self) -> bool:
        """Whether the element is a dialog window.

        - Raises `PropertyNotSupportedError`: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_DIALOG))

    # -- Generic property access & discovery ---------------------------------

    def get_property(self, property_id: PropertyId) -> object:
        """Read any element property by id (a generic escape hatch).

        TODO: the goal is to have all props as accessors. Why do we not have it?
        Use this for properties without a typed accessor (e.g. element-reference
        properties like `LABELED_BY`) or for debugging and inspection. The raw
        value is returned with no type conversion. Unlike the typed accessors,
        this does not raise `PropertyNotSupportedError`; it returns the
        UIA-documented default value for unsupported properties.
        """
        if property_id != PropertyId.BOUNDING_RECTANGLE:
            _observe.before_read(self)
        try:
            return self._uia.get_property(self._native_element, property_id)
        except JuiaError as exc:
            _raise_with_context(exc, f"while reading property {property_id.name} of {self!r}")

    def supported_properties(self) -> list[PropertyId]:
        """Return the property ids this element reports as supported.

        TODO: are custom props really possible? Then we should have a raw_supported_properties that allows retrieving all ids. then also adjust docs elsewhere.
        Custom property ids registered by third-party providers (not in
        `juia.enums.PropertyId`) are filtered out.
        """
        _observe.before_read(self)
        try:
            return self._uia.get_supported_properties(self._native_element)
        except JuiaError as exc:
            _raise_with_context(exc, f"while listing supported properties of {self!r}")


def _warn_if_cursor_in_rect(rect: Rectangle) -> None:
    try:
        point = mouse.get_position()
    except OSError:
        return
    if rect.contains(point):
        left, top, right, bottom = rect.to_int_box()
        warnings.warn(
            f"Mouse cursor at ({point.x}, {point.y}) is inside the screenshot "
            f"rectangle ({left}, {top}, {right}, {bottom}); hover effects or "
            "tooltips may change the capture.",
            UserWarning,
            stacklevel=4,
        )

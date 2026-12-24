"""End-to-end smoke test against a real Windows application.

Skipped automatically when not on Windows or when the UIA COM stack is
unavailable.
"""

import ctypes
import os
import re
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from juia import Locator, WaitConfig, Window, expect

#: Edge can take a while to appear in the UIA tree in the sandbox; poll generously.
WAIT = WaitConfig(timeout=10.0)

if TYPE_CHECKING:
    from collections.abc import Generator

pytestmark = pytest.mark.e2e


def _find_edge() -> str | None:
    """Locate ``msedge.exe`` via the standard install locations."""

    candidates = [
        Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        for base in (
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        )
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


#: A self-contained page with a distinctive <title> so we can locate the window by
#: its title in the UIA tree.
_DEFAULT_PAGE = "data:text/html,<title>juia-edge-test</title><h1>juia edge smoke test</h1>"


@contextmanager
def edge(page: str = _DEFAULT_PAGE) -> Generator[subprocess.Popen[bytes]]:
    """Launch a dedicated, isolated Edge instance and terminate it afterwards.

    Uses a throwaway user-data dir and a ``data:`` URL so the test needs no
    network access and does not disturb the user's real browser profile. Use it
    in a ``with`` block::

        with edge() as proc:
            ...
    """
    msedge = _find_edge()
    if msedge is None:
        pytest.skip("msedge.exe is not available on this system")

    # ``ignore_cleanup_errors``: Edge may still hold file handles in the profile
    # dir for a moment after it is terminated, so best-effort cleanup avoids a
    # spurious PermissionError on Windows.
    with tempfile.TemporaryDirectory(prefix="juia-edge-", ignore_cleanup_errors=True) as profile:
        proc = subprocess.Popen(
            [
                msedge,
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                # Chromium treats a fully covered window as hidden, hiding its web
                # content from UIA; tests often run behind the terminal.
                "--disable-features=CalculateNativeWinOcclusion",
                "--new-window",
                page,
            ]
        )
        try:
            # Wait until Edge is up, then bring it to the foreground: physical
            # input and screenshots must reach the browser, not the terminal.
            _edge_window_locator().find(wait=WAIT).focus()
            yield proc
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


_PAGE_TITLE = "juia-edge-test"


def _edge_window_locator() -> Locator[Window]:
    """Return a *locator* (spec) for the Edge top-level window.

    Building the locator performs no COM work; the caller resolves it with
    ``.find()``. The full window title varies across Edge versions/locales, so we
    match it with a regex matcher.
    """
    from juia import ControlType, Matches, TreeScope

    return Locator.desktop().child(
        ControlType.WINDOW,
        scope=TreeScope.CHILDREN,
        name=Matches(rf"{re.escape(_PAGE_TITLE)}.*Edge"),
    )


def test_edge_window_is_found_in_uia_tree() -> None:
    with edge():
        # child() builds a spec; find() resolves it. Edge can be slow to appear in
        # the UIA tree, so wait generously for the window; controls beneath it are
        # fast and use the default wait.
        window = _edge_window_locator().find(wait=WAIT)
        assert isinstance(window, Window)
        assert _PAGE_TITLE in window.name
        # Chromium-based Edge frames use this Win32 class name.
        assert window.class_name == "Chrome_WidgetWin_1"


def test_edge_document_and_content_are_reachable() -> None:
    from juia import ControlType

    with edge():
        window_locator = _edge_window_locator()

        # The rendered page appears as a DOCUMENT element within the frame. The
        # first descendant query beneath the window triggers Chromium's lazy a11y
        # tree build, so wait generously; controls beneath the DOCUMENT are fast.
        document = window_locator.child(ControlType.DOCUMENT).find(wait=WAIT)
        assert document.control_type is ControlType.DOCUMENT

        # The <h1> heading text should be present as TEXT elements in the tree.
        texts = window_locator.child(ControlType.TEXT).find_all()
        assert any("juia edge smoke test" in t.name for t in texts)


def test_edge_locator_element_roundtrip_finds_same_element() -> None:
    """Hopping locator -> element -> locator resolves to the same live element.

    Verifies the spec/live round-trip end-to-end: resolving a window, taking its
    ``as_locator()``, and searching *beneath that pinned element* for the DOCUMENT
    must yield the same element as searching for the DOCUMENT straight from the
    window locator. Element equality is by UIA RuntimeId, so this confirms both
    paths land on the exact same node.
    """
    from juia import ControlType

    with edge():
        window_locator = _edge_window_locator()

        # Path A: locator -> child -> find (search straight from the spec).
        # The first descendant query beneath the window triggers Chromium's lazy
        # a11y tree build, so wait generously.
        document_direct = window_locator.child(ControlType.DOCUMENT).find(wait=WAIT)

        # Path B: locator -> find -> as_locator -> child -> find (hop through a
        # live element, then search beneath the pinned element).
        window = window_locator.find()
        document_via_element = window.as_locator().child(ControlType.DOCUMENT).find()

        assert document_direct == document_via_element
        # And the round-tripped window locator resolves back to the same window.
        assert window.as_locator().find() == window


#: A page whose only button relabels itself from "Click me" to "Clicked!" when
#: activated. UIA exposes a button's visible text as its Name, so a physical click
#: is observable purely through the UIA tree (no screenshot needed). Keeps the same
#: <title> as the default page so ``_edge_window_locator`` still matches the window.
_CLICK_PAGE = (
    f"data:text/html,<title>{_PAGE_TITLE}</title>"
    "<button onclick=\"this.textContent='Clicked!'\">Click me</button>"
)


def test_edge_physical_click_activates_a_web_button() -> None:
    """A synthesized physical click on a real element triggers its behaviour.

    Exercises the full physical-input path end to end: resolve the button element,
    compute its clickable point, move the OS cursor there and click via SendInput,
    then confirm the page reacted (the button's UIA Name changed).
    """
    from juia import ControlType

    with edge(_CLICK_PAGE):
        window = _edge_window_locator()

        # Wait for the button to attach (Chromium builds the page a11y tree
        # lazily — the first descendant query triggers the build), then physically
        # click it -- no pattern invoke, a real cursor click.
        button = window.child(ControlType.BUTTON, name="Click me").find(wait=WAIT)
        button.click()

        # The click must have relabeled the button.
        clicked = window.child(ControlType.BUTTON, name="Clicked!").find()
        assert clicked.name == "Clicked!"


#: A page with a text input and a heading that mirrors the input's value via JS.
#: Typing into the EDIT element is observable by reading its ValuePattern.Value
#: (or the mirror heading's text). Keeps the same <title> for window matching.
_TYPE_PAGE = (
    f"data:text/html,<title>{_PAGE_TITLE}</title>"
    "<input id='field' type='text' aria-label='test-input-field'>"
    "<h2 id='mirror'>(empty)</h2>"
    "<script>"
    "document.getElementById('field').addEventListener('input', function(){{"
    "  document.getElementById('mirror').textContent = this.value || '(empty)';"
    "}});"
    "</script>"
)


def test_edge_keyboard_types_text_into_input_field() -> None:
    """Synthesized keyboard input types text into a real Edge input field.

    Exercises the full keyboard path end to end: focus the EDIT element via UIA
    SetFocus, clear it via ValuePattern, then synthesize keystrokes via SendInput.
    Verifies the typed text is readable back through UIA (ValuePattern.Value).
    """
    from juia import ControlType, Key, KeySequence

    with edge(_TYPE_PAGE):
        window = _edge_window_locator()

        # Wait for the page's input field to attach (the first descendant query
        # triggers Chromium's lazy a11y tree build), then type.
        edit = window.child(ControlType.EDIT, name="test-input-field").find(wait=WAIT)

        # Type text using the KeySequence builder: clear (via ValuePattern),
        # type a string, then hit Tab to blur.
        edit.enter(
            KeySequence().chord(Key.CONTROL, Key.KEY_A).text("juia typed this!").keys(Key.TAB)
        )

        # Read back the value through UIA (ValuePattern, not Name — the Name is
        # the aria-label). The after_input_delay drain gives the target message
        # loop time to process the queued WM_CHAR events; poll because the
        # value readback can lag slightly behind SendInput.
        expect(edit).to_satisfy(
            lambda field: "juia typed this!" in (field.patterns.value.value or ""),
            wait=WaitConfig(timeout=5.0),
        )
        result = edit.patterns.value.value
        assert "juia typed this!" in (result or ""), (
            f"Expected typed text in ValuePattern.Value, got: {result!r}"
        )


def test_edge_screenshot_captures_window() -> None:
    """Element.screenshot() captures the Edge window as a Pillow image.

    Resolves the Edge window, takes a screenshot, and verifies the resulting
    Pillow image has non-zero dimensions (the process is per-monitor DPI aware,
    so the screenshot is captured at physical resolution and may exceed the
    logical bounding rectangle on high-DPI displays).
    """
    from PIL import Image

    with edge():
        window = _edge_window_locator().find(wait=WAIT)

        image = window.take_screenshot()

        assert isinstance(image, Image.Image)
        # The screenshot is captured at physical resolution; on a 250%-scaling
        # display the image is ~2.5x the logical bounding rectangle.  Just
        # assert it's a real, non-empty capture.
        assert image.width > 100, f"Image width too small: {image.width}"
        assert image.height > 100, f"Image height too small: {image.height}"


# -- Element.from_X round-trips ---------------------------------------------


def test_edge_from_point_round_trips_to_same_element() -> None:
    """Element.from_point(clickable_point) returns the same element.

    Resolves the Edge window, reads its clickable point, then asks UIA which
    element is at those screen coordinates. The result must be the same element
    (equality is by UIA RuntimeId).
    """
    from juia import Element

    with edge():
        window = _edge_window_locator().find(wait=WAIT)

        point = window.clickable_point()
        found = Element.from_point(point.x, point.y)

        assert found == window


def test_edge_from_handle_round_trips_to_same_element() -> None:
    """Element.from_handle(hwnd) returns the same element as the window.

    Resolves the Edge window, reads its native HWND, then wraps it back via
    ElementFromHandle. The result must be the same element.
    """
    from juia import Element

    with edge():
        window = _edge_window_locator().find(wait=WAIT)

        hwnd = window.native_window_handle
        assert hwnd != 0, "Edge window should expose a non-zero native window handle"

        found = Element.from_handle(hwnd)
        assert found == window


def test_edge_focused_round_trips_after_focus() -> None:
    """Element.focused() returns the element that was just focused.

    Focuses an EDIT field via UIA SetFocus, then retrieves the focused element.
    The result must be the same element (equality is by UIA RuntimeId).
    """
    from juia import ControlType, Element

    with edge(_TYPE_PAGE):
        window_locator = _edge_window_locator()

        edit = window_locator.child(ControlType.EDIT, name="test-input-field").find(wait=WAIT)
        edit.focus()

        # UIA SetFocus is synchronous but the focus state may take a moment to
        # propagate through the a11y tree; poll until focused() reports the edit.
        expect(edit).to_satisfy(
            lambda field: Element.focused() == field,
            wait=WaitConfig(timeout=5.0),
        )
        assert Element.focused() == edit


def test_edge_window_is_responsive() -> None:
    """Element.wait_until_responsive() succeeds against a real Edge window.

    Resolves the Edge window (which has a real HWND), then probes its
    responsiveness via SendMessageTimeout(WM_NULL). A freshly-launched, idle
    Edge window should process WM_NULL well within the default 1s timeout.
    """
    with edge():
        window = _edge_window_locator().find(wait=WAIT)
        assert window.native_window_handle != 0

        # Should not raise: Edge is a normal, responsive window.
        window.wait_until_responsive()


def test_edge_parent_navigation_walks_up_the_control_view() -> None:
    """Element.parent() climbs the real ControlView tree of a live Edge page.

    Resolves the page's BUTTON, then repeatedly climbs via ``parent()`` until
    the top-level window is reached: the ancestor chain must pass through the
    page's DOCUMENT element. The window's own parent must be the desktop root,
    whose ``parent()`` raise terminates any walk (chained climbs are finite and
    loud, never ``None``-propagating). Equality is by UIA RuntimeId.
    """
    from juia import ControlType, Element, ElementNotFoundError
    from juia._com.uia import _Uia

    with edge(_CLICK_PAGE):
        window_locator = _edge_window_locator()

        # Wait for the lazily-built page a11y tree, then climb up from the
        # button: its ancestors must include the DOCUMENT and the window.
        button = window_locator.child(ControlType.BUTTON, name="Click me").find(wait=WAIT)
        window = window_locator.find()

        ancestors: list[Element] = []
        node = button
        while node != window:
            node = node.parent()
            ancestors.append(node)

        assert any(a.control_type is ControlType.DOCUMENT for a in ancestors), (
            "button's parent chain did not pass through the page DOCUMENT"
        )

        # The top-level window's parent is the desktop root itself.
        uia = _Uia()
        desktop = Element(uia, uia.root_element())
        assert window.parent() == desktop

        # ... whose own parent() raises (the walk-finite guarantee).
        with pytest.raises(ElementNotFoundError):
            desktop.parent()


# -- Physical mouse: hover / scroll / drag ------------------------------------

#: A page whose button reveals a marker on ``mouseenter`` (no braces in the JS so
#: the data: URL stays plain-string friendly). The reaction is observable through
#: the UIA tree as a new TEXT element.
_HOVER_PAGE = (
    f"data:text/html,<title>{_PAGE_TITLE}</title>"
    "<button id='b'>Hover me</button>"
    "<h2 id='state'>unhovered</h2>"
    "<script>var b=document.getElementById('b'),s=document.getElementById('state');"
    "b.onmouseenter=()=>s.textContent='hovered';"
    "b.onmouseleave=()=>s.textContent='unhovered';</script>"
)


def test_edge_hover_reveals_hover_tracked_state() -> None:
    """A stepped hover over a real element triggers its mouseenter handler.

    Exercises the hover path end to end: resolve the button, travel the cursor
    to its clickable point with interpolated steps, and confirm the page
    reacted (a TEXT element appeared with the hover marker).
    """
    from juia import ControlType

    with edge(_HOVER_PAGE):
        window = _edge_window_locator()

        button = window.child(ControlType.BUTTON, name="Hover me").find(wait=WAIT)
        button.hover()

        # The default find() polls, so it doubles as the "wait for the
        # mouseenter handler to run" step.
        marker = window.child(ControlType.TEXT, name="hovered").find()
        assert marker.name == "hovered"


#: A tall page that flips a marker once the window is scrolled down (the wheel
#: lands on whatever is under the cursor, so we scroll over the DOCUMENT).
_SCROLL_PAGE = (
    f"data:text/html,<title>{_PAGE_TITLE}</title>"
    "<h2 id='state'>no scroll</h2>"
    "<div style='height:4000px'></div>"
    "<script>onscroll=()=>{"
    "if(scrollY>100)document.getElementById('state').textContent='did scroll';};</script>"
)


def test_edge_wheel_scroll_scrolls_the_page_under_the_cursor() -> None:
    """A synthesized wheel scroll over the document scrolls the real page.

    Exercises the scroll path end to end: move the cursor to the document's
    clickable point, inject MOUSEEVENTF_WHEEL notches downward, and confirm the
    page's scroll position changed (the marker TEXT element flipped).
    """
    from juia import ControlType, WheelDirection

    with edge(_SCROLL_PAGE):
        window = _edge_window_locator()

        document = window.child(ControlType.DOCUMENT).find(wait=WAIT)
        document.scroll(WheelDirection.DOWN, 5)

        marker = window.child(ControlType.TEXT, name="did scroll").find()
        assert marker.name == "did scroll"


#: A page with a range slider. UIA exposes it as a SLIDER control whose current
#: value is readable via the RangeValue pattern, so a physical drag is observable
#: without screenshots: drag the thumb toward the right end of the track and the
#: value must increase.
_DRAG_PAGE = (
    f"data:text/html,<title>{_PAGE_TITLE}</title>"
    "<input id='s' type='range' min='0' max='100' value='10' aria-label='test-slider'>"
)


def test_edge_drag_moves_a_slider() -> None:
    """A synthesized mouse drag moves a real slider's thumb.

    Exercises the drag path end to end: resolve the SLIDER element, read its
    value via the RangeValue pattern, drag toward the right end of its bounding
    rectangle (press -> stepped travel -> release), and confirm the value
    increased.
    """
    from juia import ControlType, Point, Slider

    with edge(_DRAG_PAGE):
        window = _edge_window_locator()

        slider = window.child(ControlType.SLIDER, name="test-slider").find(wait=WAIT)
        assert isinstance(slider, Slider)
        initial_value = slider.value

        # Drag toward the right end of the slider's own track.
        rect = slider.bounding_rectangle
        target = Point(int(rect.right) - 10, rect.center.y)
        slider.drag_to(target)

        expect(slider).to_satisfy(
            lambda control: control.value > initial_value + 20.0,
            wait=WaitConfig(timeout=5.0),
        )
        final_value = slider.value
        assert final_value > initial_value + 20.0, (
            f"Slider value did not increase enough after the drag: {initial_value} -> {final_value}"
        )


def _win32_process_id(hwnd: int) -> int:
    """The real (Win32) pid owning ``hwnd``, independent of UIA."""
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    return pid.value


def test_edge_application_scoped_locator_follows_restarts() -> None:
    """An Application-scoped locator follows the app across a restart.

    One ``Application`` handle and one stored window locator are aimed at a
    first Edge process; after that instance is terminated and a new one starts,
    re-attaching the handle makes the *same* locator resolve against the new
    process -- the pid is read at resolution time, nothing is rebuilt.

    Windows Sandbox deliberately reports 0 for UIA's ProcessId property (so the
    process-scoping condition would match nothing); the probe below skips there.
    The pid re-read itself is covered by the unit tests in either environment.
    """
    from juia import Application, Matches

    app = Application()
    locator = app.window(name=Matches(rf"{re.escape(_PAGE_TITLE)}.*Edge"))

    with edge() as first:
        # Probe unscoped (works even where UIA process ids are hidden).
        window = _edge_window_locator().find(wait=WAIT)
        if window.process_id != _win32_process_id(window.native_window_handle):
            pytest.skip("this environment does not expose UIA process ids (Windows Sandbox)")

        app.attach(first)
        first_window = locator.find(wait=WAIT)
        assert first_window.process_id == first.pid

    with edge() as second:
        app.attach(second)
        second_window = locator.find(wait=WAIT)
        assert second_window.process_id == second.pid


# -- Application process lifecycle (real processes) ---------------------------


def test_application_lifecycle_kills_a_windowless_process() -> None:
    """start -> is_running -> close (escalates) -> wait_for_exit, on a real process.

    The sleeper is a console process with no top-level window, so the graceful
    ``WM_CLOSE`` request has nothing to reach and :meth:`close` escalates to
    ``kill`` -- the full escalation path against a real process.
    """
    from juia import Application

    app = Application()
    app.start(sys.executable, "-c", "import time; time.sleep(60)")

    assert app.is_running()
    assert app.exit_code is None

    assert app.close(timeout=0.5) is False

    assert app.wait_for_exit(timeout=10) == 1
    assert not app.is_running()
    assert app.exit_code == 1


def test_application_lifecycle_closes_edge_gracefully() -> None:
    """A graceful shutdown of a real GUI app: WM_CLOSE makes Edge exit on its own."""
    from juia import Application

    msedge = _find_edge()
    if msedge is None:
        pytest.skip("msedge.exe is not available on this system")

    with tempfile.TemporaryDirectory(prefix="juia-edge-", ignore_cleanup_errors=True) as profile:
        app = Application()
        app.start(
            msedge,
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--new-window",
            _DEFAULT_PAGE,
        )
        try:
            # Wait until the window exists, then ask for a graceful close.
            _edge_window_locator().find(wait=WAIT)
            assert app.close(timeout=20.0) is True
            assert not app.is_running()
            assert app.exit_code is not None
        finally:
            app.kill()  # best-effort cleanup if anything above failed


def test_edge_attach_by_executable_path() -> None:
    """attach(<image path>) resolves a running process by its full image path.

    Other Edge instances may share the image, so the matches are scanned until
    the handle points at the process this test launched.
    """
    from juia import Application
    from juia.exceptions import ProcessNotFoundError

    msedge = _find_edge()
    if msedge is None:
        pytest.skip("msedge.exe is not available on this system")

    with edge() as proc:
        _edge_window_locator().find(wait=WAIT)  # wait until Edge is up

        app = Application()
        index = 0
        while True:
            try:
                app.attach(msedge, index=index)
            except ProcessNotFoundError:
                pytest.fail("the launched Edge process was not found by image path")
            if app.process_id == proc.pid:
                break
            index += 1

        assert app.is_running()

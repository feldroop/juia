"""End-to-end smoke test against a real Windows application.

Skipped automatically when not on Windows or when the UIA COM stack is
unavailable.
"""

import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from simple_uia import Locator, Window

if TYPE_CHECKING:
    from collections.abc import Iterator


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
_DEFAULT_PAGE = (
    "data:text/html,<title>simple-uia-edge-test</title><h1>simple-uia edge smoke test</h1>"
)


@contextmanager
def edge(page: str = _DEFAULT_PAGE) -> Iterator[subprocess.Popen[bytes]]:
    """Launch a dedicated, isolated Edge instance and terminate it afterwards.

    Uses a throwaway user-data dir and a ``data:`` URL so the test needs no
    network access and does not disturb the user's real browser profile. Use it
    in a ``with`` block::

        with edge() as proc:
            ...
    """
    msedge = _find_edge()
    if msedge is None:
        pytest.fail("msedge.exe is not available on this system")

    # ``ignore_cleanup_errors``: Edge may still hold file handles in the profile
    # dir for a moment after it is terminated, so best-effort cleanup avoids a
    # spurious PermissionError on Windows.
    with tempfile.TemporaryDirectory(
        prefix="simple-uia-edge-", ignore_cleanup_errors=True
    ) as profile:
        proc = subprocess.Popen(
            [
                msedge,
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                "--new-window",
                page,
            ]
        )
        try:
            yield proc
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


_PAGE_TITLE = "simple-uia-edge-test"


def _edge_window_locator() -> Locator[Window]:
    """Return a *locator* (spec) for the Edge top-level window.

    Building the locator performs no COM work; the caller resolves it with
    ``.find()``. The full window title varies across Edge versions/locales, so we
    match it with a regex matcher.
    """
    from simple_uia import ControlType, Desktop, NameMatches, TreeScope

    desktop = Desktop()
    return desktop.child(
        ControlType.WINDOW,
        by=NameMatches(rf"{re.escape(_PAGE_TITLE)}.*Edge"),
        scope=TreeScope.DIRECT,
    )


def test_edge_window_is_found_in_uia_tree() -> None:
    with edge():
        # child() builds a spec; find() resolves it (polling by default).
        window = _edge_window_locator().find()
        assert isinstance(window, Window)
        assert _PAGE_TITLE in window.name
        # Chromium-based Edge frames use this Win32 class name.
        assert window.class_name == "Chrome_WidgetWin_1"


def test_edge_document_and_content_are_reachable() -> None:
    from simple_uia import ControlType, Poll

    with edge():
        window_locator = _edge_window_locator()

        # The rendered page appears as a DOCUMENT element within the frame.
        document = window_locator.child(ControlType.DOCUMENT).find()
        assert document.control_type is ControlType.DOCUMENT

        # The <h1> heading text should be present as TEXT elements in the tree.
        texts = window_locator.child(ControlType.TEXT).find_all(wait=Poll(timeout=20.0))
        assert any("simple-uia edge smoke test" in t.name for t in texts)


def test_edge_locator_element_roundtrip_finds_same_element() -> None:
    """Hopping locator -> element -> locator resolves to the same live element.

    Verifies the spec/live round-trip end-to-end: resolving a window, taking its
    ``as_locator()``, and searching *beneath that pinned element* for the DOCUMENT
    must yield the same element as searching for the DOCUMENT straight from the
    window locator. Element equality is by UIA RuntimeId, so this confirms both
    paths land on the exact same node.
    """
    from simple_uia import ControlType, Poll

    with edge():
        window_locator = _edge_window_locator()

        # Path A: locator -> child -> find (search straight from the spec).
        # Poll: the page's DOCUMENT attaches slightly after the window appears.
        document_direct = window_locator.child(ControlType.DOCUMENT).find(wait=Poll(timeout=20.0))

        # Path B: locator -> find -> as_locator -> child -> find (hop through a
        # live element, then search beneath the pinned element).
        window = window_locator.find()
        document_via_element = (
            window.as_locator().child(ControlType.DOCUMENT).find(wait=Poll(timeout=20.0))
        )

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
    from simple_uia import ControlType, NameIs, Poll

    with edge(_CLICK_PAGE):
        window = _edge_window_locator()

        # Wait for the button to attach (Chromium builds the page a11y tree lazily),
        # then physically click it -- no pattern invoke, a real cursor click.
        button = window.child(ControlType.BUTTON, by=NameIs("Click me")).find(
            wait=Poll(timeout=20.0)
        )
        button.click()

        # The click must have relabeled the button; poll for the new Name.
        clicked = window.child(ControlType.BUTTON, by=NameIs("Clicked!")).find(
            wait=Poll(timeout=10.0)
        )
        assert clicked.name == "Clicked!"

"""End-to-end smoke test against a real Windows application.

Skipped automatically when not on Windows or when the UIA COM stack is
unavailable.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows-only")


def test_desktop_finds_top_level_windows() -> None:
    from simple_uia import ControlType, Desktop, TreeScope

    desktop = Desktop()
    assert desktop.name  # the desktop root has a name
    windows = desktop.children(ControlType.WINDOW, scope=TreeScope.DIRECT)
    assert isinstance(windows, list)


def _find_edge() -> str | None:
    """Locate ``msedge.exe`` via PATH or the standard install locations."""
    found = shutil.which("msedge.exe")
    if found is not None:
        return found

    candidates = [
        os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
        for base in (
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        )
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


@pytest.fixture
def edge() -> Iterator[subprocess.Popen[bytes]]:
    """Launch a dedicated, isolated Edge instance and terminate it afterwards.

    Uses a throwaway user-data dir and a ``data:`` URL so the test needs no
    network access and does not disturb the user's real browser profile.
    """
    import tempfile

    msedge = _find_edge()
    if msedge is None:
        pytest.skip("msedge.exe is not available on this system")

    # A self-contained page with a distinctive <title> so we can locate the
    # window by its title in the UIA tree.
    page = "data:text/html,<title>simple-uia-edge-test</title><h1>simple-uia edge smoke test</h1>"
    with tempfile.TemporaryDirectory(prefix="simple-uia-edge-") as profile:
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


def _find_edge_window(timeout: float = 20.0):
    """Return the Edge top-level window whose title contains the page title.

    The current finder API supports only exact kwargs matches, and the full
    window title varies across Edge versions/locales (e.g. a zero-width space
    inside "Microsoft Edge"). So we poll the direct WINDOW children of the
    desktop and match on a substring of the title instead.
    """
    from simple_uia import ControlType, Desktop, TreeScope

    desktop = Desktop()
    deadline = time.perf_counter() + timeout
    while True:
        for window in desktop.children(ControlType.WINDOW, scope=TreeScope.DIRECT):
            if _PAGE_TITLE in window.name:
                return window
        if time.perf_counter() >= deadline:
            return None
        time.sleep(0.25)


def test_edge_window_is_found_in_uia_tree(edge: subprocess.Popen[bytes]) -> None:
    from simple_uia import Control

    window = _find_edge_window()
    assert window is not None, "Edge window with the test page title was not found"
    assert isinstance(window, Control)
    assert _PAGE_TITLE in window.name
    # Chromium-based Edge frames use this Win32 class name.
    assert window.class_name == "Chrome_WidgetWin_1"


def test_edge_document_and_content_are_reachable(edge: subprocess.Popen[bytes]) -> None:
    from simple_uia import ControlType, Poll, TreeScope

    window = _find_edge_window()
    assert window is not None, "Edge window with the test page title was not found"

    # The rendered page appears as a DOCUMENT element within the frame.
    document = window.child(
        ControlType.DOCUMENT,
        scope=TreeScope.RECURSIVE,
        wait=Poll(timeout=20.0),
    )
    assert document.control_type is ControlType.DOCUMENT

    # The <h1> heading text should be present as a TEXT element in the tree.
    texts = window.children(
        ControlType.TEXT,
        scope=TreeScope.RECURSIVE,
        wait=Poll(timeout=20.0),
    )
    assert any("simple-uia edge smoke test" in t.name for t in texts)

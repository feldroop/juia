"""Helpers for launching Microsoft Edge and locating its window with juia.

Shared by the example scripts so each script can focus on the feature it
demonstrates rather than on process/window plumbing.
"""

import ctypes
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from juia import ControlType, Locator, Matches, TreeScope, WaitConfig

if TYPE_CHECKING:
    from collections.abc import Generator

    from juia import Application, Window

#: Distinctive page title we can match on to find our specific Edge window.
EDGE_PAGE_TITLE = "juia-example"

#: Edge can be slow to open its window; only the first lookup after launch needs this.
EDGE_STARTUP_WAIT = WaitConfig(timeout=20.0)


def find_edge() -> str:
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
    raise FileNotFoundError("Could not find msedge.exe in the standard install locations.")


def edge_window_pattern(title: str = EDGE_PAGE_TITLE) -> Matches:
    """Return the name matcher for an Edge window showing a page titled ``title``.

    The full window title varies across Edge versions/locales (there is even a
    zero-width space inside "Microsoft Edge"), so the page title is matched with
    a regex rather than as an exact string.
    """
    return Matches(rf"{re.escape(title)}.*Edge")


def edge_window(title: str = EDGE_PAGE_TITLE) -> Locator[Window]:
    """Return a locator (spec) for our Edge window.

    Building the locator does no COM work; resolve it with ``.find()``.
    """
    return Locator.desktop().child(
        ControlType.WINDOW,
        scope=TreeScope.CHILDREN,
        name=edge_window_pattern(title),
    )


def _edge_arguments(page: str, profile: str) -> list[str]:
    """Command-line arguments for an isolated Edge instance showing ``page``."""
    return [
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        # Chromium builds its accessibility tree lazily; ask for it eagerly
        # so the examples do not depend on the AT-client detection heuristic.
        "--force-renderer-accessibility",
        # A fully covered window is treated as hidden, hiding its web
        # content from UIA; examples often run behind the terminal.
        "--disable-features=CalculateNativeWinOcclusion",
        "--new-window",
        page,
    ]


@contextmanager
def launch_edge(page: str) -> Generator[subprocess.Popen[bytes]]:
    """Launch a dedicated, isolated Edge instance; terminate it on exit.

    Uses a throwaway user-data dir and a ``data:`` URL, so it needs no network
    access and does not touch the user's real browser profile. Use in a ``with``
    block::

        with launch_edge(page):
            window = edge_window().find(wait=EDGE_STARTUP_WAIT)
            ...
    """
    with tempfile.TemporaryDirectory(prefix="juia-example-", ignore_cleanup_errors=True) as profile:
        proc = subprocess.Popen([find_edge(), *_edge_arguments(page, profile)])
        try:
            yield proc
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


@contextmanager
def start_edge_app(
    app: Application,
    page: str,
    *,
    title: str = EDGE_PAGE_TITLE,
) -> Generator[Window]:
    """Start Edge through ``app`` and yield its resolved window.

    ``app.start`` attaches the handle to the new process, so locators declared
    against ``app`` (such as a POM's class attributes) resolve against this
    launch. The app is closed on exit, escalating to ``kill`` if needed.
    """
    with tempfile.TemporaryDirectory(
        prefix="juia-edge-app-", ignore_cleanup_errors=True
    ) as profile:
        app.start(find_edge(), *_edge_arguments(page, profile))
        try:
            yield edge_window(title).find(wait=EDGE_STARTUP_WAIT)
        finally:
            if app.is_running():
                app.close(timeout=20.0)
            if app.is_running():
                app.kill()


def uia_process_ids_visible(window: Window) -> bool:
    """Return whether UIA exposes ``window``'s real process id.

    Windows Sandbox reports ``ProcessId = 0`` for every element, which makes
    process-scoped locators match nothing. The Win32 window owner still reports
    the true pid, so comparing the two is a reliable probe.
    """
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(
        ctypes.c_void_p(window.native_window_handle), ctypes.byref(pid)
    )
    return window.process_id == pid.value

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

from juia import (
    Application,
    ControlType,
    ElementNotAvailableError,
    ElementNotFoundError,
    Locator,
    Matches,
    TreeScope,
    WaitConfig,
    poll,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from juia import Window

#: Distinctive page title we can match on to find our specific Edge window.
EDGE_PAGE_TITLE = "juia-example"

#: Env var through which ``run_all.py`` gives examples its warm Edge profile.
EDGE_WARM_PROFILE_ENV = "JUIA_EXAMPLE_EDGE_PROFILE"

#: Host window title; intentionally does not match ``edge_window()``.
EDGE_HOST_TITLE = "juia-edge-host"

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


def _close_window(title: str) -> None:
    """Close the Edge window titled ``title`` if it is still open."""
    try:
        window = edge_window(title).find(wait=WaitConfig(timeout=1.0))
    except ElementNotFoundError:
        return
    try:
        window.close()
    except ElementNotAvailableError:
        return
    poll(
        lambda: edge_window(title).find_all(),
        lambda windows: not windows,
        wait=WaitConfig(timeout=5.0),
    )


@contextmanager
def _edge_process(
    page: str,
    *,
    prefix: str,
    title: str,
    app: Application | None = None,
) -> Generator[tuple[Application, str]]:
    """Run Edge in a throwaway profile and close it on exit; yield app and profile."""
    with tempfile.TemporaryDirectory(prefix=prefix, ignore_cleanup_errors=True) as profile:
        target = Application() if app is None else app
        target.start(find_edge(), *_edge_arguments(page, profile))
        try:
            yield target, profile
        finally:
            try:
                _close_window(title)
            finally:
                if target.is_running():
                    target.close(timeout=20.0)


@contextmanager
def launch_edge(page: str, *, title: str = EDGE_PAGE_TITLE) -> Generator[None]:
    """Show ``page`` in an isolated Edge window for the duration of the block.

    Standalone runs launch a throwaway Edge instance with its own profile and
    terminate it on exit. Under ``run_all.py``, ``EDGE_WARM_PROFILE_ENV`` points
    at a warm host instance, so the window opens in the already-running browser;
    the host (and its windows) close when ``run_all`` finishes.

    Uses a ``data:`` URL, so it needs no network access and does not touch the
    user's real browser profile. Use in a ``with`` block::

        with launch_edge(page, title=title):
            window = edge_window(title).find(wait=EDGE_STARTUP_WAIT)
            ...
    """
    warm_profile = os.environ.get(EDGE_WARM_PROFILE_ENV)
    if warm_profile:
        # The launcher hands the URL to the warm host and exits; it is not the
        # browser process, so there is no Application handle to retain.
        subprocess.run([find_edge(), *_edge_arguments(page, warm_profile)], check=False)
        try:
            yield
        finally:
            _close_window(title)
        return
    with _edge_process(page, prefix="juia-example-", title=title):
        yield


@contextmanager
def warm_edge_host() -> Generator[str]:
    """Run one shared Edge instance for the examples; yield its profile path."""
    host_page = f"data:text/html,<title>{EDGE_HOST_TITLE}</title>host"
    with _edge_process(host_page, prefix="juia-example-host-", title=EDGE_HOST_TITLE) as (
        _,
        profile,
    ):
        edge_window(EDGE_HOST_TITLE).find(wait=EDGE_STARTUP_WAIT)
        yield profile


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
    with _edge_process(page, prefix="juia-edge-app-", title=title, app=app):
        yield edge_window(title).find(wait=EDGE_STARTUP_WAIT)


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

"""Helpers for launching Microsoft Edge and locating its window with juia.

Shared by the example scripts so each script can focus on the feature it
demonstrates rather than on process/window plumbing.
"""

import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from juia import ControlType, Locator, Matches, TreeScope

if TYPE_CHECKING:
    from collections.abc import Generator

    from juia import Window

#: Distinctive page title we can match on to find our specific Edge window.
EDGE_PAGE_TITLE = "juia-example"


def data_page(body: str, *, title: str = EDGE_PAGE_TITLE) -> str:
    """Wrap ``body`` in a self-contained ``data:`` page with a distinctive title."""
    return f"data:text/html,<title>{title}</title>{body}"


#: A self-contained page (no network needed) with a known title and some content.
_PAGE = data_page(
    "<h1>juia example page</h1><button>A button</button><input type='text' value='some text'>"
)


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


@contextmanager
def launch_edge(page: str = _PAGE) -> Generator[subprocess.Popen[bytes]]:
    """Launch a dedicated, isolated Edge instance; terminate it on exit.

    Uses a throwaway user-data dir and a ``data:`` URL, so it needs no network
    access and does not touch the user's real browser profile. Use in a ``with``
    block::

        with launch_edge():
            window = edge_window().find()
            ...
    """
    import tempfile

    msedge = find_edge()
    with tempfile.TemporaryDirectory(prefix="juia-example-", ignore_cleanup_errors=True) as profile:
        proc = subprocess.Popen(
            [
                msedge,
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
        )
        try:
            yield proc
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


def edge_window() -> Locator[Window]:
    """Return a locator (spec) for our Edge window.

    Building the locator does no COM work; resolve it with ``.find()``. The full
    window title varies across Edge versions/locales (there is even a zero-width
    space inside "Microsoft Edge"), so we match it with a regex.
    """
    return Locator.desktop().child(
        ControlType.WINDOW,
        scope=TreeScope.CHILDREN,
        name=Matches(rf"{re.escape(EDGE_PAGE_TITLE)}.*Edge"),
    )

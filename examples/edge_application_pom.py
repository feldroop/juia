"""A static Page Object Model over a continuously restarted Edge.

Demonstrates:
  * one long-lived ``Application`` handle for the *logical* app,
  * a POM whose class attributes are lazy locators built at import time,
  * stopping Edge and starting a new process, then re-attaching the same handle
    -- the same POM objects resolve against the new process because app-scoped
    locators read the handle's current identity at resolution time,
  * eager attach validation and a graceful close (escalating to kill).

The page is a self-contained ``data:`` URL, so no network is needed.

Note: app-scoped locators use UIA's ``ProcessId`` property. Hardened/sandboxed
environments that hide process ids (e.g. Windows Sandbox) will not match; run
this on a regular Windows desktop.

Run with::

    uv run python examples/edge_application_pom.py
"""

import ctypes
import logging
import re
import tempfile

from edge import find_edge
from juia import Application, Contains, ControlType, Locator, Matches, Poll, TreeScope

logging.basicConfig(level=logging.DEBUG)
logging.getLogger("comtypes").setLevel(logging.WARNING)

#: Edge can be slow to publish its window and page content; poll generously.
WAIT = Poll(timeout=20.0)

_PAGE_TITLE = "juia-app-pom-example"
_PAGE = (
    "data:text/html,"
    f"<title>{_PAGE_TITLE}</title>"
    "<h1>Static POM over a restarted application</h1>"
    "<h2 id='status'>not clicked</h2>"
    "<button id='btn'>Click me</button>"
    "<input id='field' type='text' aria-label='demo-input' value='initial'>"
    "<script>"
    "document.getElementById('btn').addEventListener('click', function () {"
    "  var n = Number(this.dataset.n || '0') + 1;"
    "  this.dataset.n = String(n);"
    "  document.getElementById('status').textContent = 'clicked ' + n;"
    "});"
    "</script>"
)

#: Unscoped locator used only by the environment probe below.
_UNSCOPED_WINDOW = Locator.desktop().child(
    ControlType.WINDOW,
    scope=TreeScope.CHILDREN,
    name=Matches(rf"{re.escape(_PAGE_TITLE)}.*Edge"),
)

#: The single mutable piece: one handle for the logical Edge application.
#: Declaring it and the POM performs no COM work.
app = Application()


class EdgePom:
    """Static page object: built once, re-targeted by ``app.start``/``attach``.

    Every attribute is a ``Locator`` (a spec), never a live ``Element``. Each
    ``find()`` re-reads ``app``'s current process identity, so the same objects
    keep working after Edge is restarted into a new process.
    """

    window = app.window(name=Matches(rf"{re.escape(_PAGE_TITLE)}.*Edge"))
    document = window.child(ControlType.DOCUMENT)
    heading = document.child(
        ControlType.TEXT, name=Contains("Static POM over a restarted application")
    )
    button = document.child(ControlType.BUTTON, name="Click me")
    field = document.child(ControlType.EDIT, name="demo-input")
    clicked = document.child(ControlType.TEXT, name=Contains("clicked"))


def _uia_process_ids_visible() -> bool:
    """Probe Edge's window to detect environments that hide UIA process ids.

    Windows Sandbox reports ``ProcessId = 0`` for every element, which makes
    process-scoped locators match nothing. The Win32 window owner still reports
    the true pid, so comparing the two is a reliable probe.
    """
    window = _UNSCOPED_WINDOW.find(wait=WAIT)
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(
        ctypes.c_void_p(window.native_window_handle), ctypes.byref(pid)
    )
    return window.process_id == pid.value


def run_generation(executable: str, generation: int) -> bool:
    with tempfile.TemporaryDirectory(
        prefix="juia-edge-pom-", ignore_cleanup_errors=True
    ) as profile:
        # start() launches Edge and points the handle at the new process. The POM
        # was built against the (previously unattached) handle long before this.
        app.start(
            executable,
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--new-window",
            _PAGE,
        )
        print(f"\nGeneration {generation}: pid={app.process_id}")

        try:
            if not _uia_process_ids_visible():
                print("  skipped: this environment hides UIA process ids (Windows Sandbox).")
                return False
            print(f"  window:  {EdgePom.window.find(wait=WAIT).name!r}")
            # Chromium publishes the page's accessibility tree lazily.
            EdgePom.document.find(wait=WAIT)
            print(f"  heading: {EdgePom.heading.find().name!r}")

            EdgePom.field.find().value = f"generation {generation}"
            print(f"  field:   {EdgePom.field.find().value!r}")

            EdgePom.button.find().invoke()
            print(f"  status:  {EdgePom.clicked.find(wait=WAIT).name!r}")
        finally:
            # Ask the whole app to close; kill only if it does not exit.
            if app.is_running():
                app.close(timeout=20.0)
            if app.is_running():
                app.kill()

        print(f"  exited:  code={app.exit_code!r}, running={app.is_running()}")
    return True


def main() -> None:
    executable = find_edge()
    ran = [run_generation(executable, generation) for generation in (1, 2)]
    if all(ran):
        print("\nDone: the same POM drove two Edge process generations.\n")
    else:
        print("\nSkipped: this environment hides UIA process ids (Windows Sandbox).\n")


if __name__ == "__main__":
    main()

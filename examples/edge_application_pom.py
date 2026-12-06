"""A static Page Object Model over a restarted Edge application.

One long-lived ``Application`` handle represents the logical app. The POM's
class attributes are lazy locators that read the handle's current process
identity at resolution time, so the same objects keep working after a restart.

Run it with the project's environment::

    uv run python examples/edge_application_pom.py
"""

import ctypes
import re
import tempfile

from edge import data_page, find_edge
from juia import Application, Contains, ControlType, Locator, Matches, Poll, TreeScope

#: Edge can be slow to start; only the first lookup after each launch needs this.
WAIT = Poll(timeout=20.0)

_PAGE_TITLE = "juia-app-pom-example"
_PAGE = data_page(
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
    "</script>",
    title=_PAGE_TITLE,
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
    """Static page object: built once, re-targeted by ``app.start``/``attach``."""

    window = app.window(name=Matches(rf"{re.escape(_PAGE_TITLE)}.*Edge"))
    document = window.child(ControlType.DOCUMENT)
    heading = document.child(ControlType.TEXT, name=Contains("Static POM over"))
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

# TODO: please make the example for focused on what it is supposed to show, by moving or folding some of this into edge.py
def run_generation(executable: str, generation: int) -> bool:
    """Drive one Edge process and return ``False`` if the environment skips it."""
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
            # A covered Edge window is treated as hidden, hiding its web content
            # from UIA; keep the tree available regardless of window stacking.
            "--disable-features=CalculateNativeWinOcclusion",
            "--new-window",
            _PAGE,
        )
        assert app.is_running()

        try:
            if not _uia_process_ids_visible():
                return False

            window = EdgePom.window.find()
            assert window.process_id == app.process_id
            assert _PAGE_TITLE in window.name

            EdgePom.document.find()
            assert "Static POM over" in EdgePom.heading.find().name

            field = EdgePom.field.find()
            expected = f"generation {generation}"
            field.value = expected
            field.wait_until(lambda _: field.value == expected)

            EdgePom.button.find().invoke()
            assert EdgePom.clicked.find().name.startswith("clicked")
        finally:
            # Ask the whole app to close; kill only if it does not exit.
            if app.is_running():
                app.close(timeout=20.0)
            if app.is_running():
                app.kill()
            assert not app.is_running()
            assert app.exit_code is not None

    return True


def main() -> None:
    executable = find_edge()
    ran = [run_generation(executable, generation) for generation in (1, 2)]
    if all(ran):
        print("the same POM drove two Edge process generations")
    else:
        print("skipped: this environment hides UIA process ids (Windows Sandbox)")


if __name__ == "__main__":
    main()

"""Mutable handles to running application processes.

An :class:`Application` is a small scope handle for one application *instance*.
Locators built from it (via :meth:`Application.window`) read the handle's
current process id at resolution time -- never at build time -- so a single
handle, re-pointed with :meth:`Application.attach` after every (re)start, keeps
every stored locator (e.g. page-object-model attributes) aimed at the live
process without rebuilding anything. Resolution is also where the process id is
read for each poll iteration, so a ``find(wait=Poll(...))`` followed by a
restart-and-attach picks up the new process mid-wait.

Nothing here is global: automating two processes concurrently means two
``Application`` handles, each referenced explicitly by its own locators. A
handle can exist long before its process does (building it performs no COM
work), so POMs may be declared at import time.
"""

import threading
from typing import TYPE_CHECKING, Protocol

from juia.conditions import Criteria
from juia.controls.window import Window
from juia.enums import ControlType, TreeScope
from juia.exceptions import ApplicationNotAttachedError
from juia.locator import Locator, _ApplicationRoot

if TYPE_CHECKING:
    from juia.conditions import StringMatch


class _ProcessLike(Protocol):
    """Anything exposing a process id, e.g. :class:`subprocess.Popen`."""

    @property
    def pid(self) -> int: ...


class Application:
    """A mutable handle to one application process.

    Create it as early as you like (no COM work happens); call :meth:`attach`
    after every (re)start -- e.g. with the ``Popen`` you just started -- and
    build process-scoped locators with :meth:`window`::

        app = Application()

        class MainPage:
            ok = app.window(name="MyApp").child(ControlType.BUTTON, name="OK")

        app.attach(subprocess.Popen(["myapp.exe"]))  # once per (re)start
        MainPage.ok.find().invoke()                  # pid read here, fresh
    """

    def __init__(self, pid: int | None = None) -> None:
        self._pid = pid
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        pid = self._peek_pid()
        if pid is None:
            return f"{type(self).__name__}(unattached)"
        return f"{type(self).__name__}(pid={pid})"

    def attach(self, process: int | _ProcessLike) -> None:
        """Point this handle at an application process.

        ``process`` is a process id or anything with a ``pid`` attribute (a
        :class:`subprocess.Popen`, say). Call it again at any time -- typically
        right after each restart -- to re-target the handle, and therefore every
        locator built from it. Performs no COM work.

        Safe to call from any thread: the process id is guarded by a lock, and a
        re-attach during an in-progress ``Poll`` is picked up on the next
        iteration (intended).
        """
        new_pid = process if isinstance(process, int) else process.pid
        with self._lock:
            self._pid = new_pid

    @property
    def process_id(self) -> int:
        """The attached process id.

        Raises :class:`~juia.exceptions.ApplicationNotAttachedError` while the
        handle is unattached.
        """
        pid = self._peek_pid()
        if pid is None:
            raise ApplicationNotAttachedError(
                "Application is not attached to a process; call attach() first."
            )
        return pid

    def _peek_pid(self) -> int | None:
        """The current process id, or ``None`` while unattached (lock-guarded)."""
        with self._lock:
            return self._pid

    def window(
        self,
        *,
        name: StringMatch | None = None,
        automation_id: str | None = None,
        class_name: str | None = None,
        help_text: StringMatch | None = None,
        aria_role: str | None = None,
        is_enabled: bool | None = None,
        is_offscreen: bool | None = None,
        has_keyboard_focus: bool | None = None,
        native_window_handle: int | None = None,
        found_index: int | None = None,
    ) -> Locator[Window]:
        """A process-scoped locator for one of the application's top-level windows.

        The returned :class:`~juia.locator.Locator` searches the desktop's
        children for a ``ControlType.WINDOW`` element whose process id equals
        this handle's *current* id (read afresh at every resolution, so
        re-attaching re-targets it), ANDed with the given criteria. Match modes
        are as on :meth:`Locator.child <juia.locator.Locator.child>`;
        ``found_index`` selects the Nth match (0-indexed) after filtering.

        Resolving it while the handle is unattached raises
        :class:`~juia.exceptions.ApplicationNotAttachedError`.
        """
        criteria = Criteria(
            control_type=ControlType.WINDOW,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            help_text=help_text,
            aria_role=aria_role,
            is_enabled=is_enabled,
            is_offscreen=is_offscreen,
            has_keyboard_focus=has_keyboard_focus,
            native_window_handle=native_window_handle,
            found_index=found_index,
        )
        return Locator(
            None,
            Window,
            root=_ApplicationRoot(self),
            criteria=criteria,
            scope=TreeScope.CHILDREN,
        )

# TODO: please trim the entire docs in this file and focus on the essentials.
"""Mutable handles to running application processes.
An :class:`Application` is a small scope handle for one *logical* application --
which may be restarted into new processes and change its process id at any time.
Locators built from it (via :meth:`Application.window`) read the handle's
current process id at resolution time -- never at build time -- so a single
handle, re-pointed with :meth:`Application.attach` after every (re)start, keeps
every stored locator (e.g. page-object-model attributes) aimed at the live
process without rebuilding anything. Resolution is also where the process id is
read for each poll iteration, so a ``find(wait=Poll(...))`` followed by a
restart-and-attach picks up the new process mid-wait.

The same model governs the lifecycle helpers (:meth:`start`, :meth:`kill`,
:meth:`close`, :meth:`is_running`, :meth:`wait_for_exit`, :attr:`exit_code`): an
:class:`Application` represents the *logical application*, which may be restarted
into new processes and therefore change its process id. Every one of these reads
the handle's current identity (pid + creation time) at call time, so after a
restart-and-attach they act on the new process with nothing rebuilt; no process
handle is ever kept for the handle's lifetime. The creation time guards against
pid reuse: a recycled pid is treated as the old process being gone, never as the
new one. The single exception is the process most recently launched by
:meth:`start`, which is retained only for as long as it is still the current id
(needed to reap it and read its exit code reliably, and dropped on the next
:meth:`attach`).

Nothing here is global: automating two processes concurrently means two
``Application`` handles, each referenced explicitly by its own locators. A
handle can exist long before its process does (building it performs no COM
work), so POMs may be declared at import time.
"""

import logging
import os
import subprocess
import threading
from contextlib import suppress
from typing import TYPE_CHECKING, Any, Protocol, Self, cast

from juia import _process as _proc
from juia._com import win32 as _win32
from juia.conditions import Criteria
from juia.controls.window import Window
from juia.enums import ControlType, TreeScope
from juia.exceptions import (
    ApplicationNotAttachedError,
    ProcessNotFoundError,
    WaitTimeoutError,
)
from juia.locator import Locator, _ApplicationRoot

if TYPE_CHECKING:
    from collections.abc import Mapping

    from juia._process import ProcessIdentity
    from juia.conditions import StringMatch

# A launched process. The stdio type parameter is irrelevant here (we only use
# ``pid``/``poll``/``wait``/``kill``/``returncode``), so it stays unconstrained.
_LaunchedProcess = subprocess.Popen[Any]

_log = logging.getLogger(__name__)

#: How long :meth:`Application.close` waits for a graceful exit before escalating.
DEFAULT_CLOSE_TIMEOUT = 5.0

#: How long :meth:`Application.kill` waits for the terminated process to be reaped.
_KILL_WAIT = 5.0

# TODO: I think we must reduce this complexity.
#  it is okay to enforce that the old processes were closed.

# Processes launched by :meth:`Application.start` that were superseded (by a new
# start or an attach) while still running. Keeping a reference stops their
# Popen objects from emitting ``ResourceWarning`` when collected; the list is
# pruned to the still-running ones on every retirement.
_orphaned_processes: list[_LaunchedProcess] = []
_orphaned_lock = threading.Lock()


def _retire_process(popen: _LaunchedProcess | None) -> None:
    """Drop our reference to ``popen``, keeping it alive only if still running."""
    if popen is None:
        return
    with _orphaned_lock:
        _orphaned_processes[:] = [orphan for orphan in _orphaned_processes if orphan.poll() is None]
        if popen.poll() is None:
            _orphaned_processes.append(popen)


class _ProcessLike(Protocol):
    """Anything exposing a process id, e.g. :class:`subprocess.Popen`."""

    @property
    def pid(self) -> int: ...


class Application:
    """A mutable handle to one logical application.

    The handle represents the application, not one of its processes: it may be
    restarted into new processes at any time, and every operation reads the
    handle's current process id afresh.

    # TODO I don't like this. I think it should be validated immediately on attach(). But not the constructor. Why should it even be possible to pass the pid here?
    Create it as early as you like (no COM work happens); passing ``pid``
    validates that process immediately. Call :meth:`attach` after every
    (re)start -- e.g. with the ``Popen`` you just started -- and build
    process-scoped locators with :meth:`window`::

        app = Application()

        class MainPage:
            ok = app.window(name="MyApp").child(ControlType.BUTTON, name="OK")

        app.attach(subprocess.Popen(["myapp.exe"]))  # once per (re)start
        MainPage.ok.find().invoke()                  # pid read here, fresh

    Or let the handle launch the process itself::

        app = Application().start("myapp.exe")
        app.window(name="MyApp").find()
        app.close()  # graceful, escalating to kill() if it hangs
    """

    def __init__(self, pid: int | None = None) -> None:
        self._identity: ProcessIdentity | None = None if pid is None else _proc.capture(pid)
        self._launched: _LaunchedProcess | None = None
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        identity = self._peek_identity()
        if identity is None:
            return f"{type(self).__name__}(unattached)"
        return f"{type(self).__name__}(pid={identity.pid})"

    # -- Attachment ----------------------------------------------------------

    def attach(
        self,
        process: int | _ProcessLike | str | os.PathLike[str],
        *,
        index: int = 0,
    ) -> None:
        """Point this handle at an application process.

        ``process`` may be:

        * a process id;
        * anything with a ``pid`` attribute (a :class:`subprocess.Popen`, say);
        * an executable path or image name, in which case a running process is
          looked up (full-path match when a directory is given, image-name match
          otherwise) and ``index`` selects among duplicates.

        The process must be running: a pid that no longer exists raises
        :class:`~juia.exceptions.ProcessNotFoundError` instead of leaving the
        handle aimed at a dead pid. Its creation time is captured so later pid
        reuse is detected. Call it again at any time -- typically
        right after each restart -- to re-target the handle, and therefore every
        locator built from it. Performs no COM work.

        Safe to call from any thread: the process identity is guarded by a lock,
        and a re-attach during an in-progress ``Poll`` is picked up on the next
        iteration (intended).
        """
        identity = self._resolve_identity(process, index)
        with self._lock:
            _retire_process(self._launched)
            self._launched = None
            self._identity = identity

    def start(
        self,
        executable: str | os.PathLike[str],
        *arguments: str,
        # TODO: why are cwd and env not just part of the popen kwargs?
        cwd: str | os.PathLike[str] | None = None,
        env: Mapping[str, str] | None = None,
        **popen_kwargs: object,
    ) -> Self:
        """Launch ``executable`` and attach this handle to the new process.

        ``arguments`` are passed as separate ``argv`` entries (no shell), and any
        extra keyword arguments are forwarded to :class:`subprocess.Popen`.
        Returns ``self`` so the handle can be built and used in one expression::

            app = Application().start("myapp.exe", "--flag")
        """
        command = [os.fspath(executable), *arguments]
        _log.debug("Starting %s", command)
        # TODO: are you sure it is a good idea to ty ignore here?
        popen = subprocess.Popen(command, cwd=cwd, env=env, **popen_kwargs)  # ty: ignore[no-matching-overload]
        identity = _proc.identity_after_start(popen.pid)
        with self._lock:
            _retire_process(self._launched)
            self._launched = popen
            self._identity = identity
        return self

    # -- State ---------------------------------------------------------------

    @property
    def process_id(self) -> int:
        """The attached process id.

        Raises :class:`~juia.exceptions.ApplicationNotAttachedError` while the
        handle is unattached.
        """
        return self._require_identity().pid

    def is_running(self) -> bool:
        """Return ``True`` while the attached process is running.

        Returns ``False`` while unattached (so it is safe to call before the
        first :meth:`attach`), and reads the handle's current process identity,
        so it tracks a restart automatically. A pid that has been reused by a
        different process counts as not running.
        """
        identity = self._peek_identity()
        if identity is None:
            return False
        launched = self._current_launched()
        if launched is not None:
            return launched.poll() is None
        return _proc.is_running(identity)

    @property
    def exit_code(self) -> int | None:
        """The attached process's exit code, or ``None`` while it is running.

        ``None`` also covers an unattached handle and a process whose code is no
        longer retrievable (it fully exited and Windows deleted it). For a
        process launched by :meth:`start` the code is always accurate.
        """
        identity = self._peek_identity()
        if identity is None:
            return None
        launched = self._current_launched()
        if launched is not None:
            launched.poll()
            return launched.returncode
        return _proc.exit_code(identity)

    def wait_for_exit(self, *, timeout: float | None = None) -> int | None:
        """Wait for the attached process to exit and return its exit code.

        ``timeout`` is in seconds (``None`` waits indefinitely). Raises
        :class:`~juia.exceptions.WaitTimeoutError` if the process is still
        running when the timeout elapses, and
        :class:`~juia.exceptions.ApplicationNotAttachedError` while unattached.
        The returned code is ``None`` only when the process exited but its code
        could no longer be read (see :attr:`exit_code`).
        """
        identity = self._require_identity()
        launched = self._current_launched()
        if launched is not None:
            try:
                return launched.wait(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                raise WaitTimeoutError(
                    f"process_id={identity.pid} did not exit within {timeout} seconds."
                ) from exc
        timeout_ms = None if timeout is None else int(timeout * 1000)
        code = _proc.wait(identity, timeout_ms)
        if code is not None:
            return code
        if not _proc.is_running(identity):
            return _proc.exit_code(identity)  # exited, but the code may be unavailable
        raise WaitTimeoutError(f"process_id={identity.pid} did not exit within {timeout} seconds.")

    # -- Shutdown ------------------------------------------------------------

    def kill(self) -> None:
        """Terminate the attached process forcefully (no graceful close).

        A no-op if the process has already exited or its pid has been reused by
        a different process. For a graceful shutdown (the application gets to run
        its own handlers and save prompts) use :meth:`close` instead.
        """
        identity = self._require_identity()
        launched = self._current_launched()
        _log.debug("Killing process_id=%d", identity.pid)
        if launched is not None:
            if launched.poll() is None:
                launched.kill()
                self._reap(launched)
            return
        if not _proc.is_running(identity):
            return
        if not _proc.kill(identity):
            _log.warning("Could not terminate process_id=%d", identity.pid)
            return
        _proc.wait(identity, int(_KILL_WAIT * 1000))

    def close(
        self,
        *,
        timeout: float = DEFAULT_CLOSE_TIMEOUT,
        kill_if_close_fails: bool = True,
    ) -> bool:
        """Ask the application to close gracefully, escalating to :meth:`kill`.

        Posts ``WM_CLOSE`` to all of the application's visible top-level windows
        (equivalent to clicking the X or pressing Alt+F4), giving the app a chance
        to run its shutdown handlers and save prompts, then waits up to ``timeout``
        seconds.
        If it has not exited and ``kill_if_close_fails`` is set, the process is
        terminated.

        Returns ``True`` if the application exited within the timeout, ``False``
        otherwise (including when it had to be killed).
        """
        identity = self._require_identity()
        _log.debug("Closing process_id=%d", identity.pid)
        for hwnd in _win32.top_level_window_handles(identity.pid):
            _win32.post_close(hwnd)
        if self._wait_bounded(timeout):
            return True
        if not kill_if_close_fails:
            return False
        self.kill()
        return False

    # -- Window scoping ------------------------------------------------------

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

    # -- Internals -----------------------------------------------------------

    def _peek_identity(self) -> ProcessIdentity | None:
        """The current process identity, or ``None`` while unattached (lock-guarded)."""
        with self._lock:
            return self._identity

    def _peek_pid(self) -> int | None:
        """The current process id, or ``None`` while unattached (lock-guarded)."""
        identity = self._peek_identity()
        return None if identity is None else identity.pid

    def _require_identity(self) -> ProcessIdentity:
        identity = self._peek_identity()
        if identity is None:
            raise ApplicationNotAttachedError(
                "Application is not attached to a process; call attach() or start() first."
            )
        return identity

    def _live_pid(self) -> int | None:
        """The current pid if that process is still alive, else ``None``.

        Raises :class:`ApplicationNotAttachedError` while unattached. Used by
        app-scoped locators so a reused pid cannot match an unrelated process.
        """
        identity = self._require_identity()
        if not _proc.is_running(identity):
            return None
        return identity.pid

    def _current_launched(self) -> _LaunchedProcess | None:
        """The process launched by :meth:`start`, if it is still the current one."""
        with self._lock:
            launched = self._launched
            identity = self._identity
        if launched is not None and identity is not None and launched.pid == identity.pid:
            return launched
        return None

    def _wait_bounded(self, timeout: float) -> bool:
        """Return ``True`` if the current process exits within ``timeout`` seconds."""
        launched = self._current_launched()
        if launched is not None:
            try:
                launched.wait(timeout=timeout)
                return True
            except subprocess.TimeoutExpired:
                return False
        identity = self._require_identity()
        code = _proc.wait(identity, int(timeout * 1000))
        if code is not None:
            return True
        return not _proc.is_running(identity)

    @staticmethod
    def _reap(popen: _LaunchedProcess) -> None:
        """Wait briefly for a just-terminated process so its code is reaped."""
        with suppress(subprocess.TimeoutExpired):
            popen.wait(timeout=_KILL_WAIT)

    @staticmethod
    def _resolve_identity(
        process: int | _ProcessLike | str | os.PathLike[str], index: int
    ) -> ProcessIdentity:
        if isinstance(process, int):
            return _proc.capture(process)
        if isinstance(process, (str, os.PathLike)):
            return _proc.capture(
                Application._pid_for_image(process, index)
            )
        return _proc.capture(process.pid)

    @staticmethod
    def _pid_for_image(executable: str | os.PathLike[str], index: int) -> int:
        matches = _proc.find_processes_by_image(executable)
        if index < 0 or index >= len(matches):
            raise ProcessNotFoundError(
                f"No running process matched {executable!r} (found {len(matches)})."
            )
        return matches[index].pid

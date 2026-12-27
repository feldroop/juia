"""Mutable handles to one logical application.

An :class:`Application` tracks the application, not one process lifetime.
Locators and lifecycle calls read its current ``(pid, create_time)`` at call
time, so re-attaching after a restart re-targets every stored locator without
rebuilding it. The creation time guards against pid reuse. No COM work happens
until a locator resolves, so handles and POMs may be declared at import time.
"""

import logging
import os
import subprocess
import threading
from contextlib import suppress
from typing import TYPE_CHECKING, Any, Protocol, Self, cast

from juia import _observe, config
from juia import _process as _proc
from juia._com import win32 as _win32
from juia.conditions import Criteria
from juia.controls.window import Window
from juia.enums import ControlType, TreeScope
from juia.exceptions import (
    ApplicationNotAttachedError,
    ApplicationStartError,
    ApplicationStillRunningError,
    ProcessAccessDeniedError,
    ProcessNotFoundError,
    WaitTimeoutError,
)
from juia.locator import Locator, _ApplicationRoot

if TYPE_CHECKING:
    from juia._process import ProcessIdentity
    from juia.conditions import StringMatch

_LaunchedProcess = subprocess.Popen[Any]

_log = logging.getLogger(__name__)

#: How long :meth:`Application.close` waits for a graceful exit before escalating.
DEFAULT_CLOSE_TIMEOUT = 5.0

#: How long :meth:`Application.kill` waits for the terminated process to be reaped.
_KILL_WAIT = 5.0


class _ProcessLike(Protocol):
    """Anything exposing a process id, e.g. :class:`subprocess.Popen`."""

    @property
    def pid(self) -> int: ...


class Application:
    """A mutable handle to one logical application.

    Attach it after every start/restart and build process-scoped locators with
    :meth:`window`::

        app = Application()
        class MainPage:
            ok = app.window(name="MyApp").child(ControlType.BUTTON, name="OK")

        app.attach(subprocess.Popen(["myapp.exe"]))
        MainPage.ok.find().invoke()  # current pid read here
    """

    def __init__(self) -> None:
        self._identity: ProcessIdentity | None = None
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
        """Attach to a running process (pid, ``.pid`` object, or image path/name).

        Preconditions: the process must be running, and any child launched by
        :meth:`start` must have exited. Raises
        :class:`~juia.exceptions.ProcessNotFoundError` or
        :class:`~juia.exceptions.ApplicationStillRunningError` accordingly.
        Re-targets every locator built from this handle; performs no COM work.
        """
        identity = self._resolve_identity(process, index)
        with self._lock:
            self._ensure_launched_closed()
            self._identity = identity

    def start(
        self, executable: str | os.PathLike[str], *arguments: str, **popen_kwargs: object
    ) -> Self:
        """Launch ``executable`` and attach this handle. Returns ``self``.

        Precondition: the previous launched child (if any) must have exited.
        ``arguments`` become separate argv entries; ``popen_kwargs`` are passed
        to :class:`subprocess.Popen` (e.g. ``cwd=``, ``env=``). Retains the
        child so its exit code stays reliable.
        """
        command = [os.fspath(executable), *arguments]
        _log.debug("Starting %s", command)
        with self._lock:
            self._ensure_launched_closed()
            # Popen's overload set cannot be expressed as one kwargs type.
            try:
                popen = subprocess.Popen(command, **cast("dict[str, Any]", popen_kwargs))
            except OSError as exc:
                raise ApplicationStartError(
                    f"Failed to start {os.fspath(executable)!r}: {exc}"
                ) from exc
            self._launched = popen
            self._identity = _proc.identity_after_start(popen.pid)
        _observe.pause(config.delays.app_start)
        return self

    # -- State ---------------------------------------------------------------

    @property
    def process_id(self) -> int:
        """The attached pid; raises :class:`ApplicationNotAttachedError` if unattached."""
        return self._require_identity().pid

    def is_running(self) -> bool:
        """Whether the attached process still exists (``False`` if unattached/reused).

        Polls a launched child, reaping it if it has exited.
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
        """The exit code, or ``None`` while running, unattached, or unavailable.

        Polls a launched child first, reaping it if it has exited.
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
        """Block until the process exits (or ``timeout``) and return its exit code.

        Reaps a launched child. Raises :class:`~juia.exceptions.WaitTimeoutError`
        on timeout and :class:`~juia.exceptions.ApplicationNotAttachedError` while
        unattached.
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
        """Terminate forcefully (no graceful close), then wait briefly to reap.

        No-op if the process is already gone or its pid was reused.
        """
        self._kill_now()

    def _kill_now(self) -> None:
        identity = self._require_identity()
        launched = self._current_launched()
        _log.debug("Killing process_id=%d", identity.pid)
        if launched is not None:
            if launched.poll() is None:
                try:
                    launched.kill()
                except ProcessLookupError:
                    return  # exited between poll() and kill()
                except OSError as exc:
                    raise ProcessAccessDeniedError(
                        f"Could not terminate process_id={identity.pid}: {exc}"
                    ) from exc
                self._reap(launched)
            return
        if not _proc.is_running(identity):
            return
        if not _proc.kill(identity):
            if _proc.is_running(identity):
                raise ProcessAccessDeniedError(
                    f"Could not terminate process_id={identity.pid} "
                    "(access denied or protected process)."
                )
            return
        _proc.wait(identity, int(_KILL_WAIT * 1000))

    def close(
        self,
        *,
        timeout: float = DEFAULT_CLOSE_TIMEOUT,
        kill_if_close_fails: bool = True,
    ) -> bool:
        """Ask the app to close by posting ``WM_CLOSE`` to all visible top-level windows.

        Waits up to ``timeout``, then escalates to :meth:`kill` when
        ``kill_if_close_fails``. Returns ``True`` if it exited within the timeout.
        """
        return self._close_now(timeout=timeout, kill_if_close_fails=kill_if_close_fails)

    def _close_now(self, *, timeout: float, kill_if_close_fails: bool) -> bool:
        identity = self._require_identity()
        _log.debug("Closing process_id=%d", identity.pid)
        for hwnd in _win32.top_level_window_handles(identity.pid):
            if not _win32.post_close(hwnd):
                _log.warning(
                    "Could not post WM_CLOSE to hwnd=0x%X for process_id=%d",
                    hwnd,
                    identity.pid,
                )
        if self._wait_bounded(timeout):
            return True
        if not kill_if_close_fails:
            return False
        self._kill_now()
        return False

    # -- Window scoping ------------------------------------------------------

    def window(
        self,
        *,
        name: StringMatch | None = None,
        automation_id: StringMatch | None = None,
        class_name: StringMatch | None = None,
        is_enabled: bool | None = None,
        is_offscreen: bool | None = None,
        native_window_handle: int | None = None,
        found_index: int | None = None,
    ) -> Locator[Window]:
        """A locator for one of the app's top-level windows.

        Accepts the window-relevant criteria: string properties take
        :data:`~juia.conditions.StringMatch`, booleans and the HWND are exact.
        Performs no COM work until resolved. The current pid is ANDed into the
        criteria at every resolution, so re-attaching re-targets it; resolving
        while unattached raises
        :class:`~juia.exceptions.ApplicationNotAttachedError`.
        """
        criteria = Criteria(
            control_type=ControlType.WINDOW,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            is_enabled=is_enabled,
            is_offscreen=is_offscreen,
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
        launched = self._current_launched()
        if launched is not None:
            # The retained Popen is authoritative for a process we launched; a
            # dead child must not let a recycled pid match an unrelated process.
            return identity.pid if launched.poll() is None else None
        if not _proc.is_running(identity):
            return None
        return identity.pid

    def _ensure_launched_closed(self) -> None:
        """Drop the launched child, requiring it to have exited. Call under the lock."""
        if self._launched is None:
            return
        self._launched.poll()
        if self._launched.returncode is None:
            raise ApplicationStillRunningError(
                f"process_id={self._launched.pid} is still running; "
                "call close() or kill() before re-attaching."
            )
        self._launched = None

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
            return _proc.capture(Application._pid_for_image(process, index))
        return _proc.capture(process.pid)

    @staticmethod
    def _pid_for_image(executable: str | os.PathLike[str], index: int) -> int:
        matches = _proc.find_processes_by_image(executable)
        if index < 0 or index >= len(matches):
            raise ProcessNotFoundError(
                f"No running process matched {executable!r} (found {len(matches)})."
            )
        return matches[index].pid

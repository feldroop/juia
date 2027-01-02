"""Mutable handles to one logical application.

An `Application` tracks the application, not one process lifetime. Locators and
lifecycle calls use its current process at call time, so attaching again after
a restart re-targets every stored locator without rebuilding it. No UI lookup
happens until a locator resolves, so handles and page objects may be declared
at import time.

See `docs/decisions/process-identity.md` for implementation notes.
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
from juia.conditions import _Criteria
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

#: How long `Application.close` waits for a graceful exit before escalating.
_DEFAULT_CLOSE_TIMEOUT = 5.0

#: How long `Application.kill` waits for the terminated process to be reaped.
_KILL_WAIT = 5.0


class _ProcessLike(Protocol):
    """Anything exposing a process id, e.g. `subprocess.Popen`."""

    @property
    def pid(self) -> int: ...


class Application:
    """A mutable handle to one logical application.

    Attach it after every start or restart and build process-scoped locators
    with `window`:

    ```
    app = Application()
    class MainPage:
        ok = app.window(name="MyApp").child(ControlType.BUTTON, name="OK")

    app.attach(subprocess.Popen(["myapp.exe"]))
    MainPage.ok.find().invoke()  # current process read here
    ```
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
        """Attach to a running process.

        `process` may be a pid, an object with a `pid` attribute (such as
        `subprocess.Popen`), or an image path or name. For an image, `index`
        selects among matches ordered by pid.

        Preconditions: the process must be running, and any process launched by
        `start` must have exited. Raises
        `juia.exceptions.ProcessNotFoundError` if no matching process is
        running, or `juia.exceptions.ApplicationStillRunningError` if a launched
        process is still running. Re-targets every locator built from this
        handle without performing UI lookups.
        """
        identity = self._resolve_identity(process, index)
        with self._lock:
            self._ensure_launched_closed()
            self._identity = identity

    def start(
        self, executable: str | os.PathLike[str], *arguments: str, **popen_kwargs: object
    ) -> Self:
        """Launch `executable` and attach this handle to it, returning `self`.

        `arguments` are passed as separate command-line arguments and
        `popen_kwargs` are forwarded to `subprocess.Popen` (for example `cwd=`
        or `env=`). Raises `juia.exceptions.ApplicationStillRunningError` if the
        previously launched process is still running, and
        `juia.exceptions.ApplicationStartError` if the process cannot be
        started.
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
        """The attached process id.

        Raises `juia.exceptions.ApplicationNotAttachedError` if unattached.
        """
        return self._require_identity().pid

    def is_running(self) -> bool:
        """Return whether the attached process is still running.

        Returns `False` if unattached, if the process has exited, or if its
        process id has been reused by a different process.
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
        """The exit code of the attached process, or `None` while running.

        Also returns `None` when unattached or when the exit code is no longer
        available, such as for an attached process that has already exited.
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
        """Block until the process exits and return its exit code.

        The returned code is `None` if it is unavailable. `timeout` is in
        seconds; `None` waits without a limit. Raises
        `juia.exceptions.WaitTimeoutError` if the process is still running when
        the timeout elapses, and
        `juia.exceptions.ApplicationNotAttachedError` while unattached.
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
        """Terminate the process forcefully and wait briefly for it to exit.

        Does nothing if the process has already exited or its process id has
        been reused. Raises `juia.exceptions.ApplicationNotAttachedError` while
        unattached and `juia.exceptions.ProcessAccessDeniedError` if the process
        cannot be terminated.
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
        timeout: float = _DEFAULT_CLOSE_TIMEOUT,
        kill_if_close_fails: bool = True,
    ) -> bool:
        """Ask the application to close via its visible top-level windows.

        Waits up to `timeout` seconds for it to exit. If it does not exit in
        time and `kill_if_close_fails` is true, terminates it forcefully.
        Returns `True` only if the application exited within the timeout.
        Raises `juia.exceptions.ApplicationNotAttachedError` if unattached.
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
        """A locator for one of the application's top-level windows.

        String criteria accept `juia.conditions.StringMatch`; boolean criteria
        and `native_window_handle` match exactly. `found_index` selects among
        matches.

        Building the locator performs no UI lookup. At every resolution, only
        windows of the application's current process match, so attaching again
        re-targets the locator. Resolving while unattached raises
        `juia.exceptions.ApplicationNotAttachedError`.
        """
        criteria = _Criteria(
            control_type=ControlType.WINDOW,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            is_enabled=is_enabled,
            is_offscreen=is_offscreen,
            native_window_handle=native_window_handle,
            found_index=found_index,
        )
        return Locator._create(
            None,
            Window,
            root=_ApplicationRoot(self),
            criteria=criteria,
            scope=TreeScope.CHILDREN,
        )

    # -- Internals -----------------------------------------------------------

    def _peek_identity(self) -> ProcessIdentity | None:
        """The current process identity, or `None` while unattached (lock-guarded)."""
        with self._lock:
            return self._identity

    def _peek_pid(self) -> int | None:
        """The current process id, or `None` while unattached (lock-guarded)."""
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
        """The current pid if that process is still alive, else `None`.

        Raises `ApplicationNotAttachedError` while unattached. Used by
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
        """The process launched by `start`, if it is still the current one."""
        with self._lock:
            launched = self._launched
            identity = self._identity
        if launched is not None and identity is not None and launched.pid == identity.pid:
            return launched
        return None

    def _wait_bounded(self, timeout: float) -> bool:
        """Return `True` if the current process exits within `timeout` seconds."""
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

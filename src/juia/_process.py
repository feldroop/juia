"""Process inspection and control, backed by ``psutil``.

This is the single place that talks to the operating system about processes. It
exists so :class:`juia.application.Application` can act on *any* running process
(one it launched or one it attached to) uniformly by process id -- never by a
cached handle, since an :class:`Application` tracks the logical application,
whose process id may change across restarts.

A bare process id is not a stable identity: Windows recycles pids. Every
operation therefore takes a :class:`ProcessIdentity` -- a ``(pid, create_time)``
pair captured while the process was known to be running -- and refuses to touch a
pid that has since been reused by a different process.
"""

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import psutil

from juia.exceptions import ProcessNotFoundError

if TYPE_CHECKING:
    import os

# ``psutil.process_iter()`` maintains a module-level process cache and is not
# thread-safe; serialise the snapshot, then inspect the processes outside the lock.
_PROCESS_ITER_LOCK = threading.Lock()


@dataclass(frozen=True, slots=True)
class ProcessIdentity:
    """One process generation: its id plus its creation time.

    ``create_time`` is ``None`` only when the OS denies access to it; in that
    case identity checks degrade to a best-effort pid liveness check.
    """

    pid: int
    create_time: float | None = None


@dataclass(frozen=True, slots=True)
class ProcessInfo:
    """One running process: its id and full image path."""

    pid: int
    executable_path: str


def capture(pid: int) -> ProcessIdentity:
    """Snapshot and validate ``pid``, raising if it is not a running process.

    This is the eager-attach primitive: callers get either a stable identity or
    :class:`~juia.exceptions.ProcessNotFoundError`, never a handle to a process
    that is already gone.
    """
    if pid <= 0:
        raise ProcessNotFoundError(f"Invalid process id {pid}.")
    try:
        process = psutil.Process(pid)
    except psutil.NoSuchProcess as exc:
        raise ProcessNotFoundError(f"No running process with pid {pid}.") from exc

    identity = ProcessIdentity(pid, _create_time(process))
    if not is_running(identity):
        raise ProcessNotFoundError(f"Process {pid} is no longer running.")
    return identity


def identity_after_start(pid: int) -> ProcessIdentity:
    """Best-effort identity for a process we just launched.

    A just-launched child may exit immediately. ``start()`` must not fail in
    that case: the retained ``Popen`` remains the authoritative source for its
    exit code.
    """
    try:
        return capture(pid)
    except ProcessNotFoundError:
        return ProcessIdentity(pid)


def is_running(identity: ProcessIdentity) -> bool:
    """Return ``True`` while ``identity`` still refers to the same process."""
    try:
        process = psutil.Process(identity.pid)
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        # Access denied means the pid still exists but cannot be inspected.
        # Treat it as running (best effort); identity remains unknown.
        return True
    return _same_process(process, identity)


def exit_code(identity: ProcessIdentity) -> int | None:
    """Return the exit code of ``identity``, or ``None`` while running/unavailable.

    Best-effort: once a process has fully exited and no handle to it remains,
    Windows deletes it and its exit code is no longer retrievable.
    """
    try:
        process = psutil.Process(identity.pid)
    except psutil.NoSuchProcess, psutil.AccessDenied:
        return None
    if not _same_process(process, identity):
        return None
    try:
        return process.wait(timeout=0)
    except psutil.TimeoutExpired, psutil.NoSuchProcess, psutil.AccessDenied:
        return None


def wait(identity: ProcessIdentity, timeout_ms: int | None) -> int | None:
    """Block until ``identity`` exits (or ``timeout_ms`` elapses).

    Returns the exit code when the process exited, ``None`` when the timeout
    elapsed, the process was already unavailable, or the pid was reused.
    """
    try:
        process = psutil.Process(identity.pid)
    except psutil.NoSuchProcess, psutil.AccessDenied:
        return None
    if not _same_process(process, identity):
        return None
    timeout = None if timeout_ms is None else timeout_ms / 1000
    try:
        return process.wait(timeout=timeout)
    except psutil.TimeoutExpired, psutil.NoSuchProcess, psutil.AccessDenied:
        return None


def kill(identity: ProcessIdentity) -> bool:
    """Forcefully terminate ``identity``; ``False`` if it is gone or inaccessible."""
    try:
        process = psutil.Process(identity.pid)
    except psutil.NoSuchProcess, psutil.AccessDenied:
        return False
    if not _same_process(process, identity):
        return False
    try:
        process.kill()
    except psutil.NoSuchProcess, psutil.AccessDenied:
        return False
    return True


def find_processes_by_image(executable: str | os.PathLike[str]) -> list[ProcessInfo]:
    """Return running processes matching ``executable``.

    If ``executable`` includes a directory, the full image path must match
    (case-insensitively); a bare file name matches on the image name alone. This
    mirrors FlaUI's attach-by-name while still allowing exact path targeting.
    """
    requested = Path(executable)
    name = requested.name.casefold()
    # TODO: why do we do this has_directory/target stuff?
    has_directory = requested.parent != Path()
    target = str(requested.resolve()).casefold() if has_directory else None

    with _PROCESS_ITER_LOCK:
        processes = list(psutil.process_iter())
    matches: list[ProcessInfo] = []
    for process in processes:
        try:
            image_name = process.name()
            image_path = process.exe()
        except psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess:
            continue
        if image_name.casefold() != name:
            continue
        if target is not None:
            try:
                resolved = str(Path(image_path).resolve()).casefold()
            except OSError, ValueError:
                continue
            if resolved != target:
                continue
        matches.append(ProcessInfo(process.pid, image_path))
    matches.sort(key=lambda info: info.pid)
    return matches


def _create_time(process: psutil.Process) -> float | None:
    try:
        return process.create_time()
    except psutil.AccessDenied, psutil.ZombieProcess, psutil.NoSuchProcess:
        return None


# TODO: this should be renamed or also check the pid
def _same_process(process: psutil.Process, identity: ProcessIdentity) -> bool:
    """Whether ``process`` is the generation recorded in ``identity``."""
    if identity.create_time is None:
        return True
    try:
        current = process.create_time()
    except psutil.AccessDenied, psutil.ZombieProcess:
        return True
    except psutil.NoSuchProcess:
        return False
    if not current:
        return True
    return current == identity.create_time

"""Unit tests for the process-wide DPI awareness setup."""

import logging
import subprocess
import sys

import pytest

from juia._com import dpi


def _fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow ``enable_process_dpi_awareness`` to run again in this process."""
    monkeypatch.setattr(dpi, "_enabled", False)


def _install_fakes(
    monkeypatch: pytest.MonkeyPatch,
    *,
    context: bool,
    shcore: bool,
    legacy: bool,
    awareness: int,
) -> list[str]:
    """Replace the DPI API calls with recording fakes and return the call log."""
    calls: list[str] = []

    def set_context(_context: object) -> bool:
        calls.append("context")
        return context

    def set_shcore(_awareness: int) -> int:
        calls.append("shcore")
        return 0 if shcore else 1

    def set_legacy() -> bool:
        calls.append("legacy")
        return legacy

    monkeypatch.setattr(dpi, "_SetProcessDpiAwarenessContext", set_context)
    monkeypatch.setattr(dpi, "_SetProcessDpiAwareness", set_shcore)
    monkeypatch.setattr(dpi, "_SetProcessDPIAware", set_legacy)
    monkeypatch.setattr(dpi, "_current_awareness", lambda: awareness)
    return calls


def test_enable_uses_per_monitor_v2_first(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _fresh(monkeypatch)
    calls = _install_fakes(
        monkeypatch,
        context=True,
        shcore=True,
        legacy=True,
        awareness=dpi.DPI_AWARENESS_PER_MONITOR_AWARE,
    )

    with caplog.at_level(logging.WARNING, logger=dpi.__name__):
        dpi.enable_process_dpi_awareness()

    assert calls == ["context"]
    assert not caplog.records


def test_falls_back_to_shcore(monkeypatch: pytest.MonkeyPatch) -> None:
    _fresh(monkeypatch)
    calls = _install_fakes(
        monkeypatch,
        context=False,
        shcore=True,
        legacy=True,
        awareness=dpi.DPI_AWARENESS_PER_MONITOR_AWARE,
    )

    dpi.enable_process_dpi_awareness()

    assert calls == ["context", "shcore"]


def test_falls_back_to_legacy(monkeypatch: pytest.MonkeyPatch) -> None:
    _fresh(monkeypatch)
    calls = _install_fakes(
        monkeypatch,
        context=False,
        shcore=False,
        legacy=True,
        awareness=dpi.DPI_AWARENESS_PER_MONITOR_AWARE,
    )

    dpi.enable_process_dpi_awareness()

    assert calls == ["context", "shcore", "legacy"]


def test_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    _fresh(monkeypatch)
    calls = _install_fakes(
        monkeypatch,
        context=True,
        shcore=True,
        legacy=True,
        awareness=dpi.DPI_AWARENESS_PER_MONITOR_AWARE,
    )

    dpi.enable_process_dpi_awareness()
    dpi.enable_process_dpi_awareness()

    assert calls == ["context"]


@pytest.mark.parametrize(
    "awareness",
    [dpi.DPI_AWARENESS_UNAWARE, dpi.DPI_AWARENESS_SYSTEM_AWARE],
)
def test_warns_when_process_is_not_per_monitor(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    awareness: int,
) -> None:
    _fresh(monkeypatch)
    _install_fakes(
        monkeypatch,
        context=False,
        shcore=False,
        legacy=False,
        awareness=awareness,
    )

    with caplog.at_level(logging.WARNING, logger=dpi.__name__):
        dpi.enable_process_dpi_awareness()

    assert "Could not enable per-monitor DPI awareness" in caplog.text
    assert any(record.levelno == logging.WARNING for record in caplog.records)


def test_no_warning_when_already_per_monitor(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _fresh(monkeypatch)
    _install_fakes(
        monkeypatch,
        context=False,
        shcore=False,
        legacy=False,
        awareness=dpi.DPI_AWARENESS_PER_MONITOR_AWARE,
    )

    with caplog.at_level(logging.WARNING, logger=dpi.__name__):
        dpi.enable_process_dpi_awareness()

    assert not caplog.records


def test_import_enables_process_dpi_awareness() -> None:
    """Importing juia in a fresh interpreter leaves the process per-monitor aware."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import juia; from juia._com import dpi; print(dpi._current_awareness())",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )

    assert result.stdout.strip() == str(dpi.DPI_AWARENESS_PER_MONITOR_AWARE)

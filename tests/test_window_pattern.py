"""Unit tests for WindowPattern and Window.close."""

from juia.controls.window import Window
from juia.patterns.window import WindowPattern


class FakeNativePattern:
    def __init__(self) -> None:
        self.close_calls = 0

    def Close(self) -> None:  # noqa: N802 - mirrors COM method name
        self.close_calls += 1


class FakeWindowPattern:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakePatterns:
    def __init__(self) -> None:
        self.window = FakeWindowPattern()


def test_window_pattern_close_calls_native_close() -> None:
    native = FakeNativePattern()
    pattern = WindowPattern._from_native(native, object())  # ty: ignore[invalid-argument-type] - fake native element
    pattern.close()
    assert native.close_calls == 1


def test_window_close_delegates_to_window_pattern() -> None:
    window = Window._from_native(object(), {"fake": True})  # ty: ignore[invalid-argument-type] - fake native element
    patterns = FakePatterns()
    window._patterns = patterns  # ty: ignore[invalid-assignment] - partial Patterns test double
    window.close()
    assert patterns.window.closed

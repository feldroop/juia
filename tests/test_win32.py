"""Unit tests for the public native-Win32 window escape hatch."""

from dataclasses import dataclass, field

import pytest

from juia import (
    Contains,
    MouseButton,
    NativeWindowError,
    NativeWindowNotAvailableError,
    NativeWindowTimeoutError,
    mouse,
    win32,
)
from juia._com import win32 as low_level
from juia.geometry import Point, Rectangle
from juia.win32 import NativeWindow


@dataclass
class WindowInfo:
    text: str = "control text"
    caption: str = "Window title"
    class_name: str = "Edit"
    control_id: int = 101
    process_id: int = 111
    rectangle: tuple[int, int, int, int] = (100, 200, 300, 260)
    is_visible: bool = True
    is_enabled: bool = True
    root: int | None = None
    is_minimized: bool = False
    alive: bool = True
    errors: dict[str, OSError] = field(default_factory=dict)


class FakeWin32:
    def __init__(self, *handles: int) -> None:
        self.windows = {handle: WindowInfo() for handle in handles}
        self.top_level = list(handles)
        self.children: list[int] = []
        self.calls: list[tuple[object, ...]] = []
        self.foreground = 0
        self.accepts_foreground = True
        self.send_result = 0
        self.send_error: OSError | None = None
        self.post_error: OSError | None = None

    def _info(self, hwnd: int, operation: str) -> WindowInfo:
        self.calls.append((operation, hwnd))
        info = self.windows[hwnd]
        if not info.alive:
            raise OSError(f"{operation} failed: invalid window handle")
        if operation in info.errors:
            raise info.errors[operation]
        return info

    def is_window(self, hwnd: int) -> bool:
        self.calls.append(("is_window", hwnd))
        return hwnd in self.windows and self.windows[hwnd].alive

    def all_top_level_window_handles(self) -> list[int]:
        self.calls.append(("all_top_level_window_handles",))
        return list(self.top_level)

    def child_window_handles(self, parent: int) -> list[int]:
        self.calls.append(("child_window_handles", parent))
        return list(self.children)

    def window_text(self, hwnd: int, timeout_ms: int) -> str:
        self.calls.append(("window_text", hwnd, timeout_ms))
        info = self._info(hwnd, "window_text")
        return info.text

    def window_caption(self, hwnd: int) -> str:
        self.calls.append(("window_caption", hwnd))
        return self.windows[hwnd].caption

    def window_class_name(self, hwnd: int) -> str:
        self.calls.append(("window_class_name", hwnd))
        info = self._info(hwnd, "window_class_name")
        return info.class_name

    def window_control_id(self, hwnd: int) -> int:
        self.calls.append(("window_control_id", hwnd))
        info = self._info(hwnd, "window_control_id")
        return info.control_id

    def window_process_id(self, hwnd: int) -> int:
        self.calls.append(("window_process_id", hwnd))
        info = self._info(hwnd, "window_process_id")
        return info.process_id

    def window_rectangle(self, hwnd: int) -> tuple[int, int, int, int]:
        self.calls.append(("window_rectangle", hwnd))
        info = self._info(hwnd, "window_rectangle")
        return info.rectangle

    def is_window_visible(self, hwnd: int) -> bool:
        self.calls.append(("is_window_visible", hwnd))
        info = self._info(hwnd, "is_window_visible")
        return info.is_visible

    def is_window_enabled(self, hwnd: int) -> bool:
        self.calls.append(("is_window_enabled", hwnd))
        info = self._info(hwnd, "is_window_enabled")
        return info.is_enabled

    def set_window_text(self, hwnd: int, text: str, timeout_ms: int) -> None:
        self.calls.append(("set_window_text", hwnd, text, timeout_ms))
        info = self._info(hwnd, "set_window_text")
        info.text = text

    def send_message(
        self, hwnd: int, message: int, wparam: int, lparam: int, timeout_ms: int
    ) -> int:
        self.calls.append(("send_message", hwnd, message, wparam, lparam, timeout_ms))
        self._info(hwnd, "send_message")
        if self.send_error is not None:
            raise self.send_error
        return self.send_result

    def post_message(self, hwnd: int, message: int, wparam: int, lparam: int) -> None:
        self.calls.append(("post_message", hwnd, message, wparam, lparam))
        if self.post_error is not None:
            raise self.post_error

    def root_window(self, hwnd: int) -> int:
        self.calls.append(("root_window", hwnd))
        info = self._info(hwnd, "root_window")
        return hwnd if info.root is None else info.root

    def is_minimized(self, hwnd: int) -> bool:
        self.calls.append(("is_minimized", hwnd))
        return self.windows[hwnd].is_minimized

    def restore_window(self, hwnd: int) -> bool:
        info = self._info(hwnd, "restore_window")
        info.is_minimized = False
        return True

    def set_foreground_window(self, hwnd: int) -> bool:
        self.calls.append(("set_foreground_window", hwnd))
        if self.accepts_foreground:
            self.foreground = hwnd
        return self.accepts_foreground

    def get_foreground_window(self) -> int:
        self.calls.append(("get_foreground_window",))
        return self.foreground


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeWin32:
    fake = FakeWin32(0x10, 0x20, 0x30)
    for name in (
        "is_window",
        "all_top_level_window_handles",
        "child_window_handles",
        "window_text",
        "window_caption",
        "window_class_name",
        "window_control_id",
        "window_process_id",
        "window_rectangle",
        "is_window_visible",
        "is_window_enabled",
        "set_window_text",
        "send_message",
        "post_message",
        "root_window",
        "is_minimized",
        "restore_window",
        "set_foreground_window",
        "get_foreground_window",
    ):
        monkeypatch.setattr(low_level, name, getattr(fake, name))
    return fake


# -- NativeWindow value type and properties ----------------------------------


def test_native_window_is_a_validated_handle_value() -> None:
    window = NativeWindow(0x1A)
    assert window.handle == 0x1A
    assert window == NativeWindow(0x1A)
    assert hash(window) == hash(NativeWindow(0x1A))
    assert repr(window) == "NativeWindow(handle=0x1A)"

    for invalid in (0, -1, True, "0x10", 1.5):
        with pytest.raises(ValueError, match="positive integer"):
            NativeWindow(invalid)  # ty: ignore[invalid-argument-type] - tests invalid input


def test_win32_exports_errors_with_the_window_api() -> None:
    assert win32.__all__ == [
        "NativeWindow",
        "NativeWindowError",
        "NativeWindowNotAvailableError",
        "NativeWindowTimeoutError",
        "find_windows",
    ]


def test_is_alive_checks_the_raw_handle(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    assert window.is_alive is True
    fake.windows[0x10].alive = False
    assert window.is_alive is False


def test_properties_read_fresh_values(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    assert window.text == "control text"
    assert window.class_name == "Edit"
    assert window.control_id == 101
    assert window.process_id == 111
    assert window.rectangle == Rectangle(100, 200, 300, 260)
    assert window.is_visible is True
    assert window.is_enabled is True

    fake.windows[0x10].text = "changed"
    fake.windows[0x10].is_visible = False
    assert window.text == "changed"
    assert window.is_visible is False


def test_stale_window_read_raises_not_available(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    fake.windows[0x10].alive = False
    with pytest.raises(NativeWindowNotAvailableError, match="no longer identifies"):
        _ = window.text


def test_property_call_failure_is_wrapped(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    fake.windows[0x10].errors["window_class_name"] = OSError("GetClassNameW failed")
    with pytest.raises(NativeWindowError, match="could not read class_name"):
        _ = window.class_name


def test_property_race_loss_maps_to_not_available(
    fake: FakeWin32, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = NativeWindow(0x10)

    def vanish(_hwnd: int, _timeout_ms: int) -> str:
        fake.windows[0x10].alive = False
        raise OSError("window was destroyed")

    monkeypatch.setattr(low_level, "window_text", vanish)
    with pytest.raises(NativeWindowNotAvailableError):
        _ = window.text


# -- Finding ------------------------------------------------------------------


def test_find_top_level_windows_filters_with_and_semantics(fake: FakeWin32) -> None:
    fake.windows[0x20].class_name = "Button"
    fake.windows[0x30].class_name = "Button"
    fake.windows[0x30].caption = "Save"
    fake.windows[0x30].process_id = 222
    fake.windows[0x30].is_enabled = False

    found = win32.find_windows(class_name="Button", process_id=222, is_enabled=False)
    assert [window.handle for window in found] == [0x30]
    assert win32.find_windows(class_name=Contains("utt"))[0].handle == 0x20
    assert [w.handle for w in win32.find_windows(text=Contains("ave"))] == [0x30]
    assert win32.find_windows(control_id=999) == []


def test_top_level_text_filter_uses_safe_caption(fake: FakeWin32) -> None:
    fake.windows[0x20].caption = "ImageJ"
    fake.windows[0x20].text = "not the caption"
    found = win32.find_windows(text="ImageJ")
    assert [window.handle for window in found] == [0x20]
    assert ("window_text", 0x20, 1000) not in fake.calls
    assert ("window_caption", 0x20) in fake.calls


def test_find_descendants_uses_bounded_text_reads(fake: FakeWin32) -> None:
    fake.children = [0x10, 0x20, 0x30]
    fake.windows[0x20].text = "Filename"
    fake.windows[0x20].class_name = "Edit"
    found = win32.find_windows(within=NativeWindow(0x10), class_name="Edit", text="Filename")
    assert [window.handle for window in found] == [0x20]
    assert ("child_window_handles", 0x10) in fake.calls
    assert ("window_text", 0x20, 1000) in fake.calls
    assert ("window_text", 0x30, 1000) in fake.calls


def test_find_skips_windows_that_disappear_during_filtering(fake: FakeWin32) -> None:
    fake.windows[0x20].alive = False
    found = win32.find_windows(class_name="Edit")
    assert [window.handle for window in found] == [0x10, 0x30]


def test_find_text_filter_skips_disappeared_top_level_window(fake: FakeWin32) -> None:
    fake.windows[0x10].caption = ""
    fake.windows[0x20].caption = ""
    fake.windows[0x20].alive = False
    found = win32.find_windows(text="")
    assert [window.handle for window in found] == [0x10]


def test_find_filters_read_low_level_helpers_with_one_liveness_check(fake: FakeWin32) -> None:
    fake.windows[0x20].class_name = "Button"
    found = win32.find_windows(class_name="Button", process_id=111, is_enabled=True)
    assert [window.handle for window in found] == [0x20]
    assert len([call for call in fake.calls if call == ("is_window", 0x20)]) == 1


def test_find_propagates_alive_candidate_timeout(fake: FakeWin32) -> None:
    fake.children = [0x20]
    fake.windows[0x20].errors["window_text"] = TimeoutError("hung control")
    with pytest.raises(NativeWindowTimeoutError, match="hung control"):
        win32.find_windows(within=NativeWindow(0x10), text="x")


def test_find_within_stale_parent_raises(fake: FakeWin32) -> None:
    parent = NativeWindow(0x10)
    fake.windows[0x10].alive = False
    with pytest.raises(NativeWindowNotAvailableError):
        win32.find_windows(within=parent)


# -- Physical actions ---------------------------------------------------------


@pytest.mark.usefixtures("fake")
def test_click_double_click_and_hover_use_rectangle_points(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actions: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        mouse, "click", lambda button, point: actions.append(("click", button, point))
    )
    monkeypatch.setattr(
        mouse,
        "double_click",
        lambda button, point: actions.append(("double_click", button, point)),
    )
    monkeypatch.setattr(mouse, "hover", lambda point: actions.append(("hover", point)))

    window = NativeWindow(0x10)
    window.click()
    window.click(MouseButton.RIGHT, offset=(20, 10))
    window.double_click(offset=Point(0, 0))
    window.hover(offset=(50, 20))

    assert actions == [
        ("click", MouseButton.LEFT, Point(200, 230)),
        ("click", MouseButton.RIGHT, Point(120, 210)),
        ("double_click", MouseButton.LEFT, Point(100, 200)),
        ("hover", Point(150, 220)),
    ]


@pytest.mark.usefixtures("fake")
def test_mouse_action_rejects_offset_outside_rectangle() -> None:
    with pytest.raises(ValueError, match="outside the window rectangle"):
        NativeWindow(0x10).click(offset=(201, 0))


@pytest.mark.usefixtures("fake")
def test_mouse_actions_reject_empty_rectangle(fake: FakeWin32) -> None:
    fake.windows[0x10].rectangle = (100, 200, 100, 200)
    window = NativeWindow(0x10)
    for action in (window.click, window.double_click, window.hover):
        with pytest.raises(NativeWindowError, match="empty rectangle"):
            action()


# -- Text and messages --------------------------------------------------------


def test_set_text_uses_bounded_message(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    window.set_text("new")
    assert window.text == "new"
    assert ("set_window_text", 0x10, "new", 1000) in fake.calls


def test_set_text_failure_and_timeout_are_typed(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    fake.windows[0x10].errors["set_window_text"] = OSError("rejected")
    with pytest.raises(NativeWindowError, match="could not set text"):
        window.set_text("x")

    fake.windows[0x10].errors["set_window_text"] = TimeoutError("timed out")
    with pytest.raises(NativeWindowTimeoutError, match="timed out"):
        window.set_text("x")


def test_send_message_forwards_result_and_timeout(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    fake.send_result = 0x2A
    assert window.send_message(0x0111, 7, 8, timeout=0.25) == 0x2A
    assert (
        "send_message",
        0x10,
        0x0111,
        7,
        8,
        250,
    ) in fake.calls

    fake.send_error = TimeoutError("no pump")
    with pytest.raises(NativeWindowTimeoutError, match="no pump"):
        window.send_message(0, timeout=2.0)


def test_send_message_validates_timeout(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    for invalid in (0, -1, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="timeout"):
            window.send_message(0, timeout=invalid)
    assert not any(call[0] == "send_message" for call in fake.calls)

    window.send_message(0, timeout=1e10)
    assert ("send_message", 0x10, 0, 0, 0, 0xFFFFFFFF) in fake.calls


def test_timeout_after_window_disappears_is_not_available(
    fake: FakeWin32, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = NativeWindow(0x10)

    def vanish(*_args: object) -> int:
        fake.windows[0x10].alive = False
        raise TimeoutError("timed out")

    monkeypatch.setattr(low_level, "send_message", vanish)
    with pytest.raises(NativeWindowNotAvailableError):
        window.send_message(0)


def test_post_message_and_close_queue_without_waiting(fake: FakeWin32) -> None:
    window = NativeWindow(0x10)
    window.post_message(0x0010)
    window.close()
    assert ("post_message", 0x10, 0x0010, 0, 0) in fake.calls
    assert len([call for call in fake.calls if call[0] == "post_message"]) == 2

    fake.post_error = OSError("access denied")
    with pytest.raises(NativeWindowError, match="could not post WM_CLOSE"):
        window.close()


# -- Activation ---------------------------------------------------------------


def test_activate_requests_async_restore_for_minimized_root(fake: FakeWin32) -> None:
    fake.windows[0x10].root = 0x20
    fake.windows[0x20].is_minimized = True
    window = NativeWindow(0x10)
    window.activate()
    assert ("restore_window", 0x20) in fake.calls
    assert ("set_foreground_window", 0x20) not in fake.calls


def test_activate_foregrounds_non_minimized_root(fake: FakeWin32) -> None:
    fake.windows[0x10].root = 0x20
    window = NativeWindow(0x10)
    window.activate()
    assert ("restore_window", 0x20) not in fake.calls
    assert ("set_foreground_window", 0x20) in fake.calls
    assert fake.foreground == 0x20


def test_activate_raises_when_restore_cannot_be_queued(
    fake: FakeWin32, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake.windows[0x10].root = 0x20
    fake.windows[0x20].is_minimized = True
    monkeypatch.setattr(low_level, "restore_window", lambda _hwnd: False)
    with pytest.raises(NativeWindowError, match="could not request restoring"):
        NativeWindow(0x10).activate()


def test_activate_is_a_no_op_when_already_foreground(fake: FakeWin32) -> None:
    fake.foreground = 0x10
    NativeWindow(0x10).activate()
    assert ("set_foreground_window", 0x10) not in fake.calls


def test_activate_raises_when_windows_refuses_foreground(fake: FakeWin32) -> None:
    fake.accepts_foreground = False
    with pytest.raises(NativeWindowError, match="could not be activated"):
        NativeWindow(0x10).activate()


def test_activate_rejects_window_without_root(fake: FakeWin32) -> None:
    fake.windows[0x10].root = 0
    with pytest.raises(NativeWindowError, match="no top-level window"):
        NativeWindow(0x10).activate()


def test_activate_root_lookup_after_window_disappears_is_not_available(
    fake: FakeWin32, monkeypatch: pytest.MonkeyPatch
) -> None:
    def vanish(_hwnd: int) -> int:
        fake.windows[0x10].alive = False
        return 0

    monkeypatch.setattr(low_level, "root_window", vanish)
    with pytest.raises(NativeWindowNotAvailableError):
        NativeWindow(0x10).activate()

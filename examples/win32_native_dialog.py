"""Drive a native Win32 dialog without UIA.

The example starts a small self-contained window with standard Win32 child
controls, then uses only ``juia.win32`` to find it, read and write text, click a
check box, check the resulting native state, and close the window::

    uv run python examples/win32_native_dialog.py
"""

import os

from common.win32_dialog import (
    CHECKBOX_ID,
    EDIT_ID,
    STATUS_ID,
    TOP_LEVEL_CLASS,
    WINDOW_TITLE,
    NativeDialog,
)
from juia import WaitConfig, poll, win32

_BM_CLICK = 0x00F5
_BM_GETCHECK = 0x00F0
_BST_CHECKED = 1


def main() -> None:
    with NativeDialog():
        found = poll(
            lambda: win32.find_windows(
                process_id=os.getpid(), class_name=TOP_LEVEL_CLASS, text=WINDOW_TITLE
            ),
            lambda windows: len(windows) == 1,
            wait=WaitConfig(timeout=5.0, interval=0.05),
        )
        assert found.satisfied
        window = found.value[0]
        print(f"window: {window} class={window.class_name!r} rect={window.rectangle}")

        # Child controls are ordinary HWNDs; pass matchers just like UIA locators.
        edit = win32.find_windows(within=window, class_name="Edit", control_id=EDIT_ID)[0]
        checkbox = win32.find_windows(within=window, class_name="Button", control_id=CHECKBOX_ID)[0]
        status = win32.find_windows(within=window, class_name="Static", control_id=STATUS_ID)[0]
        print(f"edit text: {edit.text!r}")

        edit.set_text("Grace Hopper")
        status.set_text("Status: ready")
        assert edit.text == "Grace Hopper"
        assert status.text == "Status: ready"
        print(f"updated: edit={edit.text!r} status={status.text!r}")

        # A physical click toggles the standard check box. Windows may refuse
        # activation to a background process; then BM_CLICK is the classic
        # control-specific fallback (physical clicking remains the general one).
        # TODO: I think we should check what happens here and just assume this behavior.
        try:
            window.activate()
        except win32.NativeWindowError:
            print("foreground refused; posting BM_CLICK to the check box")
            checkbox.post_message(_BM_CLICK)
        else:
            checkbox.click()

        # Read the resulting native state (0 unchecked, 1 checked).
        checked = poll(
            lambda: checkbox.send_message(_BM_GETCHECK),
            lambda state: state == _BST_CHECKED,
            wait=WaitConfig(timeout=2.0, interval=0.05),
        )
        assert checked.satisfied
        print(f"checkbox text={checkbox.text!r} checked={checked.value}")

        # close() only queues WM_CLOSE; wait until the HWND is actually stale.
        window.close()
        assert poll(
            lambda: _handle_gone(window),
            bool,
            wait=WaitConfig(timeout=2.0, interval=0.05),
        ).satisfied
        print("window closed")


def _handle_gone(window: win32.NativeWindow) -> bool:
    try:
        _ = window.text
    except win32.NativeWindowNotAvailableError:
        return True
    return False


if __name__ == "__main__":
    main()

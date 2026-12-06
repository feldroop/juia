"""Drive Microsoft Edge with juia: click, type, and read back results.

Demonstrates:
  * launching an application and locating its window,
  * *waiting for the content to appear* (Chromium builds the page's accessibility
    tree lazily, so we poll for the DOCUMENT instead of sleeping a fixed time),
  * a **physical mouse click** on a real button (cursor moves, button reacts),
  * **keyboard typing** into a text field via ``Element.enter_text`` (focus +
    clear + SendInput keystrokes),
  * a **key chord** (Ctrl+A) via ``KeySequence().chord(...)``,
  * reading the result back through UIA (``ValuePattern.Value``).

Delays are inserted between steps so you can watch each action happen.

Run it with the project's virtual environment::

    python examples/interact_edge.py
"""

import logging
import time

from edge import edge_window, launch_edge
from juia import Color, ControlType, Key, KeySequence, Poll

logging.basicConfig(level=logging.DEBUG)
logging.getLogger("comtypes").setLevel(logging.WARNING)
#: Edge can be slow to start in some environments; poll generously for any
#: element we wait on.
WAIT = Poll(timeout=10.0)

#: How long to pause between demonstrator steps so the user can observe them.
DEMO_DELAY = 1.0


def _pause(reason: str) -> None:
    print(f"  ... {reason}")
    time.sleep(DEMO_DELAY)


def main() -> None:
    # A page with a button that counts clicks and a text input, so we can
    # observe both mouse and keyboard actions.
    page = (
        "data:text/html,"
        "<title>juia-example</title>"
        "<h1 id='mirror'>nothing typed yet</h1>"
        "<button id='btn'>Click me</button>"
        "<input id='field' type='text' aria-label='demo-input' placeholder='type here'>"
        "<script>"
        "var n=0;"
        "document.getElementById('btn').addEventListener('click',function(){"
        "  n++;"
        "  this.textContent='Clicked '+n;"
        "});"
        "</script>"
    )

    with launch_edge(page):
        window_locator = edge_window()

        # Wait for the page content to attach, then resolve the window. Edge can be
        # slow to appear in the UIA tree, so wait generously; controls beneath it are
        # fast and use the default wait.
        window = window_locator.find(wait=WAIT)
        print(f"\nFound Edge window: {window.name!r}")

        document_locator = window_locator.child(ControlType.DOCUMENT)
        document_locator.find()

        # Search beneath the document for page-internal controls (avoids matching
        # the many toolbar buttons in the Edge chrome). The button relabels itself
        # on each click, so we use distinct locators per expected name -- each
        # find() resolves fresh against the current live tree, so a locator for
        # "Clicked 1" only resolves once the button has actually changed.
        click_me_btn = document_locator.child(ControlType.BUTTON, name="Click me")

        # -- 1. Physical mouse click on the button ---------------------------
        print("\n1. Physical click on 'Click me' button (watch the cursor!)")
        _pause("locating the button")
        button = click_me_btn.find()
        button.draw_bounding_rectangle(Color.RED, thickness=10)
        _pause("clicking it")
        button.click()
        _pause("button should now read 'Clicked 1'")

        # Read back the new name via UIA to confirm the click worked.
        clicked = document_locator.child(ControlType.BUTTON, name="Clicked 1").find()
        print(f"   Button name is now: {clicked.name!r}")

        # -- 2. Click again (watch the count increment) ----------------------
        print("\n2. Click again (count should increment)")
        _pause("clicking the button a second time (via invoke pattern)")
        clicked.invoke()
        _pause("button should now read 'Clicked 2'")
        clicked = document_locator.child(ControlType.BUTTON, name="Clicked 2").find()
        clicked.draw_click_point(color=Color.BLUE, radius=20)
        print(f"   Button name is now: {clicked.name!r}")

        # -- 3. Keyboard typing into the text field --------------------------
        print("\n3. Type text into the input field (watch the keystrokes!)")
        _pause("locating the input field")
        edit = document_locator.child(ControlType.EDIT, name="demo-input").find()
        edit.draw_bounding_rectangle()
        _pause("typing 'Hello from juia!'")
        edit.enter_text("Hello from juia!")
        _pause("text should now be in the field")

        # Read back the value through UIA's ValuePattern.
        print(f"   Input value: {edit.patterns.value.value!r}")

        # -- 4. Replace the text using SetValue ----
        print("\n4. Replace text using SetValue and then appending")
        _pause("Text should be replaced")
        edit.enter_text("Aloha, ")
        _pause("Text should be appended slowly")
        edit.enter_text("Welt!", pause=0.5, clear_before=False)

        # -- 5. Replace the text using a KeySequence (Ctrl+A, type, Tab) ----
        print("\n5. Replace text using KeySequence: Ctrl+A, type new text, Tab")
        _pause("sending Ctrl+A to select all, then typing replacement text")
        edit.enter(KeySequence().chord(Key.CONTROL, Key.KEY_A).text("Replaced via KeySequence!"))
        _pause("text should now be replaced")
        print(f"   Input value: {edit.patterns.value.value!r}")

        # -- 6. A hotkey chord via the low-level keyboard module --------------
        print("\n6. Focus the field and send a Ctrl+A chord via keyboard.hotkey")
        _pause("focusing the input, then Ctrl+A")
        edit.focus()
        from juia import keyboard

        keyboard.hotkey(Key.CONTROL, Key.KEY_A)
        _pause("text should be selected (highlighted)")

        print("\nDone! Closing Edge.\n")


if __name__ == "__main__":
    main()

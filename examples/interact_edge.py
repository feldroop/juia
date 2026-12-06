"""Drive Microsoft Edge with juia: click, hover, drag, scroll, type, read back.

Demonstrates:
  * launching an application and locating its window,
  * *waiting for the content to appear* (Chromium builds the page's accessibility
    tree lazily, so we poll for the DOCUMENT instead of sleeping a fixed time),
  * a **physical mouse click** on a real button (cursor moves, button reacts),
  * a **physical hover** (stepped cursor travel triggers a ``mouseenter``),
  * a **mouse drag** of a slider (press -> interpolated travel -> release),
  * a **wheel scroll** over the document (vertical, via ``WheelDirection``),
  * **keyboard typing** into a text field via ``Element.enter_text`` (focus +
    clear + SendInput keystrokes),
  * a **key chord** (Ctrl+A) via ``KeySequence().chord(...)``,
  * reading the result back through UIA (``ValuePattern.Value``,
    ``RangeValuePattern.Value``).

Delays are inserted between steps so you can watch each action happen.

Run it with the project's virtual environment::

    python examples/interact_edge.py
"""

import logging
import time

from edge import edge_window, launch_edge
from juia import (
    Color,
    Contains,
    ControlType,
    Key,
    KeySequence,
    Point,
    Poll,
    Slider,
    WheelDirection,
)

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
    # A page with a click-counting button, a hover target, a slider, a text
    # input, and a tall body (so there is something to scroll), so we can
    # observe mouse and keyboard actions.
    page = (
        "data:text/html,"
        "<title>juia-example</title>"
        "<h1 id='mirror'>nothing typed yet</h1>"
        "<button id='btn'>Click me</button>"
        "<input id='field' type='text' aria-label='demo-input' placeholder='type here'>"
        "<button id='hov'>Hover me</button>"
        "<h2 id='hover-state'>unhovered</h2>"
        "<input id='s' type='range' min='0' max='100' value='10' aria-label='demo-slider'>"
        "<h2 id='scroll-state'>no scroll</h2>"
        "<div style='height:3000px'></div>"
        "<script>"
        "var n=0;"
        "document.getElementById('btn').addEventListener('click',function(){"
        "  n++;"
        "  this.textContent='Clicked '+n;"
        "});"
        "document.getElementById('hov').addEventListener('mouseenter',function(){"
        "  document.getElementById('hover-state').textContent='hovered!';"
        "});"
        "document.getElementById('hov').addEventListener('mouseleave',function(){"
        "  document.getElementById('hover-state').textContent='unhovered';"
        "});"
        "window.addEventListener('scroll',function(){"
        "  if(window.scrollY>100)document.getElementById('scroll-state').textContent="
        "  'scrolled to '+Math.round(window.scrollY);"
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

        # -- 7. Physical hover (stepped cursor travel) ------------------------
        print("\n7. Hover the 'Hover me' button (watch the cursor travel step-wise)")
        _pause("locating the hover target")
        hover_btn = document_locator.child(ControlType.BUTTON, name="Hover me").find()
        hover_btn.draw_bounding_rectangle(Color.MAGENTA, thickness=10)
        _pause("hovering it")
        hover_btn.hover()
        _pause("mouseenter should have fired")
        hovered = document_locator.child(ControlType.TEXT, name="hovered!").find()
        print(f"   Hover state now reads: {hovered.name!r}")

        # -- 8. Drag a slider (press -> interpolated travel -> release) -------
        print("\n8. Drag the slider to the right end of its track")
        _pause("locating the slider")
        slider = document_locator.child(ControlType.SLIDER, name="demo-slider").find()
        if not isinstance(slider, Slider):
            raise AssertionError("expected a typed Slider control")
        initial_value = slider.value
        print(f"   Slider value before: {initial_value}")
        slider.draw_bounding_rectangle(Color.GREEN, thickness=10)
        # Drag toward the right end of the slider's own bounding rectangle.
        rect = slider.bounding_rectangle
        target = Point(int(rect.right) - 10, rect.center.y)
        _pause("dragging the slider thumb")
        slider.drag_to(target)
        _pause("slider thumb should have moved")
        final_value = Poll(timeout=5.0).wait_for(
            lambda: slider.value, lambda value: value > initial_value + 20.0
        )
        print(f"   Slider value after: {final_value}")

        # -- 9. Wheel-scroll the page -------------------------------------------
        print("\n9. Scroll the page down 5 wheel notches (over the document)")
        _pause("scrolling")
        document = document_locator.find()
        document.scroll(WheelDirection.DOWN, 5)
        _pause("page should have scrolled; the marker heading updates")
        # The scroll-state heading rewrites itself to 'scrolled to <y>' once
        # past 100px -- find it with a substring match since y varies.
        scroll_marker = document_locator.child(
            ControlType.TEXT, name=Contains("scrolled to")
        ).find()
        print(f"   Scroll marker reads: {scroll_marker.name!r}")

        print("\nDone! Closing Edge.\n")


if __name__ == "__main__":
    main()

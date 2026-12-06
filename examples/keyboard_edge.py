"""Type into a Microsoft Edge input field with synthesized keyboard input.

Shows the two keyboard layers: ``Element.enter_text`` / ``Element.enter`` focus
the target and clear it for you, while the low-level ``juia.keyboard`` module
sends keys to whatever currently has focus. Each step asserts the field's value.

Run it with the project's environment::

    uv run python examples/keyboard_edge.py
"""

from edge import data_page, edge_window, launch_edge
from juia import ControlType, Key, KeySequence, Poll, keyboard

#: Edge can be slow to open its window; only the first lookup needs to wait.
WAIT = Poll(timeout=20.0)

_PAGE = data_page("<input id='field' type='text' aria-label='demo-input' value='initial'>")

# TODO: it seems like we should refactor the wait_until function such that the lambda does not take the element as an arg. Please do this unless there are good arguments for the current state.
def main() -> None:
    with launch_edge(_PAGE):
        document = edge_window().child(ControlType.DOCUMENT).find(wait=WAIT)
        edit = document.as_locator().child(ControlType.EDIT, name="demo-input").find()

        # enter_text focuses and clears the field (via ValuePattern), then types.
        edit.enter_text("Hello from juia!")
        edit.wait_until(lambda _: edit.value == "Hello from juia!")

        # clear_before=False appends at the current caret instead of replacing.
        edit.enter_text(", and more", clear_before=False)
        edit.wait_until(lambda _: edit.value == "Hello from juia!, and more")

        # KeySequence composes chords, text, and individual keys into one sequence.
        edit.enter(KeySequence().chord(Key.CONTROL, Key.KEY_A).text("Replaced").keys(Key.TAB))
        edit.wait_until(lambda _: edit.value == "Replaced")

        # The keyboard module works on whatever has focus: select all, then the
        # next typed text replaces the selection.
        edit.focus()
        keyboard.hotkey(Key.CONTROL, Key.KEY_A)
        keyboard.type("Typed by the raw keyboard module")
        edit.wait_until(lambda _: edit.value == "Typed by the raw keyboard module")


if __name__ == "__main__":
    main()

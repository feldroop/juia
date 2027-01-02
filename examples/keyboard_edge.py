"""Type into a Microsoft Edge input field with synthesized keyboard input.

Shows the two keyboard layers: `Element.enter_text` / `Element.enter` focus
the target and clear it for you, while the low-level `juia.keyboard` module
sends keys to whatever currently has focus. Each step asserts the field's value.

Run it with the project's environment:

```
uv run python examples/keyboard_edge.py
```
"""

from common.edge import EDGE_STARTUP_WAIT, edge_window, launch_edge
from common.edge_page_inventory import KEYBOARD_PAGE, KEYBOARD_PAGE_TITLE
from juia import ControlType, Key, KeySequence, config, expect, keyboard


def main() -> None:
    with launch_edge(KEYBOARD_PAGE, title=KEYBOARD_PAGE_TITLE):
        document = (
            edge_window(KEYBOARD_PAGE_TITLE)
            .child(ControlType.DOCUMENT)
            .find(wait=EDGE_STARTUP_WAIT)
        )
        edit = document.as_locator().child(ControlType.EDIT, name="demo-input").find()

        # enter_text focuses and clears the field (via ValuePattern), then types.
        edit.enter_text("Hello from juia!")
        expect(edit).to_satisfy(lambda field: field.value == "Hello from juia!")

        # clear_before=False appends at the current caret instead of replacing.
        edit.enter_text(", and more", clear_before=False)
        expect(edit).to_satisfy(lambda field: field.value == "Hello from juia!, and more")

        # KeySequence composes chords, text, and individual keys into one sequence.
        edit.enter(KeySequence().chord(Key.CONTROL, Key.KEY_A).text("Replaced").keys(Key.TAB))
        expect(edit).to_satisfy(lambda field: field.value == "Replaced")

        # The keyboard module works on whatever has focus: select all, then the
        # next typed text replaces the selection.
        edit.focus()
        keyboard.chord(Key.CONTROL, Key.KEY_A)
        keyboard.type_text("Typed by the raw keyboard module")
        expect(edit).to_satisfy(lambda field: field.value == "Typed by the raw keyboard module")


if __name__ == "__main__":
    config.make_observable()
    main()

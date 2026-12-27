"""Capture Microsoft Edge and one of its controls as Pillow images.

``Element.take_screenshot()`` grabs the element's live bounding rectangle, so
the result is an ordinary Pillow image that can be inspected or saved.

Run it with the project's environment::

    uv run python examples/screenshot_edge.py

The PNGs are written to ``screenshots/`` in the current directory.
"""

import time
from pathlib import Path

from common.edge import EDGE_STARTUP_WAIT, edge_window, launch_edge
from common.edge_page_inventory import SCREENSHOT_PAGE, SCREENSHOT_PAGE_TITLE
from juia import ControlType, config

OUTPUT_DIR = Path("screenshots")


def main() -> None:
    with launch_edge(SCREENSHOT_PAGE, title=SCREENSHOT_PAGE_TITLE):
        window = edge_window(SCREENSHOT_PAGE_TITLE).find(wait=EDGE_STARTUP_WAIT)
        window.focus()
        button = window.as_locator().child(ControlType.BUTTON, name="A button").find()

        # Give the freshly opened window a moment to paint before grabbing it.
        time.sleep(1.0)

        window_image = window.take_screenshot()
        button_image = button.take_screenshot(include_layered_windows=False)

        assert window_image.width > button_image.width
        assert window_image.height > button_image.height

        OUTPUT_DIR.mkdir(exist_ok=True)
        window_path = OUTPUT_DIR / "edge_window.png"
        button_path = OUTPUT_DIR / "edge_button.png"
        window_image.save(window_path)
        button_image.save(button_path)
        assert window_path.stat().st_size > 0
        assert button_path.stat().st_size > 0

        print(f"saved {window_path} ({window_image.width}x{window_image.height})")
        print(f"saved {button_path} ({button_image.width}x{button_image.height})")


if __name__ == "__main__":
    config.make_observable()
    main()

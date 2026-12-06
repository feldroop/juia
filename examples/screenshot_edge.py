"""Capture a screenshot of a Microsoft Edge window with juia.

Demonstrates:
  * launching an application and locating its window,
  * waiting for the content to appear (Chromium builds the page's
    accessibility tree lazily, so we poll for the DOCUMENT),
  * capturing a screenshot of the window as a Pillow image,
  * saving it to a PNG file.

Run it with the project's virtual environment::

    python examples/screenshot_edge.py

The screenshot is saved as ``edge_screenshot.png`` in the current directory.
"""

import logging
import time
from pathlib import Path

from edge import edge_window, launch_edge
from juia import ControlType, Poll

logging.basicConfig(level=logging.DEBUG)
logging.getLogger("comtypes").setLevel(logging.WARNING)

#: Edge can be slow to start in some environments; poll generously.
WAIT = Poll(timeout=10.0)

#: Where to save the screenshot (relative to the current directory).
OUTPUT_PATH = Path("edge_screenshot.png")


def main() -> None:
    page = (
        "data:text/html,"
        "<title>juia-example</title>"
        "<h1>juia screenshot example</h1>"
        "<p>This page will be captured as a screenshot.</p>"
        "<button>A button</button>"
    )

    with launch_edge(page):
        window_locator = edge_window()

        # Wait for Edge to appear and resolve the window. Edge can be slow
        # to show up in the UIA tree, so wait generously.
        window = window_locator.find(wait=WAIT)
        print(f"\nFound Edge window: {window.name!r}")

        # Wait for the page content to attach (triggers Chromium's lazy a11y
        # tree build so the window is fully rendered).
        button = window_locator.child(ControlType.BUTTON, name="A button").find(wait=WAIT)
        time.sleep(2)
        # Capture the screenshot.
        print("Capturing screenshot...")
        image = window.take_screenshot()
        button.take_screenshot().save("button.png")

        # Save it.
        image.save(OUTPUT_PATH)
        print(f"Screenshot saved to: {OUTPUT_PATH.resolve()}")
        print(f"Image size: {image.width}x{image.height}")

        print("\nDone!\n")


if __name__ == "__main__":
    main()

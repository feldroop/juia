"""Open Microsoft Edge and print its UI Automation subtree.

Demonstrates:
  * launching an application,
  * building a locator (spec) and resolving it with ``find()``,
  * *waiting for the content of interest to appear* rather than sleeping a fixed
    time (Chromium/Edge only builds the web page's accessibility tree once an
    assistive-technology client is detected, and populates it slightly *after*
    the window appears),
  * dumping the live subtree with ``Element.print_subtree`` (pretty UTF-8 by
    default, safe on any console).

Run it with the project's virtual environment::

    python examples/print_edge_tree.py
"""

import logging

from edge import edge_window, launch_edge
from juia import ControlType, Poll

logging.basicConfig(level=logging.DEBUG)
logging.getLogger("comtypes").setLevel(logging.WARNING)

#: Edge exposes the page content (the DOCUMENT and its controls) to UI Automation
#: lazily, shortly *after* the window appears -- and only once it thinks an
#: assistive-technology client is present, which our very query triggers. So
#: instead of sleeping a fixed amount (racy), we poll until the page's DOCUMENT
#: actually exists, then dump the tree. Edge can be slow to start, so poll
#: generously.
WAIT = Poll(timeout=10.0)


def main() -> None:
    with launch_edge():
        window_locator = edge_window()

        # Wait for the page's DOCUMENT to attach before snapshotting. Building the
        # locator does no COM work; find() resolves it, polling until it appears.
        window_locator.child(ControlType.DOCUMENT).find(wait=WAIT)

        window = window_locator.find()
        print(f"Found window: {window.name!r}\n")
        # max_depth defaults to None, so this prints the entire subtree, now
        # including the page's DOCUMENT and its controls (e.g. "A button").
        window.print_subtree()

        button = window_locator.child(ControlType.BUTTON, name="A button").find()
        print(button.details())


if __name__ == "__main__":
    main()

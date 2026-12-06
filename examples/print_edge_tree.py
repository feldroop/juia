"""Print Microsoft Edge's UI Automation subtree.

Launches an isolated Edge instance, waits for its window and page, and dumps the
live tree with ``Element.print_subtree``.

Run it with the project's environment::

    uv run python examples/print_edge_tree.py
"""

from edge import edge_window, launch_edge
from juia import ControlType, Poll

#: Edge can take a few seconds to open its window and publish the page.
# TODO: please move this wait into a common module, used in all the examples and call it EDGE_STARTUP_WAIT
WAIT = Poll(timeout=20.0)


def main() -> None:
    with launch_edge():
        window_locator = edge_window()

        # The first descendant lookup also waits for Edge to open and publish the page.
        document = window_locator.child(ControlType.DOCUMENT).find(wait=WAIT)
        window = window_locator.find()
        button = document.as_locator().child(ControlType.BUTTON, name="A button").find()

        assert document.control_type is ControlType.DOCUMENT
        assert button.name == "A button"

        # max_depth defaults to None, so this prints the entire subtree, including
        # the page's DOCUMENT and its controls.
        window.print_subtree()


if __name__ == "__main__":
    main()

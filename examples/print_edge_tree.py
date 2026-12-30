"""Print Microsoft Edge's UI Automation subtree.

Launches an isolated Edge instance, waits for its window and page, and dumps the
live tree with `Element.print_subtree`.

Run it with the project's environment:

```
uv run python examples/print_edge_tree.py
```
"""

from common.edge import EDGE_STARTUP_WAIT, edge_window, launch_edge
from common.edge_page_inventory import TREE_PAGE, TREE_PAGE_TITLE
from juia import ControlType, config


def main() -> None:
    with launch_edge(TREE_PAGE, title=TREE_PAGE_TITLE):
        window_locator = edge_window(TREE_PAGE_TITLE)

        # The first descendant lookup also waits for Edge to open and publish the page.
        document = window_locator.child(ControlType.DOCUMENT).find(wait=EDGE_STARTUP_WAIT)
        window = window_locator.find()
        button = document.as_locator().child(ControlType.BUTTON, name="A button").find()

        assert document.control_type is ControlType.DOCUMENT
        assert button.name == "A button"

        # max_depth defaults to None, so this prints the entire subtree, including
        # the page's DOCUMENT and its controls.
        window.print_subtree()


if __name__ == "__main__":
    config.make_observable()
    main()

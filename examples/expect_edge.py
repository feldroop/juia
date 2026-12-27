"""Assert live element state with auto-retrying expectations.

Invoking the button changes the status from ``idle`` to ``Working`` and then,
after a short delay, to ``Done``. ``expect(...)`` polls until each assertion
holds, so the example needs no sleeps.

Run it with the project's environment::

    uv run python examples/expect_edge.py
"""

from common.edge import EDGE_STARTUP_WAIT, edge_window, launch_edge
from common.edge_page_inventory import EXPECT_PAGE, EXPECT_PAGE_TITLE
from juia import ControlType, WaitConfig, config, expect


def main() -> None:
    with launch_edge(EXPECT_PAGE, title=EXPECT_PAGE_TITLE):
        window = edge_window(EXPECT_PAGE_TITLE).find(wait=EDGE_STARTUP_WAIT)
        document = window.as_locator().child(ControlType.DOCUMENT).find()
        page = document.as_locator()

        status = page.child(ControlType.TEXT, name="idle").find()
        button = page.child(ControlType.BUTTON, name="Run").find()
        expect(status).to_have_name("idle")
        expect(button).to_be_enabled()

        button.invoke()

        # The status leaves "idle" and must stay away from it for the settle
        # window; then it reaches its final name despite the async update.
        expect(status).not_to_have_name("idle", wait=WaitConfig(timeout=5.0, settle=0.1))
        expect(status).to_have_name("Done", wait=WaitConfig(timeout=5.0))


if __name__ == "__main__":
    config.make_observable()
    main()

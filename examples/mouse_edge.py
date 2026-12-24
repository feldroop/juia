"""Drive Microsoft Edge with physical mouse input.

Every action is asserted through the page's own state: clicking and invoking
change a button's label, hovering flips a heading, dragging a slider changes its
value, and scrolling updates a marker.

Run it with the project's environment::

    uv run python examples/mouse_edge.py
"""

from common.edge import EDGE_STARTUP_WAIT, edge_window, launch_edge
from common.edge_page_inventory import MOUSE_PAGE
from juia import Contains, ControlType, Point, Slider, WaitConfig, WheelDirection, expect


def main() -> None:
    with launch_edge(MOUSE_PAGE):
        # Bring the window to the foreground: physical clicks do not focus
        # implicitly, and Edge is often launched behind the terminal.
        window = edge_window().find(wait=EDGE_STARTUP_WAIT)
        window.focus()

        # Search beneath the page's DOCUMENT so we only see page content, not the
        # buttons in Edge's own chrome.
        document = window.as_locator().child(ControlType.DOCUMENT).find()
        page = document.as_locator()

        # A physical click moves the cursor and presses the real button.
        page.child(ControlType.BUTTON, name="Click me").find().click()
        clicked = page.child(ControlType.BUTTON, name="Clicked 1").find()
        assert clicked.name == "Clicked 1"

        # The Invoke pattern activates a button without touching the mouse.
        clicked.invoke()
        assert page.child(ControlType.BUTTON, name="Clicked 2").find().name == "Clicked 2"

        # A stepped hover triggers the element's mouseenter handler.
        page.child(ControlType.BUTTON, name="Hover me").find().hover()
        assert page.child(ControlType.TEXT, name="hovered!").find().name == "hovered!"

        # Drag the slider thumb to the right end of its track.
        slider = page.child(ControlType.SLIDER, name="demo-slider").find()
        assert isinstance(slider, Slider)
        initial_value = slider.value
        rect = slider.bounding_rectangle
        slider.drag_to(Point(int(rect.right) - 10, rect.center.y))
        # TODO: can the waitconfig not be removed here?
        expect(slider).to_satisfy(
            lambda control: control.value > initial_value + 20.0,
            wait=WaitConfig(timeout=5.0),
        )
        assert slider.value > initial_value + 20.0

        # A physical wheel scroll over the document moves the page.
        document.scroll(WheelDirection.DOWN, 5)
        marker = page.child(ControlType.TEXT, name=Contains("scrolled to")).find()
        assert marker.name.startswith("scrolled to")


if __name__ == "__main__":
    main()

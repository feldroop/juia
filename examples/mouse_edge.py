"""Drive Microsoft Edge with physical mouse input.

Every action is asserted through the page's own state: clicking and invoking
change a button's label, hovering flips a heading, dragging a slider changes its
value, and scrolling updates a marker.

Run it with the project's environment::

    uv run python examples/mouse_edge.py
"""

from edge import data_page, edge_window, launch_edge
from juia import Contains, ControlType, Point, Poll, Slider, WheelDirection

#: Edge can be slow to open its window; only the first lookup needs to wait.
WAIT = Poll(timeout=20.0)

# TODO: please move all the page code into a dedicated "inventory" module
_PAGE = data_page(
    "<button id='btn'>Click me</button>"
    "<button id='hov'>Hover me</button>"
    "<h2 id='hover-state'>unhovered</h2>"
    "<input id='s' type='range' min='0' max='100' value='10' aria-label='demo-slider'>"
    "<h2 id='scroll-state'>no scroll</h2>"
    "<div style='height:3000px'></div>"
    "<script>"
    "var n=0;"
    "document.getElementById('btn').addEventListener('click',function(){"
    "  n++;this.textContent='Clicked '+n;});"
    "document.getElementById('hov').addEventListener('mouseenter',function(){"
    "  document.getElementById('hover-state').textContent='hovered!';});"
    "document.getElementById('hov').addEventListener('mouseleave',function(){"
    "  document.getElementById('hover-state').textContent='unhovered';});"
    "window.addEventListener('scroll',function(){"
    "  if(window.scrollY>100)document.getElementById('scroll-state').textContent="
    "  'scrolled to '+Math.round(window.scrollY);});"
    "</script>"
)


def main() -> None:
    with launch_edge(_PAGE):
        # Bring the window to the foreground: physical clicks do not focus
        # implicitly, and Edge is often launched behind the terminal.
        window = edge_window().find(wait=WAIT)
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
        final_value = Poll(timeout=5.0).wait_for(
            lambda: slider.value,
            lambda value: value > initial_value + 20.0,
        )
        assert final_value > initial_value + 20.0

        # A physical wheel scroll over the document moves the page.
        document.scroll(WheelDirection.DOWN, 5)
        marker = page.child(ControlType.TEXT, name=Contains("scrolled to")).find()
        assert marker.name.startswith("scrolled to")


if __name__ == "__main__":
    main()

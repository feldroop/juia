"""A static Page Object Model over a restarted Edge application.

One long-lived ``Application`` handle represents the logical app. The POM's
class attributes are lazy locators that read the handle's current process
identity at resolution time, so the same objects keep working after a restart.

Run it with the project's environment::

    uv run python examples/edge_application_pom.py
"""

from common.edge import edge_window_pattern, start_edge_app, uia_process_ids_visible
from common.edge_page_inventory import POM_PAGE, POM_PAGE_TITLE
from juia import Application, Contains, ControlType, config, expect

#: The single mutable piece: one handle for the logical Edge application.
#: Declaring it and the POM performs no COM work.
app = Application()


class EdgePom:
    """Static page object: built once, re-targeted by ``app.start``/``attach``."""

    window = app.window(name=edge_window_pattern(POM_PAGE_TITLE))
    document = window.child(ControlType.DOCUMENT)
    heading = document.child(ControlType.TEXT, name=Contains("Static POM over"))
    button = document.child(ControlType.BUTTON, name="Click me")
    field = document.child(ControlType.EDIT, name="demo-input")
    clicked = document.child(ControlType.TEXT, name=Contains("clicked"))


def run_generation(generation: int) -> bool:
    """Drive one Edge process and return ``False`` if the environment skips it."""
    # start_edge_app launches Edge, attaches app to the new process, resolves
    # the window, and closes the app again on exit. The POM above was declared
    # long before this, against the still-unattached handle.
    with start_edge_app(app, POM_PAGE, title=POM_PAGE_TITLE) as window:
        if not uia_process_ids_visible(window):
            return False

        pom_window = EdgePom.window.find()
        assert pom_window.process_id == app.process_id
        assert POM_PAGE_TITLE in pom_window.name

        EdgePom.document.find()
        assert "Static POM over" in EdgePom.heading.find().name

        field = EdgePom.field.find()
        expected = f"generation {generation}"
        field.set_value(expected)
        # Chromium applies ValuePattern.SetValue asynchronously, so the change
        # is visible a moment later; poll instead of reading it back immediately.
        expect(field).to_satisfy(lambda edit: edit.value == expected)

        EdgePom.button.find().invoke()
        assert EdgePom.clicked.find().name.startswith("clicked")

    return True


def main() -> None:
    ran = [run_generation(generation) for generation in (1, 2)]
    if all(ran):
        print("the same POM drove two Edge process generations")
    else:
        print("skipped: this environment hides UIA process ids (Windows Sandbox)")


if __name__ == "__main__":
    config.make_observable()
    main()

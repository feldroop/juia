"""Runtime mapping from :class:`ControlType` to a concrete control class.

:class:`~simple_uia.locator.Locator` uses this to decide which
:class:`~simple_uia.element.Element` subclass a resolved element should be
wrapped in. The static return types are provided separately by the ``@overload``
signatures on :meth:`Locator.child`.
"""

from simple_uia.controls.button import Button
from simple_uia.controls.check_box import CheckBox
from simple_uia.controls.text_box import TextBox
from simple_uia.controls.window import Window
from simple_uia.element import Element
from simple_uia.enums import ControlType

_CONTROL_CLASSES: dict[ControlType, type[Element]] = {
    ControlType.BUTTON: Button,
    ControlType.EDIT: TextBox,
    ControlType.CHECK_BOX: CheckBox,
    ControlType.WINDOW: Window,
}


def control_class_for(control_type: ControlType | None) -> type[Element]:
    """Return the control class registered for ``control_type``.

    Falls back to the generic :class:`Element` when the control type is unknown
    or unmapped.
    """
    if control_type is None:
        return Element
    return _CONTROL_CLASSES.get(control_type, Element)

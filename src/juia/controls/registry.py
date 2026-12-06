"""Runtime mapping from :class:`ControlType` to a concrete control class.

:class:`~juia.locator.Locator` uses this to decide which
:class:`~juia.element.Element` subclass a resolved element should be
wrapped in. The static return types are provided separately by the ``@overload``
signatures on :meth:`Locator.child`.
"""

from juia.controls.button import Button
from juia.controls.check_box import CheckBox
from juia.controls.slider import Slider
from juia.controls.text_box import TextBox
from juia.controls.window import Window
from juia.element import Element
from juia.enums import ControlType

_CONTROL_CLASSES: dict[ControlType, type[Element]] = {
    ControlType.BUTTON: Button,
    ControlType.EDIT: TextBox,
    ControlType.CHECK_BOX: CheckBox,
    ControlType.SLIDER: Slider,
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

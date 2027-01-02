"""Mapping from `ControlType` to concrete control classes.

Resolved elements are wrapped in the registered `juia.element.Element`
subclass; unknown or unmapped control types use the generic `Element`.
"""

from juia.controls.button import Button
from juia.controls.check_box import CheckBox
from juia.controls.edit import Edit
from juia.controls.slider import Slider
from juia.controls.window import Window
from juia.element import Element
from juia.enums import ControlType

_CONTROL_CLASSES: dict[ControlType, type[Element]] = {
    ControlType.BUTTON: Button,
    ControlType.EDIT: Edit,
    ControlType.CHECK_BOX: CheckBox,
    ControlType.SLIDER: Slider,
    ControlType.WINDOW: Window,
}


def _control_class_for(control_type: ControlType | None) -> type[Element]:
    """Return the control class registered for `control_type`.

    Falls back to the generic `Element` when the control type is unknown
    or unmapped.
    """
    if control_type is None:
        return Element
    return _CONTROL_CLASSES.get(control_type, Element)

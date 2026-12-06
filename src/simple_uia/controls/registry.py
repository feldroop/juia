"""Runtime mapping from :class:`ControlType` to a concrete control class.

The finder uses this to wrap a found :class:`~simple_uia.element.Element` into the
matching typed control. The static return types are provided separately by the
``@overload`` signatures on the finders.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_uia.controls.button import Button
from simple_uia.controls.check_box import CheckBox
from simple_uia.controls.control import Control
from simple_uia.controls.text_box import TextBox
from simple_uia.controls.window import Window
from simple_uia.enums import ControlType

if TYPE_CHECKING:
    from simple_uia.element import Element

_CONTROL_CLASSES: dict[ControlType, type[Control]] = {
    ControlType.BUTTON: Button,
    ControlType.EDIT: TextBox,
    ControlType.CHECK_BOX: CheckBox,
    ControlType.WINDOW: Window,
}


def wrap_as_control(control_type: ControlType, element: Element) -> Control:
    """Wrap ``element`` in the control class registered for ``control_type``.

    Falls back to the generic :class:`Control` for unmapped control types.
    """
    cls = _CONTROL_CLASSES.get(control_type, Control)
    return cls(element)

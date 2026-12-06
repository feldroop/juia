"""Base delegation helper for typed controls.

Controls compose an :class:`~simple_uia.element.Element` and delegate a small
common set of members to it. This is a shared implementation detail for the
delegation boilerplate, not a domain inheritance hierarchy: control-specific
capabilities live on the concrete control classes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, overload

from simple_uia.enums import ControlType, TreeScope
from simple_uia.geometry import Rectangle
from simple_uia.timing import WaitStrategy

if TYPE_CHECKING:
    from simple_uia.conditions import Match
    from simple_uia.controls.button import Button
    from simple_uia.controls.check_box import CheckBox
    from simple_uia.controls.text_box import TextBox
    from simple_uia.controls.window import Window
    from simple_uia.element import Element


class Control:
    """Wraps an :class:`Element`, re-exposing common properties by delegation."""

    def __init__(self, element: Element) -> None:
        self._element = element

    @property
    def element(self) -> Element:
        """The underlying :class:`Element` (escape hatch for advanced use)."""
        return self._element

    # -- Delegated common properties ----------------------------------------

    @property
    def name(self) -> str:
        return self._element.name

    @property
    def automation_id(self) -> str:
        return self._element.automation_id

    @property
    def class_name(self) -> str:
        return self._element.class_name

    @property
    def control_type(self) -> ControlType | None:
        return self._element.control_type

    @property
    def is_enabled(self) -> bool:
        return self._element.is_enabled

    @property
    def bounding_rectangle(self) -> Rectangle:
        return self._element.bounding_rectangle

    # -- Delegated finders ---------------------------------------------------

    @overload
    def child(
        self,
        control_type: Literal[ControlType.BUTTON],
        by: Match | None = ...,
        *,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
        wait: WaitStrategy | None = ...,
    ) -> Button: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.EDIT],
        by: Match | None = ...,
        *,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
        wait: WaitStrategy | None = ...,
    ) -> TextBox: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.CHECK_BOX],
        by: Match | None = ...,
        *,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
        wait: WaitStrategy | None = ...,
    ) -> CheckBox: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.WINDOW],
        by: Match | None = ...,
        *,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
        wait: WaitStrategy | None = ...,
    ) -> Window: ...

    @overload
    def child(
        self,
        control_type: ControlType | None = ...,
        by: Match | None = ...,
        *,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
        wait: WaitStrategy | None = ...,
    ) -> Control: ...

    def child(
        self,
        control_type: ControlType | None = None,
        by: Match | None = None,
        *,
        name: str | None = None,
        automation_id: str | None = None,
        class_name: str | None = None,
        scope: TreeScope = TreeScope.RECURSIVE,
        wait: WaitStrategy | None = None,
    ) -> Control:
        """Delegate to the underlying element's :meth:`Element.child`."""
        return self._element.child(
            control_type,
            by,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            scope=scope,
            wait=wait,
        )

    def children(
        self,
        control_type: ControlType | None = None,
        by: Match | None = None,
        *,
        name: str | None = None,
        automation_id: str | None = None,
        class_name: str | None = None,
        scope: TreeScope = TreeScope.RECURSIVE,
        wait: WaitStrategy | None = None,
    ) -> list[Control]:
        """Delegate to the underlying element's :meth:`Element.children`."""
        return self._element.children(
            control_type,
            by,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            scope=scope,
            wait=wait,
        )

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._element!r})"

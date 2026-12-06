"""The core :class:`Element` type.

An ``Element`` composes a native UIA element plus the shared :class:`Uia`
collaborator. It exposes common properties and the ``child`` / ``children``
finders.

The finders are overloaded on the :class:`ControlType` argument so that, for
example, ``element.child(ControlType.BUTTON, ...)`` is statically typed to return
a :class:`Button`. Passing no control type returns a generic :class:`Element`.
"""

from __future__ import annotations

from typing import Literal, overload

from simple_uia._com.uia import NativeElement, Uia, control_type_of
from simple_uia.conditions import Criteria, Match
from simple_uia.controls.button import Button
from simple_uia.controls.check_box import CheckBox
from simple_uia.controls.control import Control
from simple_uia.controls.registry import wrap_as_control
from simple_uia.controls.text_box import TextBox
from simple_uia.controls.window import Window
from simple_uia.enums import ControlType, PropertyId, TreeScope
from simple_uia.exceptions import ElementAmbiguousError, ElementNotFoundError
from simple_uia.geometry import Rectangle
from simple_uia.patterns.registry import Patterns
from simple_uia.timing import (
    WaitStrategy,
    default_child_wait,
    default_children_wait,
)


class Element:
    """A live UI Automation element."""

    def __init__(self, uia: Uia, native: NativeElement) -> None:
        self._uia = uia
        self._native = native

    # -- Common properties ---------------------------------------------------

    @property
    def name(self) -> str:
        return str(self._uia.get_property(self._native, PropertyId.NAME))

    @property
    def automation_id(self) -> str:
        return str(self._uia.get_property(self._native, PropertyId.AUTOMATION_ID))

    @property
    def class_name(self) -> str:
        return str(self._uia.get_property(self._native, PropertyId.CLASS_NAME))

    @property
    def control_type(self) -> ControlType | None:
        return control_type_of(self._uia, self._native)

    @property
    def is_enabled(self) -> bool:
        return bool(self._uia.get_property(self._native, PropertyId.IS_ENABLED))

    @property
    def bounding_rectangle(self) -> Rectangle:
        left, top, right, bottom = self._uia.get_property(
            self._native, PropertyId.BOUNDING_RECTANGLE
        )
        return Rectangle(left, top, right, bottom)

    @property
    def patterns(self) -> Patterns:
        """Lazy accessor for this element's control patterns."""
        return Patterns(self._uia, self._native)

    # -- Finders: child (strict single) -------------------------------------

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
        """Find exactly one matching descendant.

        The ``wait`` strategy controls how the search waits for a match; it
        defaults to :data:`~simple_uia.timing.default_child_wait` (polling until
        at least one element appears). The ``name`` / ``automation_id`` /
        ``class_name`` kwargs are exact native matches; ``by`` accepts a richer
        :class:`~simple_uia.conditions.Match` (e.g. ``NameContains``,
        ``NameMatches``) that may be post-filtered in Python. Raises
        :class:`ElementNotFoundError` if none is found, or
        :class:`ElementAmbiguousError` if more than one matches.
        """
        criteria = Criteria(
            control_type=control_type,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            by=by,
        )
        strategy = wait if wait is not None else default_child_wait
        matches = strategy.wait_for(
            lambda: self._find_all(criteria, scope),
            lambda found: len(found) >= 1,
        )
        if not matches:
            raise ElementNotFoundError(f"No element matched {criteria!r}.")
        if len(matches) > 1:
            raise ElementAmbiguousError(
                f"{len(matches)} elements matched {criteria!r}; expected exactly one."
            )
        return self._wrap(matches[0], control_type)

    # -- Finders: children (list) -------------------------------------------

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
        """Find all matching descendants (may be empty).

        The ``wait`` strategy controls how the search waits; it defaults to
        :data:`~simple_uia.timing.default_children_wait` (return immediately).
        Pass e.g. :class:`~simple_uia.timing.Poll` to wait until at least one
        element appears. The ``name`` / ``automation_id`` / ``class_name`` kwargs
        are exact native matches; ``by`` accepts a richer
        :class:`~simple_uia.conditions.Match` (e.g. ``NameContains``,
        ``NameMatches``) that may be post-filtered in Python.
        """
        criteria = Criteria(
            control_type=control_type,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            by=by,
        )
        strategy = wait if wait is not None else default_children_wait
        natives = strategy.wait_for(
            lambda: self._find_all(criteria, scope),
            lambda found: len(found) >= 1,
        )
        return [self._wrap(native, control_type) for native in natives]

    # -- Internals -----------------------------------------------------------

    def _find_all(self, criteria: Criteria, scope: TreeScope) -> list[NativeElement]:
        condition = criteria.to_native(self._uia)
        natives = self._uia.find_all(self._native, scope, condition)
        if not criteria.needs_post_filter:
            return natives
        return [
            native
            for native in natives
            if criteria.matches(lambda pid, n=native: self._uia.get_property(n, pid))
        ]

    def _wrap(self, native: NativeElement, control_type: ControlType | None) -> Control:
        element = Element(self._uia, native)
        effective = control_type if control_type is not None else element.control_type
        if effective is None:
            return Control(element)
        return wrap_as_control(effective, element)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Element):
            return NotImplemented
        return self._uia.elements_equal(self._native, other._native)

    def __repr__(self) -> str:
        return f"Element(control_type={self.control_type!r})"

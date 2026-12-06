"""Lazy element specifications.

A :class:`Locator` is a *specification*: it describes how to find an element
(its parent spec, the match criteria, the search scope) but performs no COM work
until you resolve it. Resolution happens explicitly via :meth:`Locator.find`
(strict single) or :meth:`Locator.find_all` (list), which is where the ``wait``
strategy is applied and where a live :class:`~simple_uia.element.Element` is
produced.

This separation is what makes locators reusable across time — e.g. stored on a
page-object model and resolved fresh on each interaction, even against different
live instances of the same logical element. Nothing is cached on the locator, so
there is no stale state between uses.

``Locator`` is generic in the element type it produces, so
``child(ControlType.BUTTON)`` yields a ``Locator[Button]`` whose ``find()``
returns a :class:`~simple_uia.controls.button.Button`.
"""

from typing import TYPE_CHECKING, Literal, overload

from simple_uia.conditions import Criteria, Match
from simple_uia.element import Element
from simple_uia.enums import ControlType, TreeScope
from simple_uia.exceptions import ElementAmbiguousError, ElementNotFoundError
from simple_uia.timing import (
    WaitStrategy,
    default_find_all_wait,
    default_find_wait,
)

if TYPE_CHECKING:
    from simple_uia._com.uia import NativeElement, Uia
    from simple_uia.controls.button import Button
    from simple_uia.controls.check_box import CheckBox
    from simple_uia.controls.text_box import TextBox
    from simple_uia.controls.window import Window


class Locator[E: Element]:
    """A lazy specification for an element (or set of elements).

    A locator resolves relative to its ``parent`` locator: to resolve, the parent
    is resolved first, then a native search is run beneath it. The ``element_cls``
    determines the concrete :class:`Element` subclass produced on resolution.
    """

    def __init__(
        self,
        uia: Uia,
        element_cls: type[E],
        *,
        parent: Locator[Element] | None,
        criteria: Criteria,
        scope: TreeScope,
    ) -> None:
        self._uia = uia
        self._element_cls = element_cls
        self._parent = parent
        self._criteria = criteria
        self._scope = scope

    # -- Building child specs (no COM) --------------------------------------

    @overload
    def child(
        self,
        control_type: Literal[ControlType.BUTTON],
        *,
        by: Match | None = ...,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[Button]: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.EDIT],
        *,
        by: Match | None = ...,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[TextBox]: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.CHECK_BOX],
        *,
        by: Match | None = ...,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[CheckBox]: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.WINDOW],
        *,
        by: Match | None = ...,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[Window]: ...

    @overload
    def child(
        self,
        control_type: ControlType | None = ...,
        *,
        by: Match | None = ...,
        name: str | None = ...,
        automation_id: str | None = ...,
        class_name: str | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[Element]: ...

    def child(
        self,
        control_type: ControlType | None = None,
        *,
        by: Match | None = None,
        name: str | None = None,
        automation_id: str | None = None,
        class_name: str | None = None,
        scope: TreeScope = TreeScope.RECURSIVE,
    ) -> Locator[Element]:
        """Return a child :class:`Locator` (a spec; performs no COM work).

        ``name`` / ``automation_id`` / ``class_name`` are exact native matches;
        ``by`` accepts a richer :class:`~simple_uia.conditions.Match`. Resolve the
        returned locator with :meth:`find` / :meth:`find_all`.
        """
        from simple_uia.controls.registry import control_class_for

        criteria = Criteria(
            control_type=control_type,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            by=by,
        )
        element_cls = control_class_for(control_type)
        # A Locator[E] serves as a Locator[Element] parent (E is bound by Element);
        # Locator is invariant, so this widening needs an explicit ignore.
        parent: Locator[Element] = self  # ty: ignore[invalid-assignment]
        return Locator(
            self._uia,
            element_cls,
            parent=parent,
            criteria=criteria,
            scope=scope,
        )

    # -- Resolving to live elements (COM) -----------------------------------

    def find(self, *, wait: WaitStrategy | None = None) -> E:
        """Resolve to exactly one live :class:`Element`.

        Applies ``wait`` (defaulting to :data:`~simple_uia.timing.default_find_wait`,
        which polls until a match appears). Raises :class:`ElementNotFoundError` if
        none is found, or :class:`ElementAmbiguousError` if more than one matches.
        """
        strategy = wait if wait is not None else default_find_wait
        matches = strategy.wait_for(self._resolve_all, lambda found: len(found) >= 1)
        if not matches:
            raise ElementNotFoundError(f"No element matched {self._criteria!r}.")
        if len(matches) > 1:
            raise ElementAmbiguousError(
                f"{len(matches)} elements matched {self._criteria!r}; expected exactly one."
            )
        return self._element_cls(self._uia, matches[0])

    def find_all(self, *, wait: WaitStrategy | None = None) -> list[E]:
        """Resolve to all matching live :class:`Element` objects (may be empty).

        Applies ``wait`` (defaulting to :data:`~simple_uia.timing.default_find_all_wait`,
        which returns immediately). Pass e.g. :class:`~simple_uia.timing.Poll` to
        wait until at least one element appears.
        """
        strategy = wait if wait is not None else default_find_all_wait
        natives = strategy.wait_for(self._resolve_all, lambda found: len(found) >= 1)
        return [self._element_cls(self._uia, native) for native in natives]

    # -- Internals -----------------------------------------------------------

    def _resolve_parent_native(self) -> NativeElement:
        if self._parent is None:
            return self._uia.root_element()
        return self._parent._resolve_one()

    def _resolve_one(self) -> NativeElement:
        """Resolve this locator to a single native element (no wait)."""
        matches = self._resolve_all()
        if not matches:
            raise ElementNotFoundError(f"No element matched {self._criteria!r}.")
        if len(matches) > 1:
            raise ElementAmbiguousError(
                f"{len(matches)} elements matched {self._criteria!r}; expected exactly one."
            )
        return matches[0]

    def _resolve_all(self) -> list[NativeElement]:
        try:
            parent_native = self._resolve_parent_native()
        except ElementNotFoundError:
            # A parent that has not appeared yet simply means "no matches yet";
            # the caller's wait strategy will retry. (Ambiguous parents are a
            # real error and are allowed to propagate.)
            return []
        condition = self._criteria.to_native(self._uia)
        natives = self._uia.find_all(parent_native, self._scope, condition)
        if not self._criteria.needs_post_filter:
            return natives
        return [
            native
            for native in natives
            if self._criteria.matches(lambda pid, n=native: self._uia.get_property(n, pid))
        ]

    def __repr__(self) -> str:
        return (
            f"Locator({self._element_cls.__name__}, "
            f"criteria={self._criteria!r}, scope={self._scope!r})"
        )

"""The live :class:`Element` type.

An ``Element`` is a UI Automation element that has been *resolved* to a live
native COM element. You obtain one by calling :meth:`Locator.find` (or
:meth:`Locator.find_all`) on a :class:`~simple_uia.locator.Locator` spec.

``Element`` exposes the common live surface (properties, ``patterns``) and is the
base class for the typed controls (:class:`Button`, :class:`TextBox`, ...), which
add control-specific capabilities. Property reads always hit COM live; nothing is
memoized, so values reflect the current UI state.
"""

import sys
from typing import TYPE_CHECKING, Self

from simple_uia._com.uia import NativeElement, Uia, control_type_of
from simple_uia.enums import ControlType, PropertyId
from simple_uia.geometry import Rectangle
from simple_uia.patterns.registry import Patterns
from simple_uia.subtree import DEFAULT_MAX_DEPTH, TreeNode, collect_subtree, write_subtree

if TYPE_CHECKING:
    from typing import TextIO

    from simple_uia.locator import Locator


class Element:
    """A live UI Automation element and base class for typed controls."""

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

    # -- Searching beneath this element --------------------------------------

    def as_locator(self) -> Locator[Self]:
        """Return a :class:`Locator` anchored to this exact live element.

        This is the inverse of :meth:`Locator.find`: the returned spec resolves
        directly back to *this* element (its ``find()`` returns the same element),
        and building children from it (``element.as_locator().child(...)``) searches
        beneath this element. Use it to run further searches under an element you
        already have, or to hand a spec to code that expects a :class:`Locator`.

        The anchor is this specific live element; if it has gone stale, resolving
        the returned locator fails just like any other stale-element access.
        """
        from simple_uia.conditions import Criteria
        from simple_uia.enums import TreeScope
        from simple_uia.locator import Locator, _PinnedRoot

        return Locator(
            self._uia,
            type(self),
            root=_PinnedRoot(self),
            criteria=Criteria(),
            scope=TreeScope.RECURSIVE,
        )

    # -- Subtree inspection --------------------------------------------------

    def collect_subtree(self, *, max_depth: int | None = DEFAULT_MAX_DEPTH) -> TreeNode:
        """Snapshot this element and its descendants into a :class:`TreeNode`.

        Descends at most ``max_depth`` levels (``None``, the default, captures the
        entire subtree). This performs the COM traversal; the returned data
        structure holds no live references.
        """
        return collect_subtree(self._uia, self._native, max_depth=max_depth)

    def print_subtree(
        self,
        *,
        max_depth: int | None = DEFAULT_MAX_DEPTH,
        stream: TextIO | None = None,
        ascii_only: bool = False,
    ) -> None:
        """Print an indented view of this element's subtree (a debugging aid).

        Collects the subtree (down to ``max_depth``; ``None``, the default,
        captures the entire subtree) and renders it to ``stream`` (defaulting to
        standard output). Analogous to pywinauto's ``print_control_identifiers``.

        By default the tree is drawn with pretty Unicode connectors and written as
        UTF-8, which is safe even on a Windows console whose codepage cannot encode
        every character (e.g. a zero-width space in a window title). Pass
        ``ascii_only=True`` for plain-ASCII connectors with any non-ASCII
        identifier characters escaped.
        """
        node = self.collect_subtree(max_depth=max_depth)
        write_subtree(node, stream if stream is not None else sys.stdout, ascii_only=ascii_only)

    # -- Identity ------------------------------------------------------------

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Element):
            return NotImplemented
        return self._uia.elements_equal(self._native, other._native)

    def __hash__(self) -> int:
        # RuntimeId uniquely identifies an element while it exists; hashing on it
        # keeps equal elements hash-equal (native COM hashcodes do not).
        runtime_id = self._uia.get_property(self._native, PropertyId.RUNTIME_ID)
        return hash(tuple(runtime_id)) if runtime_id is not None else 0

    def __repr__(self) -> str:
        return f"{type(self).__name__}(control_type={self.control_type!r})"

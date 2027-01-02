"""Lazy element specifications.

A `Locator` is a *specification*: it describes how to find an element
(its parent spec, the match criteria, the search scope) but performs no lookup
until you resolve it. Resolution happens explicitly via `Locator.find`
(strict single) or `Locator.find_all` (list), which perform the lookup with
the wait configuration and produce a live `juia.element.Element`.

This separation is what makes locators reusable across time — e.g. stored on a
page-object model and resolved fresh on each interaction, even against different
live instances of the same logical element. Nothing is cached on the locator, so
there is no stale state between uses.

`Locator` is generic in the element type it produces, so
`child(ControlType.BUTTON)` yields a `Locator[Button]` whose `find()`
returns a `juia.controls.button.Button`.

See `docs/decisions/uia-conditions.md` for match-condition notes and
`docs/decisions/uia-access.md` for implementation notes.
"""

import logging
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal, Self, cast, overload

from juia import _observe, config
from juia.conditions import StringMatch, _Criteria, _PropertyReader
from juia.element import Element
from juia.enums import ControlType, PropertyId, TreeScope
from juia.exceptions import (
    ElementAmbiguousError,
    ElementCountError,
    ElementNotFoundError,
    JuiaError,
    WaitTimeoutError,
    _raise_with_context,
)
from juia.timing import WaitConfig, _poll, _resolve_wait_config

_log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from juia._com.uia import NativeElement, Uia
    from juia.application import Application
    from juia.controls.button import Button
    from juia.controls.check_box import CheckBox
    from juia.controls.edit import Edit
    from juia.controls.slider import Slider
    from juia.controls.window import Window


# -- Locator roots -----------------------------------------------------------
#
# A locator is anchored in exactly one of four ways, modelled as plain data (a
# closed four-member union) that the single, concrete Locator dispatches on:
#
#   * _PinnedRoot -- pinned to an already-resolved live Element. The locator
#     resolves directly *to* that element (identity, no search).
#   * _DesktopRoot -- the UIA desktop root element, fetched lazily (see
#     Locator.desktop). Resolves directly *to* that element (identity, no
#     search), but performs no COM until resolution -- so the desktop entry point
#     and anything built from it may be declared at import time.
#   * _ParentRoot -- anchored beneath another locator. The locator resolves its
#     parent, then *searches* beneath it for its own criteria.
#   * _ApplicationRoot -- the *dynamic* process scope of an Application handle
#     (see juia.application). The locator searches the desktop's top-level
#     children, ANDing the handle's *current* process id into its criteria afresh
#     at every resolution -- so re-attaching the handle (after a restart)
#     re-targets every existing spec, with nothing rebuilt or cached.
#
# So "resolve to an element" vs "search under an element" vs "search one live
# process" is simply which anchor a locator holds -- there is no separate
# desktop/root special case.


@dataclass(frozen=True, slots=True)
class _PinnedRoot:
    """Pinned to one already-resolved live `Element` (identity anchor)."""

    element: Element


@dataclass(frozen=True, slots=True)
class _DesktopRoot:
    """The UIA desktop root element, fetched lazily (identity anchor).

    Holds no data: the root element is not fetched until resolution, so
    `Locator.desktop` (and every spec built from it) can be declared at
    import time with zero COM. Resolution returns the root element itself -- the
    locator *is* the desktop, it does not search beneath it.
    """


@dataclass(frozen=True, slots=True)
class _ParentRoot:
    """Anchored beneath another locator, resolved (strictly) on demand (search anchor)."""

    parent: Locator[Element]


@dataclass(frozen=True, slots=True)
class _ApplicationRoot:
    """Anchored to an `juia.application.Application` process scope.

    Unlike the other anchors this one holds no element: it is a live handle.
    Resolution reads the application's current process id (plain Python state,
    read anew at every `find` -- and every poll iteration within one) and
    searches the desktop's top-level children for the locator's criteria AND
    that id.
    """

    app: Application


_Root = _PinnedRoot | _DesktopRoot | _ParentRoot | _ApplicationRoot


def _make_reader(uia: Uia, native_element: NativeElement) -> _PropertyReader:
    """Build a property reader over `native_element`."""

    def read(property_id: PropertyId, /) -> object:
        return uia.get_property(native_element, property_id)

    return read


class Locator[E: Element]:
    """A lazy specification for an element (or set of elements).

    A locator is anchored to a pinned live `Element` (it resolves directly
    to that element), to the desktop root element (it resolves directly to that
    element, fetched lazily), beneath a parent locator (it resolves the parent,
    then searches beneath it), or to a
    `juia.application.Application` process scope (it searches the desktop
    for the handle's *live* process id). The `element_cls` determines the
    concrete `Element` subclass produced on resolution.
    """

    _uia: Uia | None
    _element_cls: type[E]
    _root: _Root
    _criteria: _Criteria
    _scope: TreeScope

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        raise TypeError(
            "Locator instances are created by juia; use Locator.desktop().child(...) or "
            "Application.window(...)."
        )

    @classmethod
    def _create(
        cls,
        uia: Uia | None,
        element_cls: type[E],
        *,
        criteria: _Criteria,
        scope: TreeScope,
        root: _Root,
    ) -> Self:
        locator = cls.__new__(cls)
        # None for app-scoped locators: they may be declared before any COM use
        # (even at import time), so the Uia is acquired on demand at resolution.
        locator._uia = uia
        locator._element_cls = element_cls
        locator._root = root
        locator._criteria = criteria
        locator._scope = scope
        return locator

    @classmethod
    def desktop(cls) -> Locator[Element]:
        """Return the root of the UI Automation tree and entry point for all locators.

        Calling this performs no lookup: the desktop root element is fetched
        only on resolution, so `Locator.desktop()` and any spec built from it
        may be declared at import time. `Locator.desktop().child(...)` searches
        beneath the desktop; `Locator.desktop().find()` returns the desktop
        element itself.
        """
        return Locator._create(
            None,
            Element,
            root=_DesktopRoot(),
            criteria=_Criteria(),
            scope=TreeScope.DESCENDANTS,
        )

    # -- Building child specs (no COM) --------------------------------------

    @overload
    def child(
        self,
        control_type: Literal[ControlType.BUTTON],
        *,
        name: StringMatch | None = ...,
        automation_id: StringMatch | None = ...,
        class_name: StringMatch | None = ...,
        help_text: StringMatch | None = ...,
        aria_role: StringMatch | None = ...,
        is_enabled: bool | None = ...,
        is_offscreen: bool | None = ...,
        process_id: int | None = ...,
        native_window_handle: int | None = ...,
        found_index: int | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[Button]: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.EDIT],
        *,
        name: StringMatch | None = ...,
        automation_id: StringMatch | None = ...,
        class_name: StringMatch | None = ...,
        help_text: StringMatch | None = ...,
        aria_role: StringMatch | None = ...,
        is_enabled: bool | None = ...,
        is_offscreen: bool | None = ...,
        process_id: int | None = ...,
        native_window_handle: int | None = ...,
        found_index: int | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[Edit]: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.CHECK_BOX],
        *,
        name: StringMatch | None = ...,
        automation_id: StringMatch | None = ...,
        class_name: StringMatch | None = ...,
        help_text: StringMatch | None = ...,
        aria_role: StringMatch | None = ...,
        is_enabled: bool | None = ...,
        is_offscreen: bool | None = ...,
        process_id: int | None = ...,
        native_window_handle: int | None = ...,
        found_index: int | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[CheckBox]: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.SLIDER],
        *,
        name: StringMatch | None = ...,
        automation_id: StringMatch | None = ...,
        class_name: StringMatch | None = ...,
        help_text: StringMatch | None = ...,
        aria_role: StringMatch | None = ...,
        is_enabled: bool | None = ...,
        is_offscreen: bool | None = ...,
        process_id: int | None = ...,
        native_window_handle: int | None = ...,
        found_index: int | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[Slider]: ...

    @overload
    def child(
        self,
        control_type: Literal[ControlType.WINDOW],
        *,
        name: StringMatch | None = ...,
        automation_id: StringMatch | None = ...,
        class_name: StringMatch | None = ...,
        help_text: StringMatch | None = ...,
        aria_role: StringMatch | None = ...,
        is_enabled: bool | None = ...,
        is_offscreen: bool | None = ...,
        process_id: int | None = ...,
        native_window_handle: int | None = ...,
        found_index: int | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[Window]: ...

    @overload
    def child(
        self,
        control_type: ControlType | None = ...,
        *,
        name: StringMatch | None = ...,
        automation_id: StringMatch | None = ...,
        class_name: StringMatch | None = ...,
        help_text: StringMatch | None = ...,
        aria_role: StringMatch | None = ...,
        is_enabled: bool | None = ...,
        is_offscreen: bool | None = ...,
        process_id: int | None = ...,
        native_window_handle: int | None = ...,
        found_index: int | None = ...,
        scope: TreeScope = ...,
    ) -> Locator[Element]: ...

    def child(
        self,
        control_type: ControlType | None = None,
        *,
        name: StringMatch | None = None,
        automation_id: StringMatch | None = None,
        class_name: StringMatch | None = None,
        help_text: StringMatch | None = None,
        aria_role: StringMatch | None = None,
        is_enabled: bool | None = None,
        is_offscreen: bool | None = None,
        process_id: int | None = None,
        native_window_handle: int | None = None,
        found_index: int | None = None,
        scope: TreeScope = TreeScope.DESCENDANTS,
    ) -> Locator[Element]:
        """Return a child `Locator` (a spec; performs no lookup).

        String properties `name`, `automation_id`, `class_name`, `help_text`,
        and `aria_role` accept a bare `str` (exact, case-sensitive), `Contains`
        (substring; supports `ignore_case=True`), `IgnoreCase` (case-insensitive
        exact), or `Matches` (regex post-filter). Boolean and integer
        properties accept plain values compared exactly.

        `found_index` selects a match by Python-style index (negative counts
        from the end, e.g. `-1` is the last) after all property filtering. All
        property constraints are combined with AND. Passing a `ControlType`
        with a registered typed control class returns that class; other control
        types return the generic `Element`.

        Resolve the returned locator with `find` / `find_all`.
        """
        from juia.controls.registry import _control_class_for

        criteria = _Criteria(
            control_type=control_type,
            name=name,
            automation_id=automation_id,
            class_name=class_name,
            help_text=help_text,
            aria_role=aria_role,
            is_enabled=is_enabled,
            is_offscreen=is_offscreen,
            process_id=process_id,
            native_window_handle=native_window_handle,
            found_index=found_index,
        )
        element_cls = _control_class_for(control_type)
        # A Locator[E] serves as a Locator[Element] parent (E is bound by Element);
        # Locator is invariant, so this widening needs an explicit cast.
        parent = cast("Locator[Element]", self)
        return Locator._create(
            self._uia,
            element_cls,
            root=_ParentRoot(parent),
            criteria=criteria,
            scope=scope,
        )

    # -- Resolving to live elements (COM) -----------------------------------

    def exists(self, *, wait: WaitConfig | None = None, unique: bool = False) -> bool:
        """Return whether matching element(s) exist.

        By default, this means "at least one match" and is therefore true even
        when several elements match. Pass `unique=True` for strict
        single-element semantics: zero matches return `False` and more than
        one match raises `ElementAmbiguousError` (like `find`).

        Polls using `wait`, or `config.waits.find` when omitted. Staleness and
        lookup failures propagate -- only an actual absence of matches is
        reported as `False`.
        """
        if unique:
            try:
                self.find(wait=wait)
                return True
            except ElementNotFoundError:
                return False
        resolved = _resolve_wait_config(wait=wait, default=config.waits.find)
        _, satisfied = self._wait_for_matches(wait=resolved)
        return satisfied

    def find(self, *, wait: WaitConfig | None = None) -> E:
        """Resolve to exactly one live `Element`.

        Polls using `wait`, or `config.waits.find` when omitted, until
        at least one match appears. Raises
        `ElementNotFoundError` if none is found, or
        `ElementAmbiguousError` if more than one matches. Resolving a
        `juia.controls.window.Window` applies `config.delays.window_open`.
        """
        resolved = _resolve_wait_config(wait=wait, default=config.waits.find)
        matches, satisfied = self._wait_for_matches(wait=resolved)
        if not satisfied:
            matches = []
        _log.debug("find %s -> %d match(es)", self, len(matches))
        uia = self._acquire_uia()
        native_element = self._strict_single(matches, wait=resolved)
        element = self._element_cls._from_native(
            uia, native_element, criteria=self._effective_criteria()
        )
        self._observe_window_resolved([element])
        return element

    def find_all(
        self,
        *,
        wait: WaitConfig | None = None,
        min_count: int = 0,
        max_count: int | None = None,
    ) -> list[E]:
        """Resolve to a snapshot of the matching live `Element` objects.

        By default (`min_count=0`, `max_count=None`) there is no count
        requirement: the first lookup returns the current matches, possibly
        empty, without waiting for elements to appear. Set `min_count` and/or
        `max_count` to require the count to lie in that inclusive range; the
        locator then polls until it does and returns *all* matches in that
        snapshot. `max_count=None` means no upper limit. The bounds apply
        after filtering and `found_index`.

        An unmet requirement raises instead of returning partial results:
        `ElementCountError` (an `ElementNotFoundError`) carrying the
        observed `matches`, while `WaitTimeoutError` means the range was
        reached but did not remain satisfied for the full `settle` window.
        Polls use `wait`, or `config.waits.find` when omitted. When any
        resolved element is a `juia.controls.window.Window`,
        `config.delays.window_open` is applied once after resolution.
        """
        if isinstance(min_count, bool) or not isinstance(min_count, int) or min_count < 0:
            raise ValueError("min_count must be a non-negative integer")
        if max_count is not None:
            if isinstance(max_count, bool) or not isinstance(max_count, int) or max_count < 0:
                raise ValueError("max_count must be a non-negative integer or None")
            if max_count < min_count:
                raise ValueError("max_count must be greater than or equal to min_count")
        resolved = _resolve_wait_config(wait=wait, default=config.waits.find)
        native_elements, satisfied = self._wait_for_matches(
            wait=resolved, min_count=min_count, max_count=max_count
        )
        elements = self._wrap_elements(native_elements)
        if not satisfied:
            raise self._match_requirement_error(elements, min_count, max_count, resolved)
        _log.debug("find_all %s -> %d match(es)", self, len(elements))
        self._observe_window_resolved(elements)
        return elements

    def _wrap_elements(self, native_elements: list[NativeElement]) -> list[E]:
        uia = self._acquire_uia()
        return [
            self._element_cls._from_native(uia, native_element, criteria=self._effective_criteria())
            for native_element in native_elements
        ]

    def _observe_window_resolved(self, elements: list[E]) -> None:
        """Apply the window-open delay when a resolved element is a Window."""
        from juia.controls.window import Window

        windows = [element for element in elements if isinstance(element, Window)]
        if windows:
            _observe.window_opened(windows)

    def _match_requirement_error(
        self,
        matches: list[E],
        min_count: int,
        max_count: int | None,
        wait: WaitConfig,
    ) -> JuiaError:
        """Build the timeout error for an unsatisfied `find_all` requirement."""
        found = len(matches)
        if found < min_count or (max_count is not None and found > max_count):
            bounds = (
                f"at least {min_count}"
                if max_count is None
                else f"between {min_count} and {max_count}"
            )
            suffix = f" within {wait.timeout}s" if wait.timeout > 0 else ""
            return ElementCountError(
                f"Element count out of bounds for {self._describe()}: "
                f"expected {bounds}{suffix}; found {found}.",
                min_count=min_count,
                max_count=max_count,
                found=found,
                matches=matches,
            )
        requirement = (
            f"at least {min_count}" if max_count is None else f"between {min_count} and {max_count}"
        )
        return WaitTimeoutError(
            f"Match requirement '{requirement}' for {self._describe()} was met "
            f"but did not hold for the {wait.settle}s settle window within the "
            f"{wait.timeout}s timeout (last snapshot: {found})."
        )

    def _wait_for_matches(
        self,
        *,
        wait: WaitConfig,
        min_count: int = 1,
        max_count: int | None = None,
    ) -> tuple[list[NativeElement], bool]:
        uia = self._acquire_uia()
        poll = _poll(
            lambda: self._resolve_all(uia),
            lambda found: (
                len(found) >= min_count and (max_count is None or len(found) <= max_count)
            ),
            wait=wait,
        )
        return poll.value, poll.satisfied

    # -- Internals -----------------------------------------------------------

    def _acquire_uia(self) -> Uia:
        """The COM automation object for one resolution operation.

        A locator may carry one explicitly (`Element.as_locator()` pins the
        element's connection); otherwise the calling thread's connection is used.
        It is never cached on the locator, so a long-lived spec declared at import
        time (the desktop or an app scope) always resolves against the current
        thread's connection rather than whichever thread built it.
        """
        if self._uia is not None:
            return self._uia
        from juia._com.uia import get_uia

        return get_uia()

    def _effective_criteria(self) -> _Criteria:
        """The stored criteria; for app-scoped locators, plus the handle's live pid.

        Zero-COM: the pid is plain Python state on the application handle, so
        this stays safe for reprs, log records, and error messages.
        """
        if isinstance(self._root, _ApplicationRoot):
            pid = self._root.app._peek_pid()
            if pid is not None:
                return replace(self._criteria, process_id=pid)
        return self._criteria

    def _strict_single(
        self, matches: list[NativeElement], *, wait: WaitConfig | None = None
    ) -> NativeElement:
        """Return the single match, raising on none/ambiguous."""
        description = self._describe()
        if not matches:
            suffix = f" within {wait.timeout}s" if wait is not None and wait.timeout > 0 else ""
            raise ElementNotFoundError(f"No element matched {description}{suffix}.")
        if len(matches) > 1:
            raise ElementAmbiguousError(
                f"{len(matches)} elements matched {description}; expected exactly one. "
                "Use find_all() or found_index= to disambiguate."
            )
        return matches[0]

    def _describe(self) -> str:
        """A readable locator description for find-error messages (zero-COM)."""
        description = repr(self)
        if isinstance(self._root, _ParentRoot):
            description += f" under {self._root.parent!r}"
        elif isinstance(self._root, _PinnedRoot):
            description += f" under {self._root.element!r}"
        return description

    def _resolve_all(self, uia: Uia | None = None) -> list[NativeElement]:
        if uia is None:
            uia = self._acquire_uia()
        try:
            if isinstance(self._root, _PinnedRoot):
                return [self._root.element._native_element]
            if isinstance(self._root, _DesktopRoot):
                return [uia.root_element()]
            if isinstance(self._root, _ApplicationRoot):
                pid = self._root.app._live_pid()
                if pid is None:
                    return []
                criteria = replace(self._criteria, process_id=pid)
                native_elements = uia.find_all(
                    uia.root_element(), self._scope, criteria.to_native(uia)
                )
            else:
                try:
                    root_native_element = self._root.parent._resolve_one(uia)
                except ElementNotFoundError:
                    # A parent that has not appeared yet simply means "no matches yet";
                    # the caller's wait strategy will retry. (An ambiguous or stale
                    # parent is a real error and is allowed to propagate.)
                    return []
                native_elements = uia.find_all(
                    root_native_element, self._scope, self._criteria.to_native(uia)
                )
            return self._filter_matches(uia, native_elements)
        except JuiaError as exc:
            _raise_with_context(exc, f"while resolving {self._describe()}")

    def _filter_matches(
        self, uia: Uia, native_elements: list[NativeElement]
    ) -> list[NativeElement]:
        """Apply the Python-side post-filter and `found_index` to fresh matches."""
        if self._criteria.needs_post_filter:
            native_elements = [
                native_element
                for native_element in native_elements
                if self._criteria.matches(_make_reader(uia, native_element))
            ]
        if self._criteria.found_index is not None:
            idx = self._criteria.found_index
            try:
                native_elements = [native_elements[idx]]
            except IndexError:
                native_elements = []
        return native_elements

    def _resolve_one(self, uia: Uia | None = None) -> NativeElement:
        """Resolve this locator to a single native element (no wait)."""
        return self._strict_single(self._resolve_all(uia))

    def __repr__(self) -> str:
        """Return a readable description without performing a lookup.

        Includes the criteria and any non-default scope. For app-scoped
        locators the handle's *live* pid is part of the criteria, and an
        unattached handle is called out explicitly. The parent chain is
        omitted -- its own find records appear in the log when it resolves.
        """
        parts = [str(self._effective_criteria())]
        if self._scope is not TreeScope.DESCENDANTS:
            parts.append(f"scope={self._scope.name}")
        if isinstance(self._root, _ApplicationRoot) and self._root.app._peek_pid() is None:
            parts.append("process_id=<unattached>")
        inner = ", ".join(part for part in parts if part)
        cls = f"Locator[{self._element_cls.__name__}]"
        return f"{cls}({inner})" if inner else cls

"""Shared test fakes.

A single `FakeUia` that satisfies the `juia._com.uia.Uia` Protocol
structurally, used by the unit tests that need to exercise the spec/resolution
layers without a real COM stack.

It combines two roles the previous per-test fakes played:

* **Condition recording** — `property_condition` / `and_conditions` /
  `true_condition` record their calls and return tuple stand-ins (so tests can
  assert on which conditions were built).
* **Canned query results** — `find_all` returns a pre-set list of native
  "elements" (plain dicts keyed by `PropertyId`), and `get_property`
  reads back from those dicts. `find_all_calls` / `root_calls` count
  invocations, and `find_all_args` records each call's
  `(element, scope, condition)` for condition inspection.
"""

from typing import TYPE_CHECKING

from juia.enums import PatternId, PropertyId
from juia.exceptions import NotSupportedError

if TYPE_CHECKING:
    import pytest

    from juia.enums import TreeScope, _PropertyConditionFlags


class FakeUia:
    """A fake `Uia` for unit tests. Satisfies the `Uia` Protocol.

    Pass `results` to control what `find_all` returns; inspect
    `property_calls` / `property_ex_calls` / `and_calls` / `true_calls` /
    `find_all_calls` / `root_calls` afterwards.
    """

    def __init__(self, results: list[dict[object, object]] | None = None) -> None:
        self._results = results if results is not None else []
        self.property_calls: list[tuple[PropertyId, object]] = []
        self.property_ex_calls: list[tuple[PropertyId, object, _PropertyConditionFlags]] = []
        self.and_calls: list[list[object]] = []
        self.true_calls = 0
        self.find_all_calls = 0
        self.find_all_args: list[tuple[object, TreeScope, object]] = []
        self.root_calls = 0
        self.from_point_calls: list[tuple[int, int]] = []
        self.from_handle_calls: list[int] = []
        self.focused_calls = 0

    # -- Roots ---------------------------------------------------------------

    def root_element(self) -> dict[object, object]:
        self.root_calls += 1
        return {"root": True}

    def element_from_point(self, x: int, y: int) -> dict[object, object]:
        self.from_point_calls.append((x, y))
        return {"from_point": (x, y)}

    def element_from_handle(self, hwnd: int) -> dict[object, object]:
        self.from_handle_calls.append(hwnd)
        return {"from_handle": hwnd}

    def focused_element(self) -> dict[object, object]:
        self.focused_calls += 1
        return {"focused": True}

    # -- Conditions ----------------------------------------------------------

    def true_condition(self) -> object:
        self.true_calls += 1
        return ("true",)

    def property_condition(self, property_id: PropertyId, value: object) -> tuple[str, object]:
        self.property_calls.append((property_id, value))
        return ("prop", (property_id, value))

    def property_condition_ex(
        self, property_id: PropertyId, value: object, flags: _PropertyConditionFlags
    ) -> tuple[str, object, _PropertyConditionFlags]:
        self.property_ex_calls.append((property_id, value, flags))
        return ("propex", (property_id, value), flags)

    def and_conditions(self, conditions: list[object]) -> object:
        self.and_calls.append(conditions)
        if not conditions:
            self.true_calls += 1
            return ("true",)
        if len(conditions) == 1:
            return conditions[0]
        return ("and", conditions)

    # -- Queries -------------------------------------------------------------

    def find_all(
        self, element: object, scope: TreeScope, condition: object
    ) -> list[dict[object, object]]:
        self.find_all_calls += 1
        self.find_all_args.append((element, scope, condition))
        return self._results

    def get_parent(self, element: object) -> object | None:
        return None

    # -- Element property access --------------------------------------------

    def get_property(self, element: dict[object, object], property_id: PropertyId | int) -> object:
        return element.get(property_id)

    def get_property_or_none(
        self, element: dict[object, object], property_id: PropertyId | int
    ) -> object | None:
        # Fake: return None if the property key is absent (mimics "not supported").
        return element.get(property_id)

    def get_element_property(
        self, element: dict[object, object], property_id: PropertyId
    ) -> object | None:
        if property_id not in element:
            raise NotSupportedError(f"Property {property_id.name} is not supported.")
        return element[property_id]

    def get_element_array_property(
        self, element: dict[object, object], property_id: PropertyId
    ) -> list[object]:
        if property_id not in element:
            raise NotSupportedError(f"Property {property_id.name} is not supported.")
        value = element[property_id]
        if value is None:
            return []
        assert isinstance(value, (list, tuple))
        return list(value)

    def get_supported_properties(self, element: dict[object, object]) -> list[PropertyId]:
        return [pid for pid in PropertyId if pid in element]

    def get_raw_supported_properties(
        self, element: dict[object, object]
    ) -> list[tuple[int, str | None]]:
        return [(int(pid), None) for pid in self.get_supported_properties(element)]

    def get_supported_patterns(self, element: dict[object, object]) -> list[PatternId]:
        return []

    def elements_equal(self, left: object, right: object) -> bool:
        return left is right

    def get_clickable_point(self, element: object) -> tuple[int, int] | None:
        return None

    def set_focus(self, element: object) -> None:
        pass

    # -- Pattern access ------------------------------------------------------

    def get_pattern(self, element: object, pattern_id: object) -> object | None:
        return None

    def query_pattern_interface(self, pattern: object, interface_name: str) -> object:
        return None


def patch_uia(monkeypatch: pytest.MonkeyPatch, uia: FakeUia) -> None:
    """Replace `juia._com.uia.get_uia` with a callable returning `uia`.

    Patching the getter (not the `_Uia` class) bypasses the per-thread
    connection cache, so the fake is returned on every call regardless of what a
    previous test cached on this thread.
    """
    import juia._com.uia as uia_mod

    monkeypatch.setattr(uia_mod, "get_uia", lambda: uia)

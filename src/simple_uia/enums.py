"""Enumerations mirroring Microsoft UI Automation identifiers.

Every value corresponds directly to a native UIA id, so the public surface never
exposes bare integers or magic strings.
"""

from __future__ import annotations

from enum import IntEnum, IntFlag


class ControlType(IntEnum):
    """UIA control types (``UIA_*ControlTypeId``)."""

    APP_BAR = 50040
    BUTTON = 50000
    CALENDAR = 50001
    CHECK_BOX = 50002
    COMBO_BOX = 50003
    CUSTOM = 50025
    DATA_GRID = 50028
    DATA_ITEM = 50029
    DOCUMENT = 50030
    EDIT = 50004
    GROUP = 50026
    HEADER = 50034
    HEADER_ITEM = 50035
    HYPERLINK = 50005
    IMAGE = 50006
    LIST = 50008
    LIST_ITEM = 50007
    MENU = 50009
    MENU_BAR = 50010
    MENU_ITEM = 50011
    PANE = 50033
    PROGRESS_BAR = 50012
    RADIO_BUTTON = 50013
    SCROLL_BAR = 50014
    SEMANTIC_ZOOM = 50039
    SEPARATOR = 50038
    SLIDER = 50015
    SPINNER = 50016
    SPLIT_BUTTON = 50031
    STATUS_BAR = 50017
    TAB = 50018
    TAB_ITEM = 50019
    TABLE = 50036
    TEXT = 50020
    THUMB = 50027
    TITLE_BAR = 50037
    TOOL_BAR = 50021
    TOOL_TIP = 50022
    TREE = 50023
    TREE_ITEM = 50024
    WINDOW = 50032


class TreeScope(IntFlag):
    """Search scope for element queries (``TreeScope_*``).

    The public finders expose only the two commonly useful scopes as aliases:
    :attr:`DIRECT` (immediate children) and :attr:`RECURSIVE` (all descendants).
    """

    NONE = 0
    ELEMENT = 1
    CHILDREN = 2
    DESCENDANTS = 4
    PARENT = 8
    ANCESTORS = 16
    SUBTREE = 7

    # Friendly aliases used by the public API.
    DIRECT = CHILDREN
    RECURSIVE = DESCENDANTS


class PropertyId(IntEnum):
    """UIA property identifiers (``UIA_*PropertyId``)."""

    NAME = 30005
    AUTOMATION_ID = 30011
    CLASS_NAME = 30012
    CONTROL_TYPE = 30003
    IS_ENABLED = 30010
    BOUNDING_RECTANGLE = 30001
    PROCESS_ID = 30002


class PatternId(IntEnum):
    """UIA control pattern identifiers (``UIA_*PatternId``)."""

    INVOKE = 10000
    VALUE = 10002
    TOGGLE = 10015


class ToggleState(IntEnum):
    """State of a toggleable control (``ToggleState_*``)."""

    OFF = 0
    ON = 1
    INDETERMINATE = 2

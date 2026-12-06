"""Enumerations mirroring Microsoft UI Automation identifiers.

Every value corresponds directly to a native UIA id, so the public surface never
exposes bare integers or magic strings.
"""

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

    Only the two downward scopes the finders use are mirrored: :attr:`CHILDREN`
    (immediate children only) and :attr:`DESCENDANTS` (the full subtree beneath
    the element). Upward scopes (``PARENT``/``ANCESTORS``) are not supported --
    they would require a ``TreeWalker`` API, which is not yet implemented.
    """

    CHILDREN = 2
    DESCENDANTS = 4


class PropertyId(IntEnum):
    """UIA property identifiers (``UIA_*PropertyId``).

    A *partial* mirror of the Win32 enum: only the properties the library reads
    are listed here. Compare :class:`ControlType`, which is a full mirror of its
    respective Win32 enum.
    """

    RUNTIME_ID = 30000
    PROCESS_ID = 30002
    NAME = 30005
    HAS_KEYBOARD_FOCUS = 30008
    IS_ENABLED = 30010
    AUTOMATION_ID = 30011
    CLASS_NAME = 30012
    HELP_TEXT = 30013
    IS_OFFSCREEN = 30022
    FRAMEWORK_ID = 30024
    ARIA_ROLE = 30101
    NATIVE_WINDOW_HANDLE = 30020
    BOUNDING_RECTANGLE = 30001
    CONTROL_TYPE = 30003


class PropertyConditionFlags(IntFlag):
    """Flags for native UIA property conditions (``PropertyConditionFlags``).

    Passed to ``IUIAutomation::CreatePropertyConditionEx`` to control how
    string properties are compared. Combinable via bitwise OR.

    * :attr:`NONE` -- exact, case-sensitive equality (the default).
    * :attr:`IGNORE_CASE` -- case-insensitive equality.
    * :attr:`MATCH_SUBSTRING` -- substring match (Windows 10 1809+, Oct 2018).
    """

    NONE = 0
    IGNORE_CASE = 0x1
    MATCH_SUBSTRING = 0x2


class PatternId(IntEnum):
    """UIA control pattern identifiers (``UIA_*PatternId``)."""

    INVOKE = 10000
    VALUE = 10002
    TOGGLE = 10015

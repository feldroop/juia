"""Enumerations mirroring Microsoft UI Automation identifiers.

Every value corresponds directly to a native UIA id, so the public surface never
exposes bare integers or magic strings.

See `docs/decisions/uia-access.md` for implementation notes.
"""

from enum import IntEnum, IntFlag


class ControlType(IntEnum):
    """UIA control type identifiers (`UIA_*ControlTypeId`)."""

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
    """Search scope for downward element queries.

    `CHILDREN` searches immediate children only; `DESCENDANTS` searches the
    full subtree beneath the element. Upward navigation is not a search scope;
    use `Element.parent()` to walk ancestors.
    """

    CHILDREN = 2
    DESCENDANTS = 4


class PropertyId(IntEnum):
    """UIA property identifiers (`UIA_*PropertyId`).

    Mirrors the standard element property identifiers (the `UIA_*PropertyId`
    constants from `UIAutomationClient.h`), grouped into base element
    properties and pattern-availability booleans. Custom properties registered
    by third-party providers are not listed here; `Element.supported_properties`
    returns only members of this enum, while `Element.raw_supported_properties`
    returns every reported id as raw `int`.

    See https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-automation-element-propids
    and https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-control-pattern-availability-propids.
    """

    # -- Base element properties -------------------------------------------
    RUNTIME_ID = 30000
    BOUNDING_RECTANGLE = 30001
    PROCESS_ID = 30002
    CONTROL_TYPE = 30003
    LOCALIZED_CONTROL_TYPE = 30004
    NAME = 30005
    ACCELERATOR_KEY = 30006
    ACCESS_KEY = 30007
    HAS_KEYBOARD_FOCUS = 30008
    IS_KEYBOARD_FOCUSABLE = 30009
    IS_ENABLED = 30010
    AUTOMATION_ID = 30011
    CLASS_NAME = 30012
    HELP_TEXT = 30013
    CLICKABLE_POINT = 30014
    CULTURE = 30015
    IS_CONTROL_ELEMENT = 30016
    IS_CONTENT_ELEMENT = 30017
    LABELED_BY = 30018
    IS_PASSWORD = 30019
    NATIVE_WINDOW_HANDLE = 30020
    ITEM_TYPE = 30021
    IS_OFFSCREEN = 30022
    ORIENTATION = 30023
    FRAMEWORK_ID = 30024
    IS_REQUIRED_FOR_FORM = 30025
    ITEM_STATUS = 30026

    # -- Newer element properties (Windows 8+) -----------------------------
    ARIA_ROLE = 30101
    ARIA_PROPERTIES = 30102
    IS_DATA_VALID_FOR_FORM = 30103
    CONTROLLER_FOR = 30104
    DESCRIBED_BY = 30105
    FLOWS_TO = 30106
    PROVIDER_DESCRIPTION = 30107
    OPTIMIZE_FOR_VISUAL_CONTENT = 30111
    IS_PERIPHERAL = 30150
    FLOWS_FROM = 30148
    POSITION_IN_SET = 30152
    SIZE_OF_SET = 30153
    LEVEL = 30154
    ANNOTATION_TYPES = 30155
    ANNOTATION_OBJECTS = 30156
    LANDMARK_TYPE = 30157
    LOCALIZED_LANDMARK_TYPE = 30158
    FULL_DESCRIPTION = 30159
    FILL_COLOR = 30160
    OUTLINE_COLOR = 30161
    FILL_TYPE = 30162
    VISUAL_EFFECTS = 30163
    OUTLINE_THICKNESS = 30164
    CENTER_POINT = 30165
    ROTATION = 30166
    SIZE = 30167
    LIVE_SETTING = 30135
    HEADING_LEVEL = 30173
    IS_DIALOG = 30174

    # -- Pattern-availability boolean properties ---------------------------
    # Each indicates whether the corresponding control pattern is available
    # on the element. Read via `GetCurrentPropertyValue` like any element
    # property; `VT_BOOL`, default `FALSE`.
    IS_ANNOTATION_PATTERN_AVAILABLE = 30118
    IS_CUSTOM_NAVIGATION_PATTERN_AVAILABLE = 30151
    IS_DOCK_PATTERN_AVAILABLE = 30027
    IS_DRAG_PATTERN_AVAILABLE = 30137
    IS_DROP_TARGET_PATTERN_AVAILABLE = 30141
    IS_EXPAND_COLLAPSE_PATTERN_AVAILABLE = 30028
    IS_GRID_ITEM_PATTERN_AVAILABLE = 30029
    IS_GRID_PATTERN_AVAILABLE = 30030
    IS_INVOKE_PATTERN_AVAILABLE = 30031
    IS_ITEM_CONTAINER_PATTERN_AVAILABLE = 30108
    IS_LEGACY_IACCESSIBLE_PATTERN_AVAILABLE = 30090
    IS_MULTIPLE_VIEW_PATTERN_AVAILABLE = 30032
    IS_OBJECT_MODEL_PATTERN_AVAILABLE = 30112
    IS_RANGE_VALUE_PATTERN_AVAILABLE = 30033
    IS_SCROLL_ITEM_PATTERN_AVAILABLE = 30035
    IS_SCROLL_PATTERN_AVAILABLE = 30034
    IS_SELECTION_ITEM_PATTERN_AVAILABLE = 30036
    IS_SELECTION_PATTERN_AVAILABLE = 30037
    IS_SELECTION_PATTERN2_AVAILABLE = 30168
    IS_SPREADSHEET_PATTERN_AVAILABLE = 30128
    IS_SPREADSHEET_ITEM_PATTERN_AVAILABLE = 30132
    IS_STYLES_PATTERN_AVAILABLE = 30127
    IS_SYNCHRONIZED_INPUT_PATTERN_AVAILABLE = 30110
    IS_TABLE_ITEM_PATTERN_AVAILABLE = 30039
    IS_TABLE_PATTERN_AVAILABLE = 30038
    IS_TEXT_CHILD_PATTERN_AVAILABLE = 30136
    IS_TEXT_EDIT_PATTERN_AVAILABLE = 30149
    IS_TEXT_PATTERN_AVAILABLE = 30040
    IS_TEXT_PATTERN2_AVAILABLE = 30119
    IS_TOGGLE_PATTERN_AVAILABLE = 30041
    IS_TRANSFORM_PATTERN_AVAILABLE = 30042
    IS_TRANSFORM_PATTERN2_AVAILABLE = 30134
    IS_VALUE_PATTERN_AVAILABLE = 30043
    IS_VIRTUALIZED_ITEM_PATTERN_AVAILABLE = 30109
    IS_WINDOW_PATTERN_AVAILABLE = 30044


class LegacyIAccessiblePropertyId(IntEnum):
    """LegacyIAccessible pattern property ids (`UIA_LegacyIAccessiblePattern_*PropertyId`).

    Pattern-specific, hence separate from `PropertyId`. Pass members to
    `Element.get_property()`.
    """

    CHILD_ID = 30091
    NAME = 30092
    VALUE = 30093
    DESCRIPTION = 30094
    ROLE = 30095
    STATE = 30096
    HELP = 30097
    KEYBOARD_SHORTCUT = 30098
    SELECTION = 30099
    DEFAULT_ACTION = 30100


class OrientationType(IntEnum):
    """Control orientation (`OrientationType`).

    Used by `juia.element.Element.orientation` for controls like
    scroll bars and sliders.
    """

    NONE = 0
    HORIZONTAL = 1
    VERTICAL = 2


class LiveSetting(IntEnum):
    """Politeness level for live-region change notifications (`LiveSetting`).

    Used by `juia.element.Element.live_setting` to indicate how
    aggressively an assistive technology client should notify the user of
    changes to a live region.
    """

    OFF = 0
    POLITE = 1
    ASSERTIVE = 2


class LandmarkType(IntEnum):
    """Landmark type identifiers (`UIA_LandmarkTypeIds_*`).

    Used by `juia.element.Element.landmark_type`. When the value
    is `CUSTOM`, use `juia.element.Element.localized_landmark_type`
    for a human-readable name.
    """

    CUSTOM = 80000
    FORM = 80001
    MAIN = 80002
    NAVIGATION = 80003
    SEARCH = 80004


class HeadingLevel(IntEnum):
    """Heading level of an element (`HeadingLevel`).

    Used by `juia.element.Element.heading_level`. `NONE` means the
    element is not a heading; `LEVEL1` through `LEVEL9` correspond to
    `<h1>` through `<h9>` in HTML.
    """

    NONE = 80050
    LEVEL1 = 80051
    LEVEL2 = 80052
    LEVEL3 = 80053
    LEVEL4 = 80054
    LEVEL5 = 80055
    LEVEL6 = 80056
    LEVEL7 = 80057
    LEVEL8 = 80058
    LEVEL9 = 80059


class AnnotationType(IntEnum):
    """Annotation type identifiers (`UIA_AnnotationTypeIds_*`).

    Used by `juia.element.Element.annotation_types` to describe the
    kind of annotations attached to a document element (spelling error, comment,
    footnote, etc.).
    """

    UNKNOWN = 60000
    SPELLING_ERROR = 60001
    GRAMMAR_ERROR = 60002
    COMMENT = 60003
    FORMULA_ERROR = 60004
    TRACK_CHANGES = 60005
    HEADER = 60006
    FOOTER = 60007
    HIGHLIGHTED = 60008
    ENDNOTE = 60009
    FOOTNOTE = 60010
    INSERTION_CHANGE = 60011
    DELETION_CHANGE = 60012
    MOVE_CHANGE = 60013
    FORMAT_CHANGE = 60014
    UNSYNCED_CHANGE = 60015
    EDITING_LOCKED_CHANGE = 60016
    EXTERNAL_CHANGE = 60017
    CONFLICTING_CHANGE = 60018
    AUTHOR = 60019
    ADVANCED_PROOFING_ISSUE = 60020
    DATA_VALIDATION_ERROR = 60021
    CIRCULAR_REFERENCE_ERROR = 60022
    MATHEMATICS = 60023


class FillType(IntEnum):
    """How a shape's interior is filled (`FillType`).

    Used by `juia.element.Element.fill_type`.
    """

    NONE = 0
    COLOR = 1
    GRADIENT = 2
    PICTURE = 3
    PATTERN = 4


class VisualEffects(IntFlag):
    """Visual effects applied to an element (`VisualEffects`).

    A bit field used by `juia.element.Element.visual_effects`.
    Members can be combined with `|`.
    """

    NONE = 0
    SHADOW = 0x1
    REFLECTION = 0x2
    GLOW = 0x4
    SOFT_EDGES = 0x8
    BEVEL = 0x10


class _PropertyConditionFlags(IntFlag):
    """Comparison flags for string property conditions in finder criteria.

    Members can be combined with bitwise OR.

    * `NONE` -- exact, case-sensitive equality (the default).
    * `IGNORE_CASE` -- case-insensitive equality.
    * `MATCH_SUBSTRING` -- substring match (Windows 10 1809+, Oct 2018).
    """

    NONE = 0
    IGNORE_CASE = 0x1
    MATCH_SUBSTRING = 0x2


class PatternId(IntEnum):
    """UIA control pattern identifiers (`UIA_*PatternId`).

    Mirrors the standard pattern ids. Custom patterns registered by
    third-party providers are not listed; ids not in this enum are omitted
    from supported-pattern listings.
    """

    INVOKE = 10000
    SELECTION = 10001
    VALUE = 10002
    RANGE_VALUE = 10003
    SCROLL = 10004
    EXPAND_COLLAPSE = 10005
    GRID = 10006
    GRID_ITEM = 10007
    MULTIPLE_VIEW = 10008
    WINDOW = 10009
    SELECTION_ITEM = 10010
    DOCK = 10011
    TABLE = 10012
    TABLE_ITEM = 10013
    TEXT = 10014
    TOGGLE = 10015
    TRANSFORM = 10016
    SCROLL_ITEM = 10017
    LEGACY_IACCESSIBLE = 10018
    ITEM_CONTAINER = 10019
    VIRTUALIZED_ITEM = 10020
    SYNCHRONIZED_INPUT = 10021
    OBJECT_MODEL = 10022
    ANNOTATION = 10023
    TEXT_PATTERN2 = 10024
    STYLES = 10025
    SPREADSHEET = 10026
    SPREADSHEET_ITEM = 10027
    TRANSFORM_PATTERN2 = 10028
    TEXT_CHILD = 10029
    DRAG = 10030
    DROP_TARGET = 10031
    TEXT_EDIT = 10032
    CUSTOM_NAVIGATION = 10033
    SELECTION_PATTERN2 = 10034

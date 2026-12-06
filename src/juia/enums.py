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
    are listed here. Compare :class:`ControlType` and :class:`Key`, which are
    full mirrors of their respective Win32 enums.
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


class ToggleState(IntEnum):
    """State of a toggleable control (``ToggleState_*``)."""

    OFF = 0
    ON = 1
    INDETERMINATE = 2


class Key(IntEnum):
    """Win32 virtual-key codes (``VK_*`` from ``winuser.h``).

    Used by the :mod:`juia.keyboard` module and :class:`KeySequence` builder.
    Values are the raw VK codes; aliases (``ENTER = RETURN``, ``CTRL = CONTROL``)
    are provided for ergonomics.
    """

    # Mouse buttons (rarely sent as keyboard input, but defined for completeness).
    LBUTTON = 0x01
    RBUTTON = 0x02
    CANCEL = 0x03
    MBUTTON = 0x04
    XBUTTON1 = 0x05
    XBUTTON2 = 0x06

    BACK = 0x08
    TAB = 0x09
    CLEAR = 0x0C
    RETURN = 0x0D
    ENTER = 0x0D  # alias of RETURN

    SHIFT = 0x10
    CONTROL = 0x11
    CTRL = 0x11  # alias of CONTROL
    MENU = 0x12  # Alt
    ALT = 0x12  # alias of MENU
    PAUSE = 0x13
    CAPITAL = 0x14
    CAPSLOCK = 0x14  # alias of CAPITAL
    KANA = 0x15
    HANGEUL = 0x15
    HANGUL = 0x15
    IME_ON = 0x16
    JUNJA = 0x17
    FINAL = 0x18
    HANJA = 0x19
    KANJI = 0x19
    IME_OFF = 0x1A
    ESCAPE = 0x1B
    ESC = 0x1B  # alias of ESCAPE
    CONVERT = 0x1C
    NONCONVERT = 0x1D
    ACCEPT = 0x1E
    MODECHANGE = 0x1F

    SPACE = 0x20
    PRIOR = 0x21
    PAGE_UP = 0x21  # alias of PRIOR
    NEXT = 0x22
    PAGE_DOWN = 0x22  # alias of NEXT
    END = 0x23
    HOME = 0x24
    LEFT = 0x25
    UP = 0x26
    RIGHT = 0x27
    DOWN = 0x28
    SELECT = 0x29
    PRINT = 0x2A
    EXECUTE = 0x2B
    SNAPSHOT = 0x2C
    PRINT_SCREEN = 0x2C  # alias of SNAPSHOT
    INSERT = 0x2D
    DELETE = 0x2E
    HELP = 0x2F

    # 0x30-0x39: digit keys '0'-'9' (use ord('0')..ord('9') directly).
    KEY_0 = 0x30
    KEY_1 = 0x31
    KEY_2 = 0x32
    KEY_3 = 0x33
    KEY_4 = 0x34
    KEY_5 = 0x35
    KEY_6 = 0x36
    KEY_7 = 0x37
    KEY_8 = 0x38
    KEY_9 = 0x39

    # 0x41-0x5A: letter keys 'A'-'Z' (use ord('A')..ord('Z') directly).
    KEY_A = 0x41
    KEY_B = 0x42
    KEY_C = 0x43
    KEY_D = 0x44
    KEY_E = 0x45
    KEY_F = 0x46
    KEY_G = 0x47
    KEY_H = 0x48
    KEY_I = 0x49
    KEY_J = 0x4A
    KEY_K = 0x4B
    KEY_L = 0x4C
    KEY_M = 0x4D
    KEY_N = 0x4E
    KEY_O = 0x4F
    KEY_P = 0x50
    KEY_Q = 0x51
    KEY_R = 0x52
    KEY_S = 0x53
    KEY_T = 0x54
    KEY_U = 0x55
    KEY_V = 0x56
    KEY_W = 0x57
    KEY_X = 0x58
    KEY_Y = 0x59
    KEY_Z = 0x5A

    LWIN = 0x5B
    RWIN = 0x5C
    APPS = 0x5D

    SLEEP = 0x5F

    NUMPAD0 = 0x60
    NUMPAD1 = 0x61
    NUMPAD2 = 0x62
    NUMPAD3 = 0x63
    NUMPAD4 = 0x64
    NUMPAD5 = 0x65
    NUMPAD6 = 0x66
    NUMPAD7 = 0x67
    NUMPAD8 = 0x68
    NUMPAD9 = 0x69
    MULTIPLY = 0x6A
    ADD = 0x6B
    SEPARATOR = 0x6C
    SUBTRACT = 0x6D
    DECIMAL = 0x6E
    DIVIDE = 0x6F

    F1 = 0x70
    F2 = 0x71
    F3 = 0x72
    F4 = 0x73
    F5 = 0x74
    F6 = 0x75
    F7 = 0x76
    F8 = 0x77
    F9 = 0x78
    F10 = 0x79
    F11 = 0x7A
    F12 = 0x7B
    F13 = 0x7C
    F14 = 0x7D
    F15 = 0x7E
    F16 = 0x7F
    F17 = 0x80
    F18 = 0x81
    F19 = 0x82
    F20 = 0x83
    F21 = 0x84
    F22 = 0x85
    F23 = 0x86
    F24 = 0x87

    NUMLOCK = 0x90
    SCROLL = 0x91
    SCROLLLOCK = 0x91  # alias of SCROLL

    LSHIFT = 0xA0
    RSHIFT = 0xA1
    LCONTROL = 0xA2
    LCTRL = 0xA2  # alias of LCONTROL
    RCONTROL = 0xA3
    RCTRL = 0xA3  # alias of RCONTROL
    LMENU = 0xA4
    LALT = 0xA4  # alias of LMENU
    RMENU = 0xA5
    RALT = 0xA5  # alias of RMENU

    BROWSER_BACK = 0xA6
    BROWSER_FORWARD = 0xA7
    BROWSER_REFRESH = 0xA8
    BROWSER_STOP = 0xA9
    BROWSER_SEARCH = 0xAA
    BROWSER_FAVORITES = 0xAB
    BROWSER_HOME = 0xAC

    VOLUME_MUTE = 0xAD
    VOLUME_DOWN = 0xAE
    VOLUME_UP = 0xAF
    MEDIA_NEXT_TRACK = 0xB0
    MEDIA_PREV_TRACK = 0xB1
    MEDIA_STOP = 0xB2
    MEDIA_PLAY_PAUSE = 0xB3
    LAUNCH_MAIL = 0xB4
    LAUNCH_MEDIA_SELECT = 0xB5
    LAUNCH_APP1 = 0xB6
    LAUNCH_APP2 = 0xB7

    OEM_1 = 0xBA  # ';:' on US keyboard
    OEM_PLUS = 0xBB  # '+'/'='
    OEM_COMMA = 0xBC  # ','
    OEM_MINUS = 0xBD  # '-'/'_'
    OEM_PERIOD = 0xBE  # '.'
    OEM_2 = 0xBF  # '/?'
    OEM_3 = 0xC0  # '`~'
    OEM_4 = 0xDB  # '[{'
    OEM_5 = 0xDC  # '\|'
    OEM_6 = 0xDD  # ']}'
    OEM_7 = 0xDE  # '\'"'
    OEM_8 = 0xDF
    OEM_102 = 0xE2  # '<>' or '\|' on non-US keyboards
    ICO_HELP = 0xE3
    ICO_00 = 0xE4
    PROCESSKEY = 0xE5
    ICO_CLEAR = 0xE6
    PACKET = 0xE7

    OEM_RESET = 0xE9
    OEM_JUMP = 0xEA
    OEM_PA1 = 0xEB
    OEM_PA2 = 0xEC
    OEM_PA3 = 0xED
    OEM_WSCTRL = 0xEE
    OEM_CUSEL = 0xEF
    OEM_ATTN = 0xF0
    OEM_FINISH = 0xF1
    OEM_COPY = 0xF2
    OEM_AUTO = 0xF3
    OEM_ENLW = 0xF4
    OEM_BACKTAB = 0xF5

    ATTN = 0xF6
    CRSEL = 0xF7
    EXSEL = 0xF8
    EREOF = 0xF9
    PLAY = 0xFA
    ZOOM = 0xFB
    NONAME = 0xFC
    PA1 = 0xFD
    OEM_CLEAR = 0xFE

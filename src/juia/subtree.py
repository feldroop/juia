"""Snapshotting and rendering of an element subtree (a debugging aid).

This is analogous to pywinauto's ``print_control_identifiers``. It is split into
three clearly separated concerns:

* :class:`TreeNode` -- a plain, immutable data structure describing a captured
  subtree (no COM, no live element references).
* :func:`collect_subtree` -- the *collection* step: walks the live UI Automation
  tree via the raw COM layer and produces a :class:`TreeNode`.
* :func:`render_subtree` -- the *rendering* step: a pure function turning a
  :class:`TreeNode` into an indented, human-readable string. No COM, no I/O.

:meth:`~juia.element.Element.print_subtree` ties collection, rendering and
output together.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from juia.enums import ControlType, PropertyId, TreeScope

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import TextIO

    from juia._com.uia import NativeElement, Uia

#: Default maximum depth to descend when collecting a subtree. ``None`` means no
#: limit (capture the entire subtree).
DEFAULT_MAX_DEPTH: int | None = None


@dataclass(frozen=True, slots=True)
class TreeNode:
    """A captured snapshot of one element and its descendants.

    The fields are the core identifiers read once at collection time; the node
    holds no live element reference, so it stays valid even if the UI changes.
    """

    name: str
    control_type: ControlType | None
    automation_id: str
    class_name: str
    children: tuple[TreeNode, ...] = field(default_factory=tuple)
    #: True if collection stopped here because ``max_depth`` was reached (there
    #: may be more descendants than are captured).
    truncated: bool = False


def collect_subtree(
    uia: Uia,
    native_element: NativeElement,
    *,
    max_depth: int | None = DEFAULT_MAX_DEPTH,
) -> TreeNode:
    """Walk the live tree beneath ``native_element`` and capture it as a :class:`TreeNode`.

    Descends at most ``max_depth`` levels below the root element; nodes at that
    depth are marked :attr:`TreeNode.truncated` if they still have children.
    ``max_depth=None`` (the default) captures the entire subtree.
    """
    return _collect(uia, native_element, depth=0, max_depth=max_depth)


def _collect(
    uia: Uia,
    native_element: NativeElement,
    *,
    depth: int,
    max_depth: int | None,
) -> TreeNode:
    from juia._com.uia import control_type_of

    name = str(uia.get_property(native_element, PropertyId.NAME))
    control_type = control_type_of(uia, native_element)
    automation_id = str(uia.get_property(native_element, PropertyId.AUTOMATION_ID))
    class_name = str(uia.get_property(native_element, PropertyId.CLASS_NAME))

    if max_depth is not None and depth >= max_depth:
        has_children = bool(uia.find_all(native_element, TreeScope.CHILDREN, uia.true_condition()))
        return TreeNode(
            name=name,
            control_type=control_type,
            automation_id=automation_id,
            class_name=class_name,
            truncated=has_children,
        )

    child_native_elements = uia.find_all(native_element, TreeScope.CHILDREN, uia.true_condition())
    children = tuple(
        _collect(uia, child_native_element, depth=depth + 1, max_depth=max_depth)
        for child_native_element in child_native_elements
    )
    return TreeNode(
        name=name,
        control_type=control_type,
        automation_id=automation_id,
        class_name=class_name,
        children=children,
    )


@dataclass(frozen=True, slots=True)
class _Glyphs:
    """The connector glyphs used to draw the tree."""

    last: str  # connector for the last child
    branch: str  # connector for a non-last child
    vertical: str  # continuation prefix under a non-last child
    blank: str  # continuation prefix under the last child


#: Pretty Unicode box-drawing connectors (the default).
_UNICODE_GLYPHS = _Glyphs(last="└─ ", branch="├─ ", vertical="│  ", blank="   ")
#: Plain-ASCII connectors, safe on any terminal encoding.
_ASCII_GLYPHS = _Glyphs(last="`- ", branch="|- ", vertical="|  ", blank="   ")


def render_subtree(node: TreeNode, *, ascii_only: bool = False) -> str:
    """Render a :class:`TreeNode` as an indented, human-readable string.

    Pure function: no COM access and no I/O. With ``ascii_only=True`` the tree is
    drawn with plain-ASCII connectors and any non-ASCII characters in element
    identifiers are escaped, so the result is safe to write to any output. The
    default uses pretty Unicode connectors and leaves identifiers untouched.
    """
    glyphs = _ASCII_GLYPHS if ascii_only else _UNICODE_GLYPHS
    lines: list[str] = []
    _render(
        node,
        prefix="",
        is_last=True,
        is_root=True,
        out=lines.append,
        glyphs=glyphs,
        ascii_only=ascii_only,
    )
    return "\n".join(lines)


def _render(
    node: TreeNode,
    *,
    prefix: str,
    is_last: bool,
    is_root: bool,
    out: Callable[[str], None],
    glyphs: _Glyphs,
    ascii_only: bool,
) -> None:
    if is_root:
        out(_format_node(node, ascii_only=ascii_only))
        child_prefix = ""
    else:
        connector = glyphs.last if is_last else glyphs.branch
        out(f"{prefix}{connector}{_format_node(node, ascii_only=ascii_only)}")
        child_prefix = prefix + (glyphs.blank if is_last else glyphs.vertical)

    for index, child in enumerate(node.children):
        _render(
            child,
            prefix=child_prefix,
            is_last=index == len(node.children) - 1,
            is_root=False,
            out=out,
            glyphs=glyphs,
            ascii_only=ascii_only,
        )


def _format_identifier(value: str, *, ascii_only: bool) -> str:
    """Render a string identifier, escaping non-ASCII when ``ascii_only``."""
    if ascii_only:
        # ``ascii()`` quotes like ``repr`` but guarantees a pure-ASCII result
        # (e.g. a zero-width space becomes ``\u200b``).
        return ascii(value)
    return repr(value)


def _format_node(node: TreeNode, *, ascii_only: bool) -> str:
    """Format a single node's identifiers as a one-line description."""
    control_type = node.control_type.name if node.control_type is not None else "UNKNOWN"
    parts = [control_type]

    identifiers: list[str] = []
    if node.name:
        identifiers.append(f"name={_format_identifier(node.name, ascii_only=ascii_only)}")
    if node.automation_id:
        identifiers.append(
            f"automation_id={_format_identifier(node.automation_id, ascii_only=ascii_only)}"
        )
    if node.class_name:
        identifiers.append(
            f"class_name={_format_identifier(node.class_name, ascii_only=ascii_only)}"
        )
    if identifiers:
        parts.append(f"({', '.join(identifiers)})")

    if node.truncated:
        parts.append("... (truncated: max_depth reached)")

    return " ".join(parts)


def write_subtree(node: TreeNode, stream: TextIO, *, ascii_only: bool = False) -> None:
    """Render ``node`` and write it to ``stream`` followed by a newline.

    In the default (pretty Unicode) mode this writes real UTF-8 to the stream's
    underlying binary buffer when available (e.g. ``sys.stdout.buffer``), so it
    prints correctly regardless of the console's codepage and without the caller
    reconfiguring anything. If the stream exposes no binary buffer, the text is
    encoded using the stream's own encoding with ``errors="backslashreplace"``
    (unrepresentable characters shown as ``\\uXXXX``) so it never raises.

    With ``ascii_only=True`` the output is already pure ASCII, so it is written
    directly.
    """
    text = render_subtree(node, ascii_only=ascii_only) + "\n"

    if ascii_only:
        stream.write(text)
        return

    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        buffer.write(text.encode("utf-8"))
        return

    encoding = getattr(stream, "encoding", None) or "utf-8"
    stream.write(text.encode(encoding, errors="backslashreplace").decode(encoding))

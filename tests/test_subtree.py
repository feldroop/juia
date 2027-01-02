"""Unit tests for subtree collection and rendering.

The renderer is a pure function tested on hand-built `TreeNode` trees; the
collector is tested against a fake Uia so no real GUI is required.
"""

import io

from juia import TreeNode, render_subtree, write_subtree
from juia.enums import ControlType, PropertyId, TreeScope
from juia.subtree import _collect_subtree

# -- Rendering (pure, no COM) -----------------------------------------------


def test_render_single_node() -> None:
    node = TreeNode(
        name="OK",
        control_type=ControlType.BUTTON,
        automation_id="okBtn",
        class_name="Button",
    )
    assert render_subtree(node) == "BUTTON (name='OK', automation_id='okBtn', class_name='Button')"


def test_render_omits_empty_identifiers() -> None:
    node = TreeNode(name="", control_type=ControlType.PANE, automation_id="", class_name="")
    assert render_subtree(node) == "PANE"


def test_render_unknown_control_type() -> None:
    node = TreeNode(name="x", control_type=None, automation_id="", class_name="")
    assert render_subtree(node) == "UNKNOWN (name='x')"


def test_render_truncated_marker() -> None:
    node = TreeNode(
        name="",
        control_type=ControlType.TREE,
        automation_id="",
        class_name="",
        truncated=True,
    )
    assert render_subtree(node) == "TREE ... (truncated: max_depth reached)"


def test_render_nested_tree_shape() -> None:
    tree = TreeNode(
        name="Win",
        control_type=ControlType.WINDOW,
        automation_id="",
        class_name="",
        children=(
            TreeNode(name="A", control_type=ControlType.BUTTON, automation_id="", class_name=""),
            TreeNode(
                name="G",
                control_type=ControlType.GROUP,
                automation_id="",
                class_name="",
                children=(
                    TreeNode(
                        name="B",
                        control_type=ControlType.EDIT,
                        automation_id="",
                        class_name="",
                    ),
                ),
            ),
        ),
    )
    # Default: pretty Unicode connectors.
    expected_unicode = "\n".join(
        [
            "WINDOW (name='Win')",
            "├─ BUTTON (name='A')",
            "└─ GROUP (name='G')",
            "   └─ EDIT (name='B')",
        ]
    )
    assert render_subtree(tree) == expected_unicode

    # ascii_only: plain-ASCII connectors.
    expected_ascii = "\n".join(
        [
            "WINDOW (name='Win')",
            "|- BUTTON (name='A')",
            "`- GROUP (name='G')",
            "   `- EDIT (name='B')",
        ]
    )
    assert render_subtree(tree, ascii_only=True) == expected_ascii


def test_render_default_keeps_printable_non_ascii() -> None:
    # A printable non-ASCII name (accented char). repr() keeps it literal.
    node = TreeNode(name="Café", control_type=ControlType.WINDOW, automation_id="", class_name="")
    rendered = render_subtree(node)
    assert "Café" in rendered
    assert not rendered.isascii()


def test_render_ascii_only_escapes_non_ascii_names() -> None:
    node = TreeNode(name="Café", control_type=ControlType.WINDOW, automation_id="", class_name="")
    ascii_rendered = render_subtree(node, ascii_only=True)
    assert "\\xe9" in ascii_rendered  # 'é' escaped
    assert ascii_rendered.isascii()


# -- Output (write_subtree) --------------------------------------------------


def test_write_subtree_ascii_to_text_stream() -> None:
    node = TreeNode(name="Café", control_type=ControlType.WINDOW, automation_id="", class_name="")
    stream = io.StringIO()
    write_subtree(node, stream, ascii_only=True)
    out = stream.getvalue()
    assert out.endswith("\n")
    assert out.isascii()


def test_write_subtree_unicode_uses_binary_buffer_on_cp1252_stream() -> None:
    # A text wrapper over a cp1252 buffer cannot encode a CJK character; writing
    # text directly would raise. write_subtree must route through the binary
    # buffer as UTF-8 and succeed.
    raw = io.BytesIO()
    text = io.TextIOWrapper(raw, encoding="cp1252")
    node = TreeNode(name="名前", control_type=ControlType.WINDOW, automation_id="", class_name="")
    write_subtree(node, text)  # default (unicode) mode; must not raise
    text.flush()
    assert "名前" in raw.getvalue().decode("utf-8")


def test_write_subtree_fallback_without_buffer_does_not_raise() -> None:
    # A StringIO has no .buffer; the fallback path must not raise (StringIO holds
    # any unicode, so it round-trips fine here).
    node = TreeNode(name="名前", control_type=ControlType.WINDOW, automation_id="", class_name="")
    stream = io.StringIO()
    write_subtree(node, stream)
    assert "名前" in stream.getvalue()


# -- Collection (fake Uia) --------------------------------------------------


class FakeNativeElement:
    """A fake native element: identifiers plus a list of child FakeNativeElements."""

    def __init__(
        self,
        name: str = "",
        control_type: ControlType | None = None,
        automation_id: str = "",
        class_name: str = "",
        children: list[FakeNativeElement] | None = None,
    ) -> None:
        self.props: dict[object, object] = {
            PropertyId.NAME: name,
            PropertyId.CONTROL_TYPE: int(control_type) if control_type is not None else 0,
            PropertyId.AUTOMATION_ID: automation_id,
            PropertyId.CLASS_NAME: class_name,
        }
        self.children = children or []


class FakeUia:
    """A fake Uia that walks FakeNativeElement trees via find_all(CHILDREN)."""

    def true_condition(self) -> object:
        return ("true",)

    def find_all(
        self, element: FakeNativeElement, scope: TreeScope, _condition: object
    ) -> list[FakeNativeElement]:
        assert scope is TreeScope.CHILDREN
        return element.children

    def get_property(self, element: FakeNativeElement, property_id: PropertyId) -> object:
        return element.props.get(property_id, 0)


def test_collect_captures_identifiers_and_nesting() -> None:
    root = FakeNativeElement(
        name="Win",
        control_type=ControlType.WINDOW,
        children=[
            FakeNativeElement(name="A", control_type=ControlType.BUTTON, automation_id="a"),
            FakeNativeElement(name="B", control_type=ControlType.EDIT, class_name="Edit"),
        ],
    )
    node = _collect_subtree(FakeUia(), root)  # ty: ignore[invalid-argument-type] - partial Uia test double
    assert node.name == "Win"
    assert node.control_type is ControlType.WINDOW
    assert [c.name for c in node.children] == ["A", "B"]
    assert node.children[0].automation_id == "a"
    assert node.children[1].class_name == "Edit"


def test_collect_respects_max_depth_and_marks_truncated() -> None:
    root = FakeNativeElement(
        name="root",
        control_type=ControlType.PANE,
        children=[FakeNativeElement(name="child", control_type=ControlType.BUTTON)],
    )
    node = _collect_subtree(FakeUia(), root, max_depth=0)  # ty: ignore[invalid-argument-type] - partial Uia test double
    # Depth 0 means the root itself is captured but not descended into.
    assert node.children == ()
    assert node.truncated is True


def test_collect_leaf_is_not_truncated_at_limit() -> None:
    root = FakeNativeElement(name="leaf", control_type=ControlType.BUTTON, children=[])
    node = _collect_subtree(FakeUia(), root, max_depth=0)  # ty: ignore[invalid-argument-type] - partial Uia test double
    assert node.truncated is False


def test_collect_unlimited_depth_captures_whole_tree() -> None:
    # A three-level tree; max_depth=None (the default) descends all the way.
    root = FakeNativeElement(
        name="root",
        control_type=ControlType.PANE,
        children=[
            FakeNativeElement(
                name="mid",
                control_type=ControlType.GROUP,
                children=[FakeNativeElement(name="leaf", control_type=ControlType.BUTTON)],
            )
        ],
    )
    node = _collect_subtree(FakeUia(), root)  # ty: ignore[invalid-argument-type] - partial Uia test double
    assert node.children[0].name == "mid"
    assert node.children[0].children[0].name == "leaf"
    assert node.truncated is False
    assert node.children[0].truncated is False
    assert node.children[0].children[0].truncated is False

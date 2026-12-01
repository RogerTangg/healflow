"""Offline unit tests for the AXTree pruning / serialization rules."""

import json
import os
from pathlib import Path
from typing import Any

from app.engine.axtree import distill_nodes

FIXTURES = Path(__file__).parent / "fixtures"


class Tree:
    """Tiny builder for CDP-shaped AX nodes."""

    def __init__(self) -> None:
        self.nodes: list[dict[str, Any]] = []
        self.bounds: dict[int, list[float]] = {}
        self._next = 0

    def add(
        self,
        role: str,
        name: str = "",
        children: list[str] | None = None,
        *,
        ignored: bool = False,
        value: str | None = None,
        props: dict[str, Any] | None = None,
        box: list[float] | None = None,
    ) -> str:
        self._next += 1
        node: dict[str, Any] = {
            "nodeId": str(self._next),
            "ignored": ignored,
            "role": {"type": "role", "value": role},
            "name": {"type": "computedString", "value": name},
            "childIds": children or [],
            "backendDOMNodeId": self._next,
            "properties": [{"name": k, "value": {"value": v}} for k, v in (props or {}).items()],
        }
        if value is not None:
            node["value"] = {"type": "string", "value": value}
        self.nodes.append(node)
        if box is not None:
            self.bounds[self._next] = box
        return node["nodeId"]

    def text(self, s: str) -> str:
        return self.add("StaticText", s, [self.add("InlineTextBox", s)])

    def root(self, *children: str, title: str = "Test") -> tuple[str, dict]:
        self.add("RootWebArea", title, list(children))
        # CDP lists the root first.
        self.nodes.insert(0, self.nodes.pop())
        return distill_nodes(self.nodes, self.bounds)


def test_text_children_of_interactive_nodes_are_deduplicated() -> None:
    t = Tree()
    text, refs = t.root(t.add("button", "Search", [t.text("Search")]))
    assert text.splitlines() == ['page "Test"', '  [1] button "Search"']
    assert refs[1].role == "button" and refs[1].name == "Search"


def test_layout_containers_are_flattened_and_ignored_nodes_bubble_up_children() -> None:
    t = Tree()
    btn = t.add("button", "Buy")
    wrapped = t.add("generic", "", [t.add("generic", "", [t.add("none", "", [btn], ignored=True)])])
    text, _ = t.root(wrapped)
    assert text.splitlines()[1:] == ['  [1] button "Buy"']


def test_hidden_and_zero_size_nodes_are_removed() -> None:
    t = Tree()
    hidden = t.add("button", "Hidden", ignored=True)
    # Its label text overflows with a real box, but must not leak out as text.
    zero = t.add("button", "Collapsed", [t.text("Collapsed")], box=[10, 10, 0, 0])
    visible = t.add("button", "Visible", box=[10, 10, 80, 20])
    # A 0-height wrapper (e.g. around floats) still shows its children.
    floats = t.add("generic", "", [t.add("link", "Floated")], box=[0, 0, 300, 0])
    text, refs = t.root(hidden, zero, visible, floats)
    assert "Hidden" not in text and "Collapsed" not in text
    assert [r.name for r in refs.values()] == ["Visible", "Floated"]


def test_empty_semantic_containers_are_dropped_but_meaningful_ones_kept() -> None:
    t = Tree()
    empty = t.add("article", "", [t.add("generic")])
    card = t.add(
        "article", "", [t.add("heading", "Mouse", [t.text("Mouse")]), t.text("$49"), t.add("button", "Add")]
    )
    text, _ = t.root(empty, card)
    assert text.splitlines()[1:] == [
        "  article",
        '    heading "Mouse"',
        '    text "$49"',
        '    [1] button "Add"',
    ]


def test_adjacent_text_runs_are_merged() -> None:
    t = Tree()
    text, _ = t.root(t.add("listitem", "", [t.text("Keyboards"), t.text("$120")]))
    assert '    text "Keyboards · $120"' in text.splitlines()


def test_label_text_next_to_its_control_is_dropped_and_select_options_inlined() -> None:
    t = Tree()
    popup = t.add(
        "MenuListPopup", "", [t.add("option", "All", props={"selected": True}), t.add("option", "Audio")]
    )
    combo = t.add("combobox", "Category", [popup], value="All")
    label = t.add("LabelText", "", [t.text("Category"), combo])
    text, refs = t.root(t.add("search", "", [label]))
    assert text.splitlines()[1:] == [
        "  search",
        '    [1] combobox "Category" (value="All", options=All | Audio)',
    ]
    assert refs[1].role == "combobox"


def test_form_state_is_rendered_and_defaults_omitted() -> None:
    t = Tree()
    text, _ = t.root(
        t.add("textbox", "Email", value="a@b.co", props={"required": True}),
        t.add("checkbox", "Remember me", props={"checked": "true"}),
        t.add("button", "Pay", props={"disabled": True, "focusable": True}),
        t.add("button", "Toggle", props={"pressed": "false"}),
    )
    assert text.splitlines()[1:] == [
        '  [1] textbox "Email" (value="a@b.co", required)',
        '  [2] checkbox "Remember me" (checked)',
        '  [3] button "Pay" (disabled)',
        '  [4] button "Toggle"',
    ]


def test_unnamed_button_takes_its_name_from_text_content() -> None:
    t = Tree()
    text, refs = t.root(t.add("button", "", [t.text("Go")]))
    assert refs[1].name == "Go"
    assert '  [1] button "Go"' in text


def test_refs_carry_viewport_bbox() -> None:
    t = Tree()
    btn = t.add("button", "Far", box=[100, 1500, 80, 30])
    _, refs = distill_nodes([t.nodes[0]], t.bounds, scroll=(0, 1000))  # single-node tree
    assert btn == "1"
    bbox = refs[1].bbox
    assert bbox is not None and (bbox.x, bbox.y, bbox.width, bbox.height) == (100, 500, 80, 30)


def test_sandbox_v2_golden_snapshot() -> None:
    """Real CDP capture of the sandbox V2 home page (hashed ids, 3 wrapper divs).

    Set UPDATE_GOLDEN=1 to regenerate the expected text after an intended change.
    """
    raw = json.loads((FIXTURES / "sandbox_v2_home.json").read_text())
    bounds = {int(k): v for k, v in raw["bounds"].items()}
    text, refs = distill_nodes(raw["nodes"], bounds, tuple(raw["scroll"]))

    golden = FIXTURES / "sandbox_v2_home.txt"
    if os.environ.get("UPDATE_GOLDEN"):
        golden.write_text(text + "\n")
    assert text + "\n" == golden.read_text()

    # Structural guarantees that must hold regardless of formatting tweaks.
    assert len(refs) == 22  # 3 version buttons, 3 links, search box + button, 2 selects, 12 add-to-cart
    assert "generic" not in text and "InlineTextBox" not in text and "css-" not in text
    assert sum(1 for r in refs.values() if r.name == "Add to Cart") == 12
    assert all(r.bbox is not None for r in refs.values())

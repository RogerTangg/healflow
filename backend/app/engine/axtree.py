"""AXTree distillation and ref_id indexing.

Pipeline
--------
1. Capture (one round-trip each, issued concurrently):
   - `Accessibility.getFullAXTree`  -> semantic tree (roles, names, states)
   - `DOMSnapshot.captureSnapshot`  -> layout bounds of *every* node at once
     (instead of one `DOM.getBoxModel` call per node)
   - `page.content()`               -> raw HTML, only for the token baseline
2. Prune (`distill_nodes`, a pure function so it is unit-testable offline).
3. Serialize to a compact indented text; every interactive node gets an
   incrementing `[ref_id]` that maps back to its `backendDOMNodeId`.
4. Act on a ref (`AXTreeSession.locate`) by resolving the backend node and
   tagging it, so the action still goes through Playwright's actionability
   checks (visible, enabled, stable, scrolled into view).

Example output::

    page "HealFlow Sandbox Shop"
      main
        heading "Products"
        search
          [4] textbox "Search products..." (value="")
          [5] button "Search"
        article
          heading "Wireless Mechanical Keyboard"
          text "Keyboards · $120"
          [8] button "Add to Cart"
"""

import asyncio
import contextlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from playwright.async_api import CDPSession, Error, Locator, Page
from pydantic import BaseModel

from app.core.tokens import count_tokens
from app.engine.browser import wait_for_dom_settle

# Roles a user (or the healer) can act on. Each one receives a ref_id.
INTERACTIVE_ROLES = frozenset(
    {
        "button", "link", "textbox", "searchbox", "combobox", "listbox", "checkbox", "radio",
        "switch", "slider", "spinbutton", "menuitem", "menuitemcheckbox", "menuitemradio", "tab",
        "treeitem",
    }
)  # fmt: skip

# Semantic containers kept as grouping context (e.g. which product card a
# button belongs to), but only when they still contain something.
CONTAINER_ROLES = frozenset(
    {
        "article", "banner", "main", "navigation", "search", "form", "dialog", "alertdialog",
        "region", "complementary", "contentinfo", "list", "listitem", "table", "row", "cell",
        "group", "status", "alert", "tablist", "menu", "menubar", "toolbar",
    }
)  # fmt: skip

# Leaf roles whose accessible name already says everything (headings, images).
NAMED_LEAF_ROLES = frozenset({"heading", "image", "img", "option"})

# Pure layout / rendering artefacts: never emitted. Their children are kept.
# (`InlineTextBox` duplicates its parent StaticText line by line.)
DROPPED_ROLES = frozenset({"InlineTextBox", "LineBreak"})

# Element-state properties worth showing to the LLM, and how to render them.
_STATE_PROPS = ("checked", "selected", "pressed", "expanded", "disabled", "required")

_MAX_TEXT = 160
_WS = re.compile(r"\s+")


class BoundingBox(BaseModel):
    """Viewport coordinates (CSS px) at capture time."""

    x: float
    y: float
    width: float
    height: float


class NodeMetadata(BaseModel):
    ref_id: int
    backend_node_id: int
    role: str
    name: str
    bbox: BoundingBox | None = None


class DistilledAXTree(BaseModel):
    url: str
    text: str
    refs: dict[int, NodeMetadata]
    raw_html_tokens: int
    axtree_tokens: int

    @property
    def compression_ratio(self) -> float:
        """Fraction of tokens removed vs. raw HTML (0.9 = 90% smaller)."""
        if self.raw_html_tokens == 0:
            return 0.0
        return 1 - self.axtree_tokens / self.raw_html_tokens


@dataclass
class _Node:
    """Intermediate pruned node; `role == "text"` marks a plain text run."""

    role: str
    name: str = ""
    props: dict[str, str] = field(default_factory=dict)
    children: list["_Node"] = field(default_factory=list)
    backend_id: int | None = None
    interactive: bool = False


# --------------------------------------------------------------------------- #
# Pruning
# --------------------------------------------------------------------------- #


def _clean(text: Any) -> str:
    s = _WS.sub(" ", str(text or "")).strip()
    return s if len(s) <= _MAX_TEXT else s[: _MAX_TEXT - 1] + "…"


def _ax_value(field_: Any) -> Any:
    return field_.get("value") if isinstance(field_, dict) else None


def _props(ax: Mapping[str, Any]) -> dict[str, Any]:
    return {p["name"]: _ax_value(p.get("value")) for p in ax.get("properties", [])}


def _state(role: str, ax: Mapping[str, Any]) -> dict[str, str]:
    """Only states that change what an action would do; defaults are omitted."""
    raw = _props(ax)
    out: dict[str, str] = {}
    if role in {"textbox", "searchbox", "combobox", "spinbutton", "slider"}:
        out["value"] = json.dumps(_clean(_ax_value(ax.get("value"))), ensure_ascii=False)
    for key in _STATE_PROPS:
        val = raw.get(key)
        if val in (True, "true", "mixed"):
            out[key] = "mixed" if val == "mixed" else ""
    return out


class _Pruner:
    def __init__(self, nodes: Sequence[Mapping[str, Any]], bounds: Mapping[int, Sequence[float]]) -> None:
        self._by_id = {n["nodeId"]: n for n in nodes}
        self._bounds = bounds
        self._root_id = nodes[0]["nodeId"] if nodes else None

    def run(self) -> tuple[str, list[_Node]]:
        if self._root_id is None:
            return "", []
        root = self._by_id[self._root_id]
        title = _clean(_ax_value(root.get("name")))
        return title, _merge_text(self._visit(self._root_id))

    def _zero_size(self, ax: Mapping[str, Any]) -> bool:
        box = self._bounds.get(ax.get("backendDOMNodeId", -1))
        return box is not None and (box[2] <= 0 or box[3] <= 0)

    def _visit(self, ax_id: str) -> list[_Node]:
        ax = self._by_id[ax_id]
        kids = [k for cid in ax.get("childIds", []) if cid in self._by_id for k in self._visit(cid)]

        role = str(_ax_value(ax.get("role")) or "")

        # Rule 1: ignored (aria-hidden, display:none, presentational) and
        # zero-size nodes vanish, but their surviving descendants bubble up
        # (a 0-height wrapper around floats still shows its content).
        # A zero-size *control* is unusable, so its label text goes with it.
        if ax.get("ignored") or self._zero_size(ax):
            return [] if role in INTERACTIVE_ROLES else kids

        name = _clean(_ax_value(ax.get("name")))

        # Rule 2: rendering artefacts are dropped with their whole subtree.
        if role in DROPPED_ROLES:
            return []

        if role == "StaticText":
            return [_Node("text", name)] if name else []

        backend_id = ax.get("backendDOMNodeId")

        # Rule 3: interactive nodes are always kept and indexed. Their text
        # children only repeat the accessible name, so only non-text
        # descendants survive (e.g. a link wrapping a button).
        if role in INTERACTIVE_ROLES:
            texts = [k.name for k in kids if k.role == "text"]
            node = _Node(
                role,
                name or _clean(" ".join(texts)),
                _state(role, ax),
                [k for k in kids if k.role not in {"text", "option"}],
                backend_id,
                interactive=True,
            )
            if role in {"combobox", "listbox"}:
                # Inline <select> options on one line instead of one line each.
                options = [o.name for o in _walk(kids) if o.role == "option"]
                if options:
                    node.props["options"] = " | ".join(options)
            return [node]

        # Rule 4: named leaves (headings, images) keep only their name.
        if role in NAMED_LEAF_ROLES:
            label = name or _clean(" ".join(k.name for k in kids if k.role == "text"))
            others = [k for k in kids if k.role != "text"]
            return ([_Node(role, label)] if label else []) + others

        # Rule 5: semantic containers survive only if they hold something.
        if role in CONTAINER_ROLES:
            kids = _merge_text(kids)
            if not kids and not name:
                return []
            return [_Node(role, name, children=kids)]

        # Rule 6: everything else (generic, none, LayoutTable*, LabelText,
        # paragraph, RootWebArea, ...) is flattened into its parent.
        return kids


def _walk(nodes: list[_Node]):
    for n in nodes:
        yield n
        yield from _walk(n.children)


def _merge_text(nodes: list[_Node]) -> list[_Node]:
    """Join adjacent text runs, then drop text that just repeats a neighbour's
    name (e.g. a <label> "Category" next to combobox "Category")."""
    merged: list[_Node] = []
    for n in nodes:
        if n.role == "text" and merged and merged[-1].role == "text":
            merged[-1] = _Node("text", f"{merged[-1].name} · {n.name}")
        else:
            merged.append(n)
    out: list[_Node] = []
    for i, n in enumerate(merged):
        if n.role == "text":
            neighbours = merged[max(i - 1, 0) : i] + merged[i + 1 : i + 2]
            if any(m.role != "text" and m.name == n.name for m in neighbours):
                continue
        out.append(n)
    return out


# --------------------------------------------------------------------------- #
# Serialization
# --------------------------------------------------------------------------- #


def _format_props(props: dict[str, str]) -> str:
    if not props:
        return ""
    # Boolean states render bare ("disabled"); valued ones as key=value.
    parts = [f"{k}={v}" if v else k for k, v in props.items()]
    return f" ({', '.join(parts)})"


def distill_nodes(
    nodes: Sequence[Mapping[str, Any]],
    bounds: Mapping[int, Sequence[float]],
    scroll: tuple[float, float] = (0.0, 0.0),
) -> tuple[str, dict[int, NodeMetadata]]:
    """Prune raw CDP AX nodes and serialize them.

    `bounds` maps backendDOMNodeId -> (x, y, w, h) in document coordinates;
    `scroll` converts them to viewport coordinates for highlighting.
    Returns the compact text and the ref_id -> metadata table.
    """
    title, top = _Pruner(nodes, bounds).run()
    lines: list[str] = [f"page {json.dumps(title, ensure_ascii=False)}"]
    refs: dict[int, NodeMetadata] = {}

    def emit(items: list[_Node], depth: int) -> None:
        pad = "  " * depth
        for n in items:
            if n.role == "text":
                lines.append(f"{pad}text {json.dumps(n.name, ensure_ascii=False)}")
                continue
            prefix = ""
            if n.interactive and n.backend_id is not None:
                ref = len(refs) + 1
                box = bounds.get(n.backend_id)
                refs[ref] = NodeMetadata(
                    ref_id=ref,
                    backend_node_id=n.backend_id,
                    role=n.role,
                    name=n.name,
                    bbox=BoundingBox(x=box[0] - scroll[0], y=box[1] - scroll[1], width=box[2], height=box[3])
                    if box
                    else None,
                )
                prefix = f"[{ref}] "
            label = f" {json.dumps(n.name, ensure_ascii=False)}" if n.name else ""
            lines.append(f"{pad}{prefix}{n.role}{label}{_format_props(n.props)}")
            emit(n.children, depth + 1)

    emit(top, 1)
    return "\n".join(lines), refs


def layout_bounds(snapshot: Mapping[str, Any]) -> tuple[dict[int, list[float]], tuple[float, float]]:
    """Extract backendNodeId -> bounds and the scroll offset from a DOMSnapshot."""
    doc = snapshot["documents"][0]
    backend_ids = doc["nodes"]["backendNodeId"]
    layout = doc["layout"]
    bounds = {backend_ids[idx]: box for idx, box in zip(layout["nodeIndex"], layout["bounds"], strict=True)}
    return bounds, (doc.get("scrollOffsetX", 0.0), doc.get("scrollOffsetY", 0.0))


# --------------------------------------------------------------------------- #
# Live page session
# --------------------------------------------------------------------------- #

REF_ATTR = "data-healflow-ref"

# Tags exactly one element: clears stale tags first so a ref never resolves
# to an element tagged by an earlier action. A node removed from the page can
# still be resolved by backendNodeId while JS holds it, hence `isConnected`.
_TAG_JS = f"""function(ref) {{
  const el = this.nodeType === 1 ? this : this.parentElement;
  if (!el || !el.isConnected) return false;
  el.ownerDocument.querySelectorAll('[{REF_ATTR}]').forEach(e => e.removeAttribute('{REF_ATTR}'));
  el.setAttribute('{REF_ATTR}', ref);
  return true;
}}"""


class StaleRefError(LookupError):
    """The ref_id is unknown or its DOM node no longer exists."""


class AXTreeSession:
    """Distills a live page and turns ref_ids back into actionable elements."""

    def __init__(self, page: Page, cdp: CDPSession) -> None:
        self.page = page
        self._cdp = cdp
        self.last: DistilledAXTree | None = None

    @classmethod
    async def create(cls, page: Page) -> "AXTreeSession":
        return cls(page, await page.context.new_cdp_session(page))

    async def distill(self, settle: bool = True) -> DistilledAXTree:
        if settle:
            await wait_for_dom_settle(self.page)
        ax, snapshot, html = await asyncio.gather(
            self._cdp.send("Accessibility.getFullAXTree"),
            self._cdp.send("DOMSnapshot.captureSnapshot", {"computedStyles": []}),
            self.page.content(),
        )
        bounds, scroll = layout_bounds(snapshot)
        text, refs = distill_nodes(ax["nodes"], bounds, scroll)
        # tiktoken is CPU-bound (and loads its vocab on first use): keep it off the event loop.
        raw_tokens, ax_tokens = await asyncio.gather(
            asyncio.to_thread(count_tokens, html), asyncio.to_thread(count_tokens, text)
        )
        self.last = DistilledAXTree(
            url=self.page.url, text=text, refs=refs, raw_html_tokens=raw_tokens, axtree_tokens=ax_tokens
        )
        return self.last

    async def locate(self, ref_id: int) -> Locator:
        """Return a Playwright Locator for a ref from the latest `distill()`."""
        meta = self.last.refs.get(ref_id) if self.last else None
        if meta is None:
            raise StaleRefError(f"unknown ref_id {ref_id}")
        try:
            resolved = await self._cdp.send("DOM.resolveNode", {"backendNodeId": meta.backend_node_id})
            object_id = resolved["object"]["objectId"]
            result = await self._cdp.send(
                "Runtime.callFunctionOn",
                {
                    "objectId": object_id,
                    "functionDeclaration": _TAG_JS,
                    "arguments": [{"value": str(ref_id)}],
                    "returnByValue": True,
                },
            )
            await self._cdp.send("Runtime.releaseObject", {"objectId": object_id})
        except Error as exc:
            raise StaleRefError(f"ref_id {ref_id} no longer in the DOM") from exc
        if result.get("exceptionDetails") or result.get("result", {}).get("value") is not True:
            raise StaleRefError(f"ref_id {ref_id} no longer in the DOM")
        return self.page.locator(f'[{REF_ATTR}="{ref_id}"]')

    async def close(self) -> None:
        with contextlib.suppress(Error):
            await self._cdp.detach()

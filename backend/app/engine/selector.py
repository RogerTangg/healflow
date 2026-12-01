"""Auto-Patch: derive a stable CSS selector for a healed element.

Candidates are tried in order of how well they survive future UI changes:

    1. [data-testid]       - written for automation, rarely changes
    2. #id                 - if unique on the page
    3. tag[aria-label]     - accessible name, tied to meaning
    4. semantic attributes - name / placeholder / href / title / alt / type+name
    5. structural path     - nth-of-type chain from the nearest unique-id
                             ancestor (last resort: breaks on layout changes)

A candidate is accepted only if it matches exactly one element on the page
*and* that element is the healed one. The `data-healflow-ref` tag used to
act on the element is never part of a selector.
"""

from dataclasses import dataclass

from playwright.async_api import Error, Locator

_GENERATE_JS = r"""(el) => {
  const doc = el.ownerDocument;
  const tag = el.tagName.toLowerCase();
  const esc = (v) => CSS.escape(v);
  // Attribute values are CSS strings: only backslash, quote and newlines need escaping.
  const str = (v) => '"' + v.replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\n/g, '\\a ') + '"';
  const attr = (name, v) => `[${name}=${str(v)}]`;
  const count = (sel) => { try { return doc.querySelectorAll(sel).length; } catch { return -1; } };
  const isUnique = (sel) => {
    try { const m = doc.querySelectorAll(sel); return m.length === 1 && m[0] === el; } catch { return false; }
  };

  const candidates = [];
  const testId = el.getAttribute('data-testid');
  if (testId) candidates.push(['data-testid', attr('data-testid', testId)]);
  if (el.id) candidates.push(['id', '#' + esc(el.id)]);
  const label = el.getAttribute('aria-label');
  if (label) candidates.push(['aria-label', tag + attr('aria-label', label)]);
  for (const name of ['name', 'placeholder', 'href', 'title', 'alt']) {
    const v = el.getAttribute(name);
    if (v) candidates.push(['attributes', tag + attr(name, v)]);
  }
  const type = el.getAttribute('type'), name = el.getAttribute('name');
  if (type && name) candidates.push(['attributes', tag + attr('type', type) + attr('name', name)]);

  for (const [strategy, selector] of candidates) {
    if (isUnique(selector)) return { strategy, selector };
  }

  // Structural fallback: walk up until an ancestor with a unique id anchors the path.
  const parts = [];
  for (let cur = el; cur && cur.nodeType === 1 && cur !== doc.documentElement; cur = cur.parentElement) {
    if (cur !== el && cur.id && count('#' + esc(cur.id)) === 1) {
      parts.unshift('#' + esc(cur.id));
      break;
    }
    let i = 1;
    for (let sib = cur.previousElementSibling; sib; sib = sib.previousElementSibling) {
      if (sib.tagName === cur.tagName) i++;
    }
    parts.unshift(`${cur.tagName.toLowerCase()}:nth-of-type(${i})`);
  }
  const path = parts.join(' > ');
  return isUnique(path) ? { strategy: 'structural', selector: path } : null;
}"""


@dataclass(frozen=True)
class SelectorChoice:
    selector: str
    strategy: str


async def generate_selector(locator: Locator) -> SelectorChoice | None:
    """Best stable selector for the (single) element behind `locator`, or None."""
    try:
        result = await locator.evaluate(_GENERATE_JS)
    except Error:
        return None
    if not result:
        return None
    return SelectorChoice(selector=result["selector"], strategy=result["strategy"])

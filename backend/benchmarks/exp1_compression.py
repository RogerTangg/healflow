"""Experiment 1 — context compression.

Token counts (tiktoken o200k_base) of three representations of the same page:

  raw_html      page.content(): what a naive agent would send
  cleaned_dom   body only; script/style/svg/comments removed; attributes cut to a
                semantic allow-list (id, name, type, role, href, aria-*, ...):
                a typical HTML-cleaning baseline used by LLM web agents
  axtree        HealFlow's distilled accessibility tree

Pages: four sandbox pages x three versions, plus three public pages. Public
pages change over time, so every row records when it was measured.

Usage (from backend/):  uv run --group bench python -m benchmarks.exp1_compression
"""

import asyncio
import csv
import json
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.tokens import ENCODING_NAME, count_tokens
from app.engine.axtree import AXTreeSession
from app.engine.browser import BrowserManager, wait_for_dom_settle
from benchmarks.common import SUMMARY, VERSIONS

PUBLIC_PAGES = {
    "Wikipedia (article)": "https://en.wikipedia.org/wiki/Web_accessibility",
    "GitHub (repository)": "https://github.com/microsoft/playwright",
    "Hacker News (front page)": "https://news.ycombinator.com/",
}

# Sandbox pages, with the cart pre-filled where the page needs it.
SANDBOX_PAGES = {
    "home": ("/", {}),
    "cart": ("/cart", {"p01": 1, "p05": 2}),
    "checkout": ("/checkout", {"p01": 1, "p05": 2}),
    "login": ("/login", {}),
}

_CLEAN_JS = """() => {
  const KEEP = new Set(['id', 'name', 'type', 'role', 'href', 'src', 'alt', 'title', 'placeholder',
                        'value', 'for', 'action', 'method', 'checked', 'disabled', 'selected', 'label']);
  const root = document.body.cloneNode(true);
  root.querySelectorAll('script, style, noscript, svg, iframe, template, link, meta, canvas, video, audio')
      .forEach((e) => e.remove());
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_COMMENT);
  const comments = [];
  while (walker.nextNode()) comments.push(walker.currentNode);
  comments.forEach((c) => c.remove());
  root.querySelectorAll('*').forEach((el) => {
    for (const a of [...el.attributes]) {
      if (!KEEP.has(a.name) && !a.name.startsWith('aria-')) el.removeAttribute(a.name);
    }
  });
  return root.outerHTML.replace(/\\s+/g, ' ').replace(/>\\s+</g, '><');
}"""

FIELDS = [
    "source", "page", "version", "url", "measured_at", "raw_html_tokens", "cleaned_dom_tokens",
    "axtree_tokens", "interactive_refs", "cleaned_reduction", "axtree_reduction", "tokenizer",
]  # fmt: skip


async def measure(page, label: str, source: str, version: str) -> dict:
    await wait_for_dom_settle(page)
    session = await AXTreeSession.create(page)
    tree = await session.distill()
    await session.close()
    cleaned = await page.evaluate(_CLEAN_JS)
    cleaned_tokens = await asyncio.to_thread(count_tokens, cleaned)
    row = {
        "source": source,
        "page": label,
        "version": version,
        "url": page.url,
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "raw_html_tokens": tree.raw_html_tokens,
        "cleaned_dom_tokens": cleaned_tokens,
        "axtree_tokens": tree.axtree_tokens,
        "interactive_refs": len(tree.refs),
        "cleaned_reduction": round(1 - cleaned_tokens / tree.raw_html_tokens, 4),
        "axtree_reduction": round(tree.compression_ratio, 4),
        "tokenizer": ENCODING_NAME,
    }
    print(
        f"{source:<8} {label:<26} {version:<3} raw {row['raw_html_tokens']:>7}  cleaned {cleaned_tokens:>7}"
        f"  axtree {tree.axtree_tokens:>6}  ({row['axtree_reduction']:.1%})",
        flush=True,
    )
    return row


async def main() -> None:
    settings = Settings()
    browser = BrowserManager(settings)
    await browser.start()
    rows: list[dict] = []
    try:
        for version in VERSIONS:
            for label, (path, cart) in SANDBOX_PAGES.items():
                async with browser.new_page() as page:
                    await page.goto(f"{settings.sandbox_url}/?version={version}")
                    state = json.dumps({"cart": cart, "user": None, "lastOrder": None})
                    await page.evaluate("(s) => sessionStorage.setItem('healflow-sandbox', s)", state)
                    await page.goto(f"{settings.sandbox_url}{path}?version={version}")
                    rows.append(await measure(page, label, "sandbox", version))
        for label, url in PUBLIC_PAGES.items():
            async with browser.new_page() as page:
                await page.goto(url, wait_until="load", timeout=45_000)
                await page.wait_for_timeout(1500)  # late client-side rendering
                rows.append(await measure(page, label, "public", "-"))
    finally:
        await browser.stop()

    SUMMARY.mkdir(parents=True, exist_ok=True)
    with (SUMMARY / "exp1_compression.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {SUMMARY / 'exp1_compression.csv'}")


if __name__ == "__main__":
    asyncio.run(main())

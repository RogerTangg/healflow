/**
 * Stylesheet generated at runtime from semantic class names, so the CSS keeps
 * working when V2 swaps every class for a hash (`.btn-add-cart` -> `.css-1k9x2a`).
 */
import { cls, VERSION } from "./version";

const RULES: Record<string, string> = {
  shell: "max-width:1080px;margin:0 auto;padding:0 20px 48px",
  header:
    "display:flex;align-items:center;gap:16px;padding:16px 0;border-bottom:1px solid #e5e7eb;margin-bottom:24px",
  "header-rev": "flex-direction:row-reverse",
  brand: "font-weight:700;font-size:20px;color:#111827;text-decoration:none;margin-right:auto",
  "brand-rev": "margin-right:0;margin-left:auto",
  "nav-link": "color:#374151;text-decoration:none;font-size:14px;padding:6px 10px;border-radius:6px",
  "cart-link": "background:#111827;color:#fff",
  "nav-bag": "background:#7c3aed;color:#fff",
  "cart-count": "display:inline-block;min-width:18px;margin-left:6px;font-weight:700",
  "user-badge": "font-size:13px;color:#047857",
  switcher:
    "position:fixed;top:10px;right:10px;display:flex;gap:4px;background:#fff;border:1px solid #d1d5db;border-radius:8px;padding:4px;font-size:12px;z-index:50;box-shadow:0 2px 8px rgba(0,0,0,.08)",
  "switcher-btn": "border:0;background:transparent;padding:4px 8px;border-radius:5px;cursor:pointer",
  "switcher-on": "background:#111827;color:#fff",
  toolbar: "display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end;margin-bottom:20px",
  field: "display:flex;flex-direction:column;gap:4px;font-size:13px;color:#4b5563",
  input: "padding:8px 10px;border:1px solid #d1d5db;border-radius:6px;font-size:14px;min-width:220px",
  btn: "padding:8px 14px;border:0;border-radius:6px;background:#2563eb;color:#fff;font-size:14px;cursor:pointer",
  "btn-secondary": "background:#e5e7eb;color:#111827",
  "btn-danger": "background:#fee2e2;color:#b91c1c",
  grid: "display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px",
  "product-card":
    "border:1px solid #e5e7eb;border-radius:10px;padding:16px;display:flex;flex-direction:column;gap:8px;background:#fff",
  "product-emoji": "font-size:40px",
  "product-name": "font-weight:600;color:#111827",
  "product-meta": "font-size:12px;color:#6b7280",
  "product-price": "font-size:18px;color:#111827",
  "btn-add-cart": "margin-top:auto",
  "buy-now": "margin-top:auto;background:#7c3aed",
  "page-title": "font-size:24px;margin:0 0 16px",
  "cart-top": "display:flex;justify-content:space-between;align-items:center;margin-bottom:16px",
  "cart-bottom": "display:flex;justify-content:flex-start;margin-top:24px",
  "cart-item":
    "display:flex;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid #f3f4f6",
  "cart-item-name": "flex:1",
  "qty-ctrl": "display:flex;align-items:center;gap:6px",
  "qty-btn": "width:28px;height:28px;padding:0",
  "qty-value": "min-width:24px;text-align:center",
  "cart-total": "font-size:18px;font-weight:700",
  "checkout-form": "display:flex;flex-direction:column;gap:14px;max-width:420px",
  "login-form": "display:flex;flex-direction:column;gap:14px;max-width:320px",
  "order-success": "padding:32px;border-radius:12px;background:#ecfdf5;color:#065f46",
  empty: "color:#6b7280",
};

export function injectStyles() {
  const css = [
    // padding-top keeps the fixed version switcher from covering the header nav.
    "body{margin:0;padding-top:44px;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f9fafb;color:#111827}",
    ...Object.entries(RULES).map(([name, body]) => `.${cls(name)}{${body}}`),
  ].join("\n");
  const el = document.createElement("style");
  el.dataset.version = VERSION;
  el.textContent = css;
  document.head.appendChild(el);
}

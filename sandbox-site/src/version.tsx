/**
 * Version switching ("chaos") layer for the sandbox site.
 *
 * Every element that an automation script might target gets its id / class
 * through `id()` / `cls()`, and its visible text through `t()`. The active
 * version (read from `?version=`) decides what those helpers return:
 *
 *  - v1  Baseline           semantic ids & classes, original copy.
 *  - v2  DOM & CSS refactor  ids & classes become hashes, buttons gain 3 extra
 *                            wrapper divs; copy is unchanged.
 *  - v3  UI/UX redesign      renamed ids & classes, new button copy, reordered
 *                            form fields and moved key buttons.
 *
 * V2 hashes are DETERMINISTIC (seeded FNV-1a), so a selector auto-patched on
 * V2 keeps working on the next V2 run — exactly like a real build whose CSS
 * module hashes only change on redeploy.
 */
import type { ReactNode } from "react";

export type Version = "v1" | "v2" | "v3";

export const VERSIONS: { key: Version; label: string }[] = [
  { key: "v1", label: "V1 Baseline" },
  { key: "v2", label: "V2 Refactor" },
  { key: "v3", label: "V3 Redesign" },
];

function readVersion(): Version {
  const v = new URLSearchParams(window.location.search).get("version");
  return v === "v2" || v === "v3" ? v : "v1";
}

/** Version is fixed for the lifetime of a page load; switching reloads. */
export const VERSION: Version = readVersion();

/** Query string to append to every internal link so the version survives navigation. */
export const VERSION_QS = `?version=${VERSION}`;

function fnv1a(input: string): string {
  let h = 0x811c9dc5;
  for (let i = 0; i < input.length; i++) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0).toString(36).padStart(7, "0").slice(-6);
}

/** V3 renames: a redesign ships with new, still-semantic names. */
const V3_NAMES: Record<string, string> = {
  "search-input": "site-search",
  "btn-search": "search-submit",
  "category-filter": "filter-category",
  "sort-select": "order-by",
  "product-card": "item-tile",
  "product-name": "item-title",
  "product-price": "item-cost",
  "btn-add-cart": "buy-now",
  "cart-link": "nav-bag",
  "cart-count": "bag-badge",
  "cart-item": "bag-row",
  "qty-inc": "amount-plus",
  "qty-dec": "amount-minus",
  "qty-value": "amount-value",
  "btn-remove": "row-delete",
  "cart-total": "bag-sum",
  "btn-checkout": "proceed-payment",
  "checkout-form": "payment-form",
  "input-name": "recipient-name",
  "input-email": "recipient-email",
  "input-address": "shipping-address",
  "btn-place-order": "confirm-purchase",
  "order-success": "purchase-complete",
  "order-id": "purchase-ref",
  "login-link": "nav-account",
  "input-username": "account-user",
  "input-password": "account-pass",
  "btn-login": "account-submit",
  "user-badge": "account-chip",
};

function resolveName(name: string, kind: "id" | "cls"): string {
  switch (VERSION) {
    case "v1":
      return name;
    case "v2":
      return kind === "id" ? `h-${fnv1a(`id:${name}`)}` : `css-${fnv1a(`cls:${name}`)}`;
    case "v3":
      return V3_NAMES[name] ?? name;
  }
}

/** Element id for the active version. */
export const id = (name: string) => resolveName(name, "id");

/** Class name(s) for the active version. Accepts several semantic names. */
export const cls = (...names: string[]) => names.map((n) => resolveName(n, "cls")).join(" ");

/** Copy that changes in the V3 redesign. V1 and V2 share the baseline text. */
const COPY: Record<string, [v1: string, v3: string]> = {
  searchPlaceholder: ["Search products...", "What are you looking for?"],
  searchButton: ["Search", "Find"],
  addToCart: ["Add to Cart", "Buy Now"],
  cart: ["Cart", "Bag"],
  checkout: ["Checkout", "Proceed to Payment"],
  remove: ["Remove", "Delete"],
  placeOrder: ["Place Order", "Confirm Purchase"],
  name: ["Full name", "Recipient name"],
  email: ["Email", "Email address"],
  address: ["Shipping address", "Delivery address"],
  login: ["Sign in", "Log in"],
  username: ["Username", "Account name"],
  password: ["Password", "Passcode"],
  category: ["Category", "Department"],
  sort: ["Sort by", "Order by"],
  increase: ["Increase quantity", "Add one"],
  decrease: ["Decrease quantity", "Remove one"],
};

export const t = (key: keyof typeof COPY) => (VERSION === "v3" ? COPY[key][1] : COPY[key][0]);

/**
 * V2 wraps interactive elements in 3 meaningless <div>s, which breaks any
 * structural CSS/XPath path (e.g. `.card > button`). Other versions render
 * children untouched.
 */
export function Wrap({ children }: { children: ReactNode }) {
  if (VERSION !== "v2") return <>{children}</>;
  return (
    <div className={`css-${fnv1a("w1")}`}>
      <div className={`css-${fnv1a("w2")}`}>
        <div className={`css-${fnv1a("w3")}`}>{children}</div>
      </div>
    </div>
  );
}

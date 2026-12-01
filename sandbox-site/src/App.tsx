/**
 * Sandbox e-commerce site used as the self-healing target.
 *
 * Every element an automation script may target gets its id / class through
 * `id()` / `cls()` and its copy through `t()` (see version.tsx), so the same
 * component tree renders as V1 (baseline), V2 (hashed DOM) or V3 (redesign).
 *
 * Deliberately NO stable `data-testid` attributes: they would survive every
 * version and make healing trivial.
 */
import { useState, type FormEvent } from "react";
import { Link, Route, Routes, useNavigate, useSearchParams } from "react-router-dom";
import { CATEGORIES, PRODUCTS, findProduct } from "./data";
import { useStore } from "./store";
import { VERSION, VERSIONS, VERSION_QS, Wrap, cls, id, t } from "./version";

const to = (path: string) => `${path}${VERSION_QS}`;
const money = (n: number) => `$${n}`;
/** Per-item ids keep the versioned prefix, e.g. `btn-add-cart-p01` / `h-1x9a2f-p01` / `buy-now-p01`. */
const itemId = (name: string, pid: string) => `${id(name)}-${pid}`;

function VersionSwitcher() {
  const go = (v: string) => {
    const qs = new URLSearchParams(window.location.search);
    qs.set("version", v);
    window.location.search = qs.toString();
  };
  return (
    <div className={cls("switcher")} role="group" aria-label="Site version">
      {VERSIONS.map((v) => (
        <button
          key={v.key}
          type="button"
          className={cls("switcher-btn", ...(v.key === VERSION ? ["switcher-on"] : []))}
          aria-pressed={v.key === VERSION}
          onClick={() => go(v.key)}
        >
          {v.label}
        </button>
      ))}
    </div>
  );
}

function Header() {
  const { cart, user } = useStore();
  const count = Object.values(cart).reduce((a, b) => a + b, 0);
  return (
    <header className={cls("header", ...(VERSION === "v3" ? ["header-rev"] : []))}>
      <Link to={to("/")} className={cls("brand", ...(VERSION === "v3" ? ["brand-rev"] : []))}>
        HealFlow Shop
      </Link>
      {user ? (
        <span id={id("user-badge")} className={cls("user-badge")}>
          Hi, {user}
        </span>
      ) : (
        <Link to={to("/login")} id={id("login-link")} className={cls("nav-link")}>
          {t("login")}
        </Link>
      )}
      <Link to={to("/cart")} id={id("cart-link")} className={cls("nav-link", "cart-link")}>
        {t("cart")}
        <span id={id("cart-count")} className={cls("cart-count")}>
          {count}
        </span>
      </Link>
    </header>
  );
}

type Sort = "featured" | "price-asc" | "price-desc";

function ProductList() {
  const { add } = useStore();
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const category = params.get("category") ?? "";
  const sort = (params.get("sort") ?? "featured") as Sort;
  const [draft, setDraft] = useState(q);

  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next);
  };

  const onSearch = (e: FormEvent) => {
    e.preventDefault();
    update("q", draft.trim());
  };

  const items = PRODUCTS.filter(
    (p) =>
      (!q || p.name.toLowerCase().includes(q.toLowerCase())) && (!category || p.category === category),
  ).sort((a, b) => (sort === "price-asc" ? a.price - b.price : sort === "price-desc" ? b.price - a.price : 0));

  return (
    <main>
      <h1 className={cls("page-title")}>Products</h1>
      <form className={cls("toolbar")} role="search" onSubmit={onSearch}>
        <input
          id={id("search-input")}
          className={cls("input")}
          type="text"
          placeholder={t("searchPlaceholder")}
          aria-label={t("searchPlaceholder")}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        <Wrap>
          <button id={id("btn-search")} className={cls("btn")} type="submit">
            {t("searchButton")}
          </button>
        </Wrap>
        <label className={cls("field")}>
          {t("category")}
          <select
            id={id("category-filter")}
            className={cls("input")}
            value={category}
            onChange={(e) => update("category", e.target.value)}
          >
            <option value="">All</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <label className={cls("field")}>
          {t("sort")}
          <select
            id={id("sort-select")}
            className={cls("input")}
            value={sort}
            onChange={(e) => update("sort", e.target.value === "featured" ? "" : e.target.value)}
          >
            <option value="featured">Featured</option>
            <option value="price-asc">Price: Low to High</option>
            <option value="price-desc">Price: High to Low</option>
          </select>
        </label>
      </form>

      {items.length === 0 ? (
        <p className={cls("empty")}>No products match your search.</p>
      ) : (
        <div className={cls("grid")}>
          {items.map((p) => (
            <article key={p.id} id={itemId("product-card", p.id)} className={cls("product-card")}>
              <span className={cls("product-emoji")} aria-hidden="true">
                {p.emoji}
              </span>
              <h2 className={cls("product-name")} style={{ fontSize: 16, margin: 0 }}>
                {p.name}
              </h2>
              <span className={cls("product-meta")}>{p.category}</span>
              <span className={cls("product-price")}>{money(p.price)}</span>
              <Wrap>
                <button
                  id={itemId("btn-add-cart", p.id)}
                  className={cls("btn", "btn-add-cart")}
                  type="button"
                  onClick={() => add(p.id)}
                >
                  {t("addToCart")}
                </button>
              </Wrap>
            </article>
          ))}
        </div>
      )}
    </main>
  );
}

function Login() {
  const { login } = useStore();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) return;
    login(username.trim());
    navigate(to("/"));
  };

  return (
    <main>
      <h1 className={cls("page-title")}>{t("login")}</h1>
      <form id={id("login-form")} className={cls("login-form")} onSubmit={onSubmit}>
        <label className={cls("field")}>
          {t("username")}
          <input
            id={id("input-username")}
            className={cls("input")}
            autoComplete="username"
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </label>
        <label className={cls("field")}>
          {t("password")}
          <input
            id={id("input-password")}
            className={cls("input")}
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <Wrap>
          <button id={id("btn-login")} className={cls("btn")} type="submit">
            {t("login")}
          </button>
        </Wrap>
      </form>
    </main>
  );
}

function Cart() {
  const { cart, setQty } = useStore();
  const navigate = useNavigate();
  const rows = Object.entries(cart).flatMap(([pid, qty]) => {
    const p = findProduct(pid);
    return p ? [{ p, qty }] : [];
  });
  const total = rows.reduce((sum, r) => sum + r.p.price * r.qty, 0);

  // V3 moves the key call-to-action from the top-right to the bottom-left.
  const checkout = rows.length > 0 && (
    <Wrap>
      <button
        id={id("btn-checkout")}
        className={cls("btn", "btn-checkout")}
        type="button"
        onClick={() => navigate(to("/checkout"))}
      >
        {t("checkout")}
      </button>
    </Wrap>
  );

  return (
    <main>
      <div className={cls("cart-top")}>
        <h1 className={cls("page-title")}>{t("cart")}</h1>
        {VERSION !== "v3" && checkout}
      </div>
      {rows.length === 0 ? (
        <p className={cls("empty")}>
          Your {t("cart").toLowerCase()} is empty. <Link to={to("/")}>Continue shopping</Link>
        </p>
      ) : (
        <>
          <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
            {rows.map(({ p, qty }) => (
              <li key={p.id} id={itemId("cart-item", p.id)} className={cls("cart-item")}>
                <span className={cls("cart-item-name")}>{p.name}</span>
                <span>{money(p.price)}</span>
                <span className={cls("qty-ctrl")}>
                  <button
                    id={itemId("qty-dec", p.id)}
                    className={cls("btn", "btn-secondary", "qty-btn")}
                    type="button"
                    aria-label={`${t("decrease")}: ${p.name}`}
                    onClick={() => setQty(p.id, qty - 1)}
                  >
                    −
                  </button>
                  <span id={itemId("qty-value", p.id)} className={cls("qty-value")}>
                    {qty}
                  </span>
                  <button
                    id={itemId("qty-inc", p.id)}
                    className={cls("btn", "btn-secondary", "qty-btn")}
                    type="button"
                    aria-label={`${t("increase")}: ${p.name}`}
                    onClick={() => setQty(p.id, qty + 1)}
                  >
                    +
                  </button>
                </span>
                <button
                  id={itemId("btn-remove", p.id)}
                  className={cls("btn", "btn-danger")}
                  type="button"
                  onClick={() => setQty(p.id, 0)}
                >
                  {t("remove")}
                </button>
              </li>
            ))}
          </ul>
          <p>
            Total: <span id={id("cart-total")} className={cls("cart-total")}>{money(total)}</span>
          </p>
          {VERSION === "v3" && <div className={cls("cart-bottom")}>{checkout}</div>}
        </>
      )}
    </main>
  );
}

type FieldKey = "name" | "email" | "address";

const FIELDS: Record<FieldKey, { idName: string; type: string; autoComplete: string }> = {
  name: { idName: "input-name", type: "text", autoComplete: "name" },
  email: { idName: "input-email", type: "email", autoComplete: "email" },
  address: { idName: "input-address", type: "text", autoComplete: "street-address" },
};

function Checkout() {
  const { cart, placeOrder } = useStore();
  const navigate = useNavigate();
  const [form, setForm] = useState<Record<FieldKey, string>>({ name: "", email: "", address: "" });

  const total = Object.entries(cart).reduce((sum, [pid, qty]) => sum + (findProduct(pid)?.price ?? 0) * qty, 0);
  // V3 reorders the form fields.
  const order: FieldKey[] = VERSION === "v3" ? ["address", "email", "name"] : ["name", "email", "address"];

  if (Object.keys(cart).length === 0) {
    return (
      <main>
        <p className={cls("empty")}>
          Nothing to check out. <Link to={to("/")}>Back to products</Link>
        </p>
      </main>
    );
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    placeOrder({ ...form, total });
    navigate(to("/success"));
  };

  return (
    <main>
      <h1 className={cls("page-title")}>{t("checkout")}</h1>
      <form id={id("checkout-form")} className={cls("checkout-form")} onSubmit={onSubmit}>
        {order.map((key) => (
          <label key={key} className={cls("field")}>
            {t(key)}
            <input
              id={id(FIELDS[key].idName)}
              className={cls("input")}
              type={FIELDS[key].type}
              autoComplete={FIELDS[key].autoComplete}
              required
              value={form[key]}
              onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
            />
          </label>
        ))}
        <p>
          Order total: <strong>{money(total)}</strong>
        </p>
        <Wrap>
          <button id={id("btn-place-order")} className={cls("btn")} type="submit">
            {t("placeOrder")}
          </button>
        </Wrap>
      </form>
    </main>
  );
}

function Success() {
  const { lastOrder } = useStore();
  return (
    <main>
      <section id={id("order-success")} className={cls("order-success")} role="status">
        <h1 style={{ marginTop: 0 }}>Order placed!</h1>
        {lastOrder ? (
          <p>
            Order number: <strong id={id("order-id")}>{lastOrder.orderId}</strong> · Total {money(lastOrder.total)}
          </p>
        ) : (
          <p>No recent order.</p>
        )}
        <Link to={to("/")}>Continue shopping</Link>
      </section>
    </main>
  );
}

export default function App() {
  return (
    <div className={cls("shell")}>
      <VersionSwitcher />
      <Header />
      <Routes>
        <Route path="/" element={<ProductList />} />
        <Route path="/login" element={<Login />} />
        <Route path="/cart" element={<Cart />} />
        <Route path="/checkout" element={<Checkout />} />
        <Route path="/success" element={<Success />} />
        <Route path="*" element={<ProductList />} />
      </Routes>
    </div>
  );
}

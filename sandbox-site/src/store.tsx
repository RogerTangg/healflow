/**
 * App state (cart, user, last order) persisted to sessionStorage.
 *
 * The same state is exposed read-only on `window.__sandbox` so benchmark
 * scripts can verify a task's END STATE (e.g. "cart contains p01", "order
 * placed") instead of trusting that an action merely did not throw. This is
 * the ground truth used for task success rate in the experiments.
 */
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { VERSION } from "./version";

export interface Order {
  orderId: string;
  items: Record<string, number>;
  name: string;
  email: string;
  address: string;
  total: number;
}

interface State {
  cart: Record<string, number>;
  user: string | null;
  lastOrder: Order | null;
}

interface Store extends State {
  add: (productId: string) => void;
  setQty: (productId: string, qty: number) => void;
  login: (user: string) => void;
  placeOrder: (o: Omit<Order, "orderId" | "items">) => Order;
}

const KEY = "healflow-sandbox";
const empty: State = { cart: {}, user: null, lastOrder: null };

function load(): State {
  try {
    return { ...empty, ...JSON.parse(sessionStorage.getItem(KEY) ?? "{}") };
  } catch {
    return empty;
  }
}

const Ctx = createContext<Store | null>(null);

declare global {
  interface Window {
    __sandbox?: State & { version: string };
  }
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>(load);

  useEffect(() => {
    sessionStorage.setItem(KEY, JSON.stringify(state));
    window.__sandbox = { ...state, version: VERSION };
  }, [state]);

  const store = useMemo<Store>(
    () => ({
      ...state,
      add: (pid) => setState((s) => ({ ...s, cart: { ...s.cart, [pid]: (s.cart[pid] ?? 0) + 1 } })),
      setQty: (pid, qty) =>
        setState((s) => {
          const cart = { ...s.cart };
          if (qty <= 0) delete cart[pid];
          else cart[pid] = qty;
          return { ...s, cart };
        }),
      login: (user) => setState((s) => ({ ...s, user })),
      placeOrder: (o) => {
        const order: Order = { ...o, orderId: `HF-${Date.now().toString(36).toUpperCase()}`, items: state.cart };
        setState((s) => ({ ...s, cart: {}, lastOrder: order }));
        return order;
      },
    }),
    [state],
  );

  return <Ctx.Provider value={store}>{children}</Ctx.Provider>;
}

export function useStore(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error("useStore outside StoreProvider");
  return s;
}

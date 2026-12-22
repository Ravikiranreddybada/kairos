import { useEffect, useState } from "react";

// A small hash router, no dependency needed.
//   #/                      overview
//   #/forecasts             forecast and model quality
//   #/inventory?view=order  reorder worklist (view: all | order | risk | healthy)
//   #/decisions             decision ledger
//   #/sku/S01/SKU011        one series in depth
//   #/copilot?q=...         chat, optionally asking q on arrival

export type Page = "overview" | "forecasts" | "inventory" | "decisions" | "copilot" | "sku" | "sign-in" | "upload" | "demo" | "sample" | "landing" | "not-found";

export interface Route {
  page: Page;
  store?: string;
  sku?: string;
  params: URLSearchParams;
}

const PAGES: Page[] = ["overview", "forecasts", "inventory", "decisions", "copilot", "sign-in", "upload", "demo", "sample"];

export function parse(hash: string): Route {
  if (!hash) return { page: "landing", params: new URLSearchParams() };
  const raw = hash.replace(/^#\/?/, "");
  const [path, query = ""] = raw.split("?");
  let parts: string[];
  try {
    parts = path.split("/").filter(Boolean).map(decodeURIComponent);
  } catch {
    return { page: "not-found", params: new URLSearchParams(query) };
  }
  const params = new URLSearchParams(query);
  const head = (parts[0] ?? "overview") as Page;
  if (head === "sku" && parts.length === 3) return { page: "sku", store: parts[1], sku: parts[2], params };
  return { page: parts.length <= 1 && PAGES.includes(head) ? head : "not-found", params };
}

export function hrefFor(page: Exclude<Page, "sku">, params?: Record<string, string>): string {
  const q = params ? `?${new URLSearchParams(params).toString()}` : "";
  return page === "overview" ? `#/${q}` : `#/${page}${q}`;
}

export const skuHref = (store: string, sku: string) => `#/sku/${encodeURIComponent(store)}/${encodeURIComponent(sku)}`;

export const askHref = (question: string) => hrefFor("copilot", { q: question });

export const storeForQuestion = (store: string) => /^S\d{2,5}$/i.test(store) ? store : `store: ${store}`;
export const skuForQuestion = (sku: string) => /^SKU\d{3,8}$/i.test(sku) ? sku : `SKU: ${sku}`;

export function go(href: string, { replace = false } = {}) {
  if (!replace) {
    window.location.hash = href;
  } else if (href !== window.location.hash) {
    history.replaceState(history.state, "", href);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }
}

export function useHashRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash));
  useEffect(() => {
    const onHash = () => {
      setRoute(parse(window.location.hash));
      document.getElementById("content")?.scrollTo({ top: 0 });
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  return route;
}

/** Bring a card on the current page into view. */
export function showSection(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

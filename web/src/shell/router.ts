import { useEffect, useState } from "react";

// A small hash router, no dependency needed.
//   #/                      overview
//   #/forecasts             forecast and model quality
//   #/inventory?view=order  reorder worklist (view: all | order | risk | healthy)
//   #/decisions             decision ledger
//   #/sku/S01/SKU011        one series in depth
//   #/copilot?q=...         chat, optionally asking q on arrival

export type Page = "overview" | "forecasts" | "inventory" | "decisions" | "copilot" | "sku";

export interface Route {
  page: Page;
  store?: string;
  sku?: string;
  params: URLSearchParams;
}

const PAGES: Page[] = ["overview", "forecasts", "inventory", "decisions", "copilot"];

export function parse(hash: string): Route {
  const raw = hash.replace(/^#\/?/, "");
  const [path, query = ""] = raw.split("?");
  const parts = path.split("/").filter(Boolean).map(decodeURIComponent);
  const params = new URLSearchParams(query);
  const head = (parts[0] ?? "overview") as Page;
  if (head === "sku" && parts[1] && parts[2]) return { page: "sku", store: parts[1].toUpperCase(), sku: parts[2].toUpperCase(), params };
  return { page: PAGES.includes(head) ? head : "overview", params };
}

export function hrefFor(page: Exclude<Page, "sku">, params?: Record<string, string>): string {
  const q = params ? `?${new URLSearchParams(params).toString()}` : "";
  return page === "overview" ? `#/${q}` : `#/${page}${q}`;
}

export const skuHref = (store: string, sku: string) => `#/sku/${encodeURIComponent(store)}/${encodeURIComponent(sku)}`;

export const askHref = (question: string) => hrefFor("copilot", { q: question });

export function go(href: string) {
  window.location.hash = href;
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

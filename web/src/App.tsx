import { useEffect, useState } from "react";
import { fetchWorklist } from "./api";
import { CopilotPage } from "./chat/CopilotPage";
import { Dashboard } from "./dashboard/Dashboard";
import { fetchChampion, storesOf } from "./dashboard/model";
import { DecisionsPage } from "./pages/DecisionsPage";
import { ForecastsPage } from "./pages/ForecastsPage";
import { InventoryPage, type View } from "./pages/InventoryPage";
import { SkuPage } from "./pages/SkuPage";
import { Shell } from "./shell/Shell";
import { go, hrefFor, useHashRoute } from "./shell/router";
import { useLoad } from "./shell/useLoad";

const DEFAULT_STORE = "S01";
const VIEWS: View[] = ["all", "order", "risk", "healthy"];

function initialStore(): string {
  try {
    return localStorage.getItem("kairos.store") || DEFAULT_STORE;
  } catch {
    return DEFAULT_STORE;
  }
}

const TITLES: Record<string, string> = {
  overview: "Overview",
  forecasts: "Forecasts",
  inventory: "Inventory",
  decisions: "Decisions",
  copilot: "Copilot",
};

export function App() {
  const route = useHashRoute();
  const [store, setStore] = useState(initialStore);
  const model = useLoad((s) => fetchChampion(s), []);
  const worklist = useLoad((s) => fetchWorklist(store, s), [store]);

  useEffect(() => {
    try {
      localStorage.setItem("kairos.store", store);
    } catch {
      // storage blocked: the choice lasts for this tab
    }
  }, [store]);

  // A SKU link for another store makes that store the one being planned.
  useEffect(() => {
    if (route.page === "sku" && route.store && route.store !== store) setStore(route.store);
  }, [route.page, route.store]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (route.page !== "sku") document.title = route.page === "copilot" ? "Copilot · Kairos" : `${TITLES[route.page]} · ${store} · Kairos`;
  }, [route.page, store]);

  const alerting = (worklist.data?.items ?? []).some((i) => i.stockout_probability >= 0.5);
  const view = (VIEWS as string[]).includes(route.params.get("view") ?? "") ? (route.params.get("view") as View) : "all";

  // Switching store on a SKU page keeps the SKU and moves to that store.
  const onStore = (s: string) => {
    setStore(s);
    if (route.page === "sku" && route.sku) go(`#/sku/${s}/${route.sku}`);
  };

  let page;
  switch (route.page) {
    case "copilot":
      page = <CopilotPage initialQuestion={route.params.get("q") ?? undefined} />;
      break;
    case "forecasts":
      page = <ForecastsPage store={store} model={model} focus={route.params.get("focus") ?? undefined} />;
      break;
    case "inventory":
      page = <InventoryPage store={store} view={view} onView={(v) => go(hrefFor("inventory", { view: v }))} />;
      break;
    case "decisions":
      page = <DecisionsPage store={store} />;
      break;
    case "sku":
      page = <SkuPage key={`${route.store}/${route.sku}`} store={route.store!} sku={route.sku!} />;
      break;
    default:
      page = <Dashboard store={store} model={model} worklist={worklist} />;
  }

  return (
    <Shell page={route.page} store={store} stores={storesOf(model.data)} onStore={onStore} model={model.data} alerting={alerting}>
      {page}
    </Shell>
  );
}

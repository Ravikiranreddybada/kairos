import { Currency } from "./currency";
import { useCallback, useEffect, useState } from "react";
import { fetchCatalog, fetchWorklist, signInFromAccount, signOut, type Session } from "./api";
import { CopilotPage } from "./chat/CopilotPage";
import { Dashboard } from "./dashboard/Dashboard";
import { fetchChampion, storesOf } from "./dashboard/model";
import { LandingPage } from "./pages/LandingPage";
import { UploadPage } from "./pages/UploadPage";
import { DecisionsPage } from "./pages/DecisionsPage";
import { ForecastsPage } from "./pages/ForecastsPage";
import { InventoryPage, type View } from "./pages/InventoryPage";
import { SkuPage } from "./pages/SkuPage";
import { SignIn } from "./shell/SignIn";
import { Shell } from "./shell/Shell";
import { go, hrefFor, skuHref, useHashRoute } from "./shell/router";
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
  "sign-in": "Sign in",
  upload: "Upload data",
  landing: "Inventory planning",
};

// Accounts without write access have nothing to do on the decisions page.
const afterSignIn = (user: Session) => hrefFor(user.scopes.length > 1 ? "decisions" : "overview");

export function App() {
  const route = useHashRoute();
  const [session, setSession] = useState<Session>();
  const [preferredStore, setStore] = useState(initialStore);
  const landing = route.page === "landing";
  // Restore an account session after a reload, and finish the return trip from Google.
  useEffect(() => {
    if (landing) return;
    signInFromAccount()
      .then((user) => {
        if (!user) return;
        setSession(user);
        if (window.location.hash.startsWith("#/sign-in")) go(afterSignIn(user));
      })
      .catch(() => undefined); // signed out, or the account service is unreachable: stay a guest
  }, [landing]);
  const model = useLoad((s) => fetchChampion(s), [session, landing], !landing);
  const catalog = useLoad(fetchCatalog, [session, landing], !landing);
  const stores = catalog.data?.stores.length ? catalog.data.stores.map(({ store_id }) => store_id) : storesOf(model.data);
  const store = route.store ?? (stores.length && !stores.includes(preferredStore) ? stores[0] : preferredStore);
  const worklist = useLoad((s) => fetchWorklist(store, s), [store, session, landing], !landing);
  const refreshCatalog = catalog.reload;
  const refreshModel = model.reload;
  const refreshWorklist = worklist.reload;
  const refreshWorkspace = useCallback(() => {
    refreshCatalog();
    refreshModel();
    refreshWorklist();
  }, [refreshCatalog, refreshModel, refreshWorklist]);

  useEffect(() => {
    if (route.store && stores.length && !stores.includes(route.store)) return;
    if (route.store) setStore(route.store);
    try {
      localStorage.setItem("kairos.store", store);
    } catch {
      // storage blocked: the choice lasts for this tab
    }
  }, [store, route.store, stores.length]);

  useEffect(() => {
    if (route.page !== "sku") document.title = route.page === "copilot" ? "Copilot · Kairos" : `${TITLES[route.page]} · ${store} · Kairos`;
  }, [route.page, store]);

  const alerting = (worklist.data?.total_at_risk ?? 0) > 0;
  const view = (VIEWS as string[]).includes(route.params.get("view") ?? "") ? (route.params.get("view") as View) : "all";

  // Switching store on a SKU page keeps the SKU and moves to that store.
  const onStore = (s: string) => {
    setStore(s);
    if (route.page === "sku" && route.sku) go(skuHref(s, route.sku));
  };

  if (landing) return <LandingPage />;

  let page;
  switch (route.page) {
    case "upload":
      page = session?.scopes.includes("admin") ? <UploadPage onDataChanged={refreshWorkspace} /> : <SignIn onSignIn={(user) => { setSession(user); if (!user.scopes.includes("admin")) go(afterSignIn(user)); }} />;
      break;
    case "sign-in":
      page = <SignIn onSignIn={(user) => { setSession(user); go(afterSignIn(user)); }} />;
      break;
    case "copilot":
      page = <CopilotPage stores={stores} store={store} defaultSku={worklist.data?.items[0]?.sku_id} privateSession={!!session} canPlan={session?.scopes.includes("plan") ?? false} initialQuestion={route.params.get("q") ?? undefined} />;
      break;
    case "forecasts":
      page = <ForecastsPage key={store} store={store} model={model} focus={route.params.get("focus") ?? undefined} />;
      break;
    case "inventory":
      page = <InventoryPage key={store} store={store} categories={[...new Set(catalog.data?.skus.map((sku) => sku.category))].sort()} view={view} onView={(v) => go(hrefFor("inventory", { view: v }))} />;
      break;
    case "decisions":
      page = <DecisionsPage store={store} session={session} />;
      break;
    case "sku":
      page = <SkuPage onPolicySaved={worklist.reload} key={`${route.store}/${route.sku}`} store={route.store!} sku={route.sku!} canPlan={session?.scopes.includes("plan") ?? false} />;
      break;
    default:
      page = <Dashboard store={store} model={model} worklist={worklist} />;
  }

  return (
    <Currency.Provider value={model.data?.currency ?? "USD"}>
      <Shell key={session ? JSON.stringify([session.tenant, session.subject, session.scopes]) : "guest"} page={route.page} store={store} stores={stores} onStore={onStore} model={model.data} alerting={alerting} session={session} onSignOut={() => { signOut(); setSession(undefined); go(hrefFor("sign-in")); }}>
      {page}
      </Shell>
    </Currency.Provider>
  );
}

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
import { go, hrefFor, parse, skuHref, useHashRoute } from "./shell/router";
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
  "not-found": "Page not found",
};

function workspacePage(page: string) {
  return !["landing", "sign-in", "not-found"].includes(page);
}

function afterSignIn(user: Session) {
  const next = parse(window.location.hash).params.get("next");
  if (next?.startsWith("#/") && workspacePage(parse(next).page)) return next;
  return hrefFor(user.scopes.some((scope) => ["plan", "approve", "admin"].includes(scope)) ? "decisions" : "overview");
}

export function App() {
  const route = useHashRoute();
  const [session, setSession] = useState<Session>();
  const [authError, setAuthError] = useState("");
  const [signingOut, setSigningOut] = useState(false);
  const [preferredStore, setStore] = useState(initialStore);
  const landing = route.page === "landing";
  const [restoring, setRestoring] = useState(true);
  const needsSession = workspacePage(route.page);
  const workspaceReady = needsSession && !!session;

  // Keep the workspace unmounted until the API accepts the restored session.
  useEffect(() => {
    if (landing) return;
    let current = true;
    signInFromAccount()
      .then((user) => {
        if (!current || !user) return;
        setSession(user);
        if (parse(window.location.hash).page === "sign-in") go(afterSignIn(user));
      })
      .catch(() => {
        if (current) setAuthError("Could not restore your account session. Try signing in again.");
      })
      .finally(() => {
        if (current) setRestoring(false);
      });
    return () => { current = false; };
  }, [landing]);

  useEffect(() => {
    if (!restoring && needsSession && !session) {
      go(hrefFor("sign-in", { next: window.location.hash }));
    }
  }, [restoring, needsSession, session, route]);

  useEffect(() => {
    const expire = () => {
      setSession(undefined);
      setAuthError("Your workspace session expired. Sign in again.");
    };
    window.addEventListener("kairos:session-expired", expire);
    return () => window.removeEventListener("kairos:session-expired", expire);
  }, []);

  const model = useLoad((s) => fetchChampion(s), [session], workspaceReady);
  const catalog = useLoad(fetchCatalog, [session], workspaceReady);
  const stores = catalog.data?.stores.length ? catalog.data.stores.map(({ store_id }) => store_id) : storesOf(model.data);
  const store = route.store ?? (stores.length && !stores.includes(preferredStore) ? stores[0] : preferredStore);
  const worklist = useLoad((s) => fetchWorklist(store, s), [store, session], workspaceReady);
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

  async function leaveAccount() {
    if (signingOut) return;
    setSigningOut(true);
    setAuthError("");
    try {
      await signOut();
      setSession(undefined);
      go(hrefFor("sign-in"));
    } catch {
      setAuthError("Could not sign out. Check your connection and try again.");
    } finally {
      setSigningOut(false);
    }
  }

  if (landing) return <LandingPage />;

  if (!session && restoring) return <main className="p-6" role="status">Checking your session…</main>;

  if (route.page === "sign-in" || (needsSession && !session)) {
    return (
      <main className="h-full overflow-y-auto bg-frame px-5 py-4 text-text">
        <a className="text-blue-deep underline" href="/">Kairos home</a>
        <div className="mx-auto max-w-lg">
          {authError && <p role="alert" className="mt-4 text-sm text-red">{authError}</p>}
          <SignIn onSignIn={(user) => {
            setAuthError("");
            setSession(user);
            go(afterSignIn(user));
          }} />
        </div>
      </main>
    );
  }

  if (route.page === "not-found") {
    return <main className="mx-auto my-12 max-w-lg rounded-2xl bg-card p-6">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <a className="mt-4 inline-block text-blue-deep underline" href={hrefFor("overview")}>Go to Overview</a>
    </main>;
  }

  let page;
  switch (route.page) {
    case "upload":
      page = session?.scopes.includes("admin") ? <UploadPage onDataChanged={refreshWorkspace} />
        : <p role="alert" className="p-4">Upload requires workspace admin access.</p>;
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
      page = <SkuPage onPolicySaved={worklist.reload} key={`${route.store}/${route.sku}`} store={route.store!} sku={route.sku!} signedIn={!!session} canPlan={session?.scopes.includes("plan") ?? false} />;
      break;
    default:
      page = <Dashboard store={store} model={model} worklist={worklist} />;
  }

  return (
    <Currency.Provider value={model.data?.currency ?? "USD"}>
      <Shell key={session ? JSON.stringify([session.tenant, session.subject, session.scopes]) : "guest"} page={route.page} store={store} stores={stores} onStore={onStore} model={model.data} alerting={alerting} session={session} onSignOut={() => void leaveAccount()}>
        {authError && <p role="alert" className="mb-3 text-sm text-red">{authError}</p>}
        {page}
      </Shell>
    </Currency.Provider>
  );
}

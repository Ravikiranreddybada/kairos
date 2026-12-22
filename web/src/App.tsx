import { Currency } from "./currency";
import { useCallback, useEffect, useState } from "react";
import { fetchCatalog, fetchWorklist, fetchWorkspaceStatus, signInFromAccount, signOut, switchSample, type Session } from "./api";
import { CopilotPage } from "./chat/CopilotPage";
import { Dashboard } from "./dashboard/Dashboard";
import { fetchChampion, storesOf } from "./dashboard/model";
import { LandingPage } from "./pages/LandingPage";
import { WorkspaceSetup } from "./pages/WorkspaceSetup";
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
  demo: "Sample workspace",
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
  const enteringDemo = route.page === "demo";
  const [switchError, setSwitchError] = useState("");
  const [switchAttempt, retrySwitch] = useState(0);
  const privateWorkspace = !!session?.workspace && !session.demo;
  const needsWorkspace = privateWorkspace && !session?.workspace?.name;
  const workspaceStatus = useLoad(fetchWorkspaceStatus, [session], privateWorkspace && !needsWorkspace);
  const workspaceReady = needsSession && !!session && !enteringDemo
    && (!privateWorkspace || (route.page !== "upload" && Boolean(workspaceStatus.data?.forecast_ready)));

  useEffect(() => {
    if (!session || !enteringDemo || session.demo) return;
    const ctrl = new AbortController();
    setSwitchError("");
    switchSample(true, ctrl.signal).then((sample) => {
      setSession(sample);
      go(hrefFor("overview"));
    }).catch((error: Error) => {
      if (!ctrl.signal.aborted) setSwitchError(error.message);
    });
    return () => ctrl.abort();
  }, [session, enteringDemo, switchAttempt]);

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
  const trainedStores = storesOf(model.data);
  const stores = trainedStores.length ? trainedStores : (catalog.data?.stores ?? []).map(({ store_id }) => store_id);
  const store = route.store ?? (stores.length && !stores.includes(preferredStore) ? stores[0] : preferredStore);
  const worklist = useLoad((s) => fetchWorklist(store, s), [store, session], workspaceReady && stores.length > 0);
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

  async function leaveSample() {
    setSwitchError("");
    try {
      setSession(await switchSample(false));
      go(hrefFor("overview"));
    } catch (err) {
      setSwitchError((err as Error).message);
    }
  }

  const refreshStatus = workspaceStatus.reload;
  const forecastPublished = useCallback(() => {
    refreshStatus();
    refreshWorkspace();
    go(hrefFor("forecasts"));
  }, [refreshStatus, refreshWorkspace]);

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

  if (enteringDemo && !session?.demo) {
    return <main className="mx-auto mt-12 max-w-lg rounded-2xl bg-card p-6">
      <h1 className="text-2xl font-semibold">Sample workspace</h1>
      {switchError ? <div className="mt-3 space-y-3 text-sm">
        <p role="alert">{switchError}</p>
        {session?.sample_available && <button type="button" onClick={() => retrySwitch((n) => n + 1)} className="text-blue-deep underline">Try again</button>}
        <a href={hrefFor("overview")} className="block text-blue-deep underline">Go to my workspace</a>
      </div> : <p role="status" className="mt-3">Opening sample data…</p>}
    </main>;
  }

  if (needsWorkspace && session) {
    return <WorkspaceSetup authError={authError} sampleAvailable={session.sample_available} onSignOut={() => void leaveAccount()} onCreated={(user) => {
      setSession(user);
      go(hrefFor("upload"));
    }} />;
  }

  if (privateWorkspace && !workspaceStatus.data) {
    return <main className="mx-auto mt-12 max-w-lg rounded-2xl bg-card p-6">
      <h1 className="text-2xl font-semibold">{session?.workspace?.name}</h1>
      {workspaceStatus.error ? <>
        <p role="alert" className="mt-3 text-red">{workspaceStatus.error}</p>
        <button type="button" onClick={refreshStatus} className="mt-3 text-blue-deep underline">Retry workspace status</button>
      </> : <p role="status" className="mt-3">Checking your planning data…</p>}
    </main>;
  }

  if (privateWorkspace && (route.page === "upload" || !workspaceStatus.data?.forecast_ready)) {
    return <main className="h-full overflow-y-auto bg-frame px-5 text-text sm:px-10">
      <div className="mx-auto max-w-4xl">
        <header className="mb-8 flex flex-wrap items-center justify-between gap-4 border-b border-line-2 py-5">
          <span className="font-semibold">{session?.workspace?.name}</span>
          <nav aria-label="Workspace" className="flex flex-wrap gap-4 text-sm text-blue-deep">
            {workspaceStatus.data?.forecast_ready && <a className="underline" href={hrefFor("forecasts")}>Forecasts</a>}
            {session?.sample_available && <a className="underline" href={hrefFor("demo")}>Explore sample data</a>}
            <button type="button" className="underline" onClick={() => void leaveAccount()}>Sign out</button>
          </nav>
        </header>
        {authError && <p role="alert" className="mb-4 text-sm text-red">{authError}</p>}
        <UploadPage key={session?.tenant} status={workspaceStatus.data} onDataChanged={refreshWorkspace} onPublished={forecastPublished} />
      </div>
    </main>;
  }

  if (privateWorkspace && workspaceReady && route.page !== "upload" && !model.data) {
    return <main className="mx-auto mt-12 max-w-lg rounded-2xl bg-card p-6">
      <h1 className="text-2xl font-semibold">{session?.workspace?.name}</h1>
      {model.error ? <>
        <p role="alert" className="mt-3 text-red">{model.error}</p>
        <button type="button" onClick={refreshModel} className="mt-3 text-blue-deep underline">Retry forecasts</button>
      </> : <p role="status" className="mt-3">Loading your forecasts…</p>}
    </main>;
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
      page = session?.scopes.includes("admin") ? <UploadPage onDataChanged={refreshWorkspace} onPublished={refreshWorkspace} />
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
        {session?.demo ? <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-blue-soft px-4 py-2 text-sm">
          <p><strong>Sample workspace.</strong> Forecasts use synthetic retail data.</p>
          <button type="button" onClick={() => void leaveSample()} className="text-blue-deep underline">Back to my workspace</button>
        </div> : session?.workspace?.name && <p className="px-4 py-2 text-sm font-medium">{session.workspace.name}</p>}
        {(authError || switchError) && <p role="alert" className="mb-3 text-sm text-red">{authError || switchError}</p>}
        {page}
      </Shell>
    </Currency.Provider>
  );
}

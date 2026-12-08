import { useEffect, useState } from "react";
import { fetchWorklist } from "./api";
import { CopilotPage } from "./chat/CopilotPage";
import { Dashboard } from "./dashboard/Dashboard";
import { fetchChampion, storesOf } from "./dashboard/model";
import { Shell } from "./shell/Shell";
import { useHashRoute } from "./shell/router";
import { useLoad } from "./shell/useLoad";

const DEFAULT_STORE = "S01";

function initialStore(): string {
  try {
    return localStorage.getItem("kairos.store") || DEFAULT_STORE;
  } catch {
    return DEFAULT_STORE;
  }
}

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

  useEffect(() => {
    document.title = route === "copilot" ? "Copilot · Kairos" : `Overview · ${store} · Kairos`;
  }, [route, store]);

  const alerting = (worklist.data?.items ?? []).some((i) => i.stockout_probability >= 0.5);

  return (
    <Shell route={route} store={store} stores={storesOf(model.data)} onStore={setStore} model={model.data} alerting={alerting}>
      {route === "copilot" ? <CopilotPage /> : <Dashboard store={store} model={model} worklist={worklist} />}
    </Shell>
  );
}

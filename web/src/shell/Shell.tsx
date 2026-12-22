import type { Session } from "../api";
import { useEffect, useRef, type ReactNode } from "react";
import type { ChampionModel } from "../dashboard/model";
import { isoDay } from "../dashboard/format";
import { Rail } from "./Rail";
import type { Page } from "./router";
import { useTheme } from "./theme";
import { TopBar } from "./TopBar";

interface Props {
  page: Page;
  store: string;
  stores: string[];
  onStore: (s: string) => void;
  model?: ChampionModel;
  modelLoading: boolean;
  alerting: boolean;
  session?: Session;
  onSignOut: () => void;
  children: ReactNode;
}

/** Says so when the data behind the forecast is more than a week old. */
function StaleData({ end, loading }: { end?: string; loading: boolean }) {
  if (!end) return <p role="status" className="mb-3 min-h-[54px] px-4 py-2 text-[13px] text-text-2 sm:min-h-[36px]">
    {loading ? "Loading forecast data…" : "Forecast date unavailable."}
  </p>;
  const days = Math.floor((Date.now() - isoDay(end).getTime()) / 86_400_000);
  const date = isoDay(end).toLocaleDateString(undefined, { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
  return (
    <p role="status" className={`mb-3 min-h-[54px] rounded-2xl px-4 sm:min-h-[36px] py-2 text-[13px] ${days > 7 ? "bg-amber-soft text-text" : "text-text-2"}`}>
      Forecast data as of {date}.{days > 7 && ` Data is ${days} days old. Forecasts and order advice are out of date.`}
    </p>
  );
}

/** App frame: top bar, icon rail, and a scrolling content area that pages render into. */
export function Shell({ page, store, stores, onStore, model, modelLoading, alerting, session, onSignOut, children }: Props) {
  const [theme, setTheme] = useTheme();
  const main = useRef<HTMLElement>(null);
  const previousPage = useRef(page);
  useEffect(() => {
    if (previousPage.current !== page) main.current?.focus({ preventScroll: true });
    previousPage.current = page;
  }, [page]);
  return (
    <div className="flex h-full flex-col bg-frame px-3 pt-3 font-ui text-text sm:px-4 sm:pt-4 lg:px-5 lg:pt-5">
      <a href="#content" onClick={(e) => { e.preventDefault(); document.getElementById("content")?.focus(); }} className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:rounded-xl focus:bg-card focus:px-4 focus:py-2">Skip to content</a>
      <TopBar
        page={page}
        store={store}
        stores={stores}
        onStore={onStore}
        model={model}
        modelLoading={modelLoading}
        alerting={alerting}
        theme={theme}
        onTheme={setTheme}
        session={session}
        onSignOut={onSignOut}
      />
      <div className="flex min-h-0 flex-1 gap-6 pt-3 lg:pt-5">
        <Rail page={page} theme={theme} onTheme={setTheme} />
        <main ref={main} id="content" tabIndex={-1} className={`min-w-0 flex-1 overflow-y-auto pb-5 [scrollbar-gutter:stable] [overflow-anchor:none] ${page === "copilot" ? "flex flex-col" : ""}`}>
          <StaleData end={model?.data?.end} loading={modelLoading} />
          {children}
        </main>
      </div>
    </div>
  );
}

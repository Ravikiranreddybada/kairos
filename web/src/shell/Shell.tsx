import type { ReactNode } from "react";
import type { ChampionModel } from "../dashboard/model";
import { isoDay, fmtDay } from "../dashboard/format";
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
  alerting: boolean;
  children: ReactNode;
}

/** Says so when the data behind the forecast is more than a week old. */
function StaleData({ end }: { end?: string }) {
  if (!end) return null;
  const days = Math.floor((Date.now() - isoDay(end).getTime()) / 86_400_000);
  if (days <= 7) return null;
  return (
    <p role="status" className="mb-3 rounded-2xl bg-amber-soft px-4 py-3 text-[13px] text-text">
      Data stops at {fmtDay(isoDay(end))}, {days} days ago. Forecasts and order advice are out of date.
    </p>
  );
}

/** App frame: top bar, icon rail, and a scrolling content area that pages render into. */
export function Shell({ page, store, stores, onStore, model, alerting, children }: Props) {
  const [theme, setTheme] = useTheme();
  return (
    <div className="flex h-full flex-col bg-frame px-3 pt-3 font-ui text-text sm:px-4 sm:pt-4 lg:px-5 lg:pt-5">
      <TopBar
        page={page}
        store={store}
        stores={stores}
        onStore={onStore}
        model={model}
        alerting={alerting}
        theme={theme}
        onTheme={setTheme}
      />
      <div className="flex min-h-0 flex-1 gap-6 pt-3 lg:pt-5">
        <Rail page={page} theme={theme} onTheme={setTheme} />
        <main id="content" className="min-w-0 flex-1 overflow-y-auto pb-5 [scrollbar-gutter:stable]">
          <StaleData end={model?.data?.end} />
          {children}
        </main>
      </div>
    </div>
  );
}

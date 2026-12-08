import type { ReactNode } from "react";
import type { ChampionModel } from "../dashboard/model";
import { Rail } from "./Rail";
import type { Route } from "./router";
import { useTheme } from "./theme";
import { TopBar } from "./TopBar";

interface Props {
  route: Route;
  store: string;
  stores: string[];
  onStore: (s: string) => void;
  model?: ChampionModel;
  alerting: boolean;
  children: ReactNode;
}

/** App frame: top bar, icon rail, and a scrolling content area that pages render into. */
export function Shell({ route, store, stores, onStore, model, alerting, children }: Props) {
  const [theme, setTheme] = useTheme();
  return (
    <div className="flex h-full flex-col bg-frame px-3 pt-3 font-ui text-text sm:px-4 sm:pt-4 lg:px-5 lg:pt-5">
      <TopBar
        route={route}
        store={store}
        stores={stores}
        onStore={onStore}
        model={model}
        alerting={alerting}
        theme={theme}
        onTheme={setTheme}
      />
      <div className="flex min-h-0 flex-1 gap-6 pt-3 lg:pt-5">
        <Rail route={route} theme={theme} onTheme={setTheme} />
        <main id="content" className="min-w-0 flex-1 overflow-y-auto pb-5 [scrollbar-gutter:stable]">
          {children}
        </main>
      </div>
    </div>
  );
}

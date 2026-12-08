import { Bell, CaretDown, Check, Gear, Moon, Storefront, Sun, X } from "@phosphor-icons/react";
import { useEffect, useRef } from "react";
import { fmtInt, isoDay, fmtDay } from "../dashboard/format";
import { modelName, runDate, type ChampionModel } from "../dashboard/model";
import { LogoMark } from "./Logo";
import { menuItem, Popover } from "./Popover";
import { hrefFor, showSection, type Route } from "./router";
import type { Theme } from "./theme";

interface Props {
  route: Route;
  store: string;
  stores: string[];
  onStore: (s: string) => void;
  model?: ChampionModel;
  alerting: boolean;
  theme: Theme;
  onTheme: (t: Theme) => void;
}

// Tabs that are cards on the overview jump to that card; Copilot is its own page.
const TABS: { label: string; route?: Route; section?: string }[] = [
  { label: "Overview", route: "overview" },
  { label: "Forecasts", section: "demand" },
  { label: "Inventory", section: "reorders" },
  { label: "Decisions", section: "activity" },
  { label: "Copilot", route: "copilot" },
];

const roundBtn =
  "grid size-11 place-items-center rounded-full bg-chip text-text " +
  "transition-[background-color,transform] duration-150 hover:bg-line active:scale-[0.96]";

export function TopBar({ route, store, stores, onStore, model, alerting, theme, onTheme }: Props) {
  const storeList = stores.length ? stores : [store];
  // On small screens the tab strip scrolls; keep the current page's tab in view.
  const strip = useRef<HTMLElement>(null);
  useEffect(() => {
    strip.current?.querySelector<HTMLElement>('[aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [route]);

  return (
    <header className="relative">
      <div className="flex h-[60px] items-stretch rounded-full bg-card lg:h-[74px]">
        {/* brand */}
        <a
          href={hrefFor("overview")}
          className="flex shrink-0 items-center gap-3 rounded-full pr-4 pl-2 lg:w-[183px] lg:pl-4"
          aria-label="Kairos overview"
        >
          <LogoMark size={40} />
          <span className="text-[18px] font-semibold tracking-[-0.01em] text-text">Kairos</span>
        </a>

        {/* tabs (desktop) */}
        <nav aria-label="Sections" className="hidden min-w-0 items-stretch lg:flex">
          {TABS.map((t) => {
            const active = t.route === route;
            if (active) {
              // Only a page that can be closed shows a close control; Overview is home and has none.
              const closable = t.route !== "overview";
              return (
                <div
                  key={t.label}
                  className={`tab-active relative mt-3 flex items-center gap-4 rounded-t-[24px] bg-frame pb-3 pl-8 ${closable ? "pr-6" : "pr-8"}`}
                >
                  <a href={hrefFor(t.route!)} aria-current="page" className="text-[15.5px] font-medium whitespace-nowrap text-text">
                    {t.label}
                  </a>
                  {closable && (
                    <a href={hrefFor("overview")} aria-label={`Close ${t.label}`} className="grid size-7 place-items-center rounded-full text-text hover:bg-card">
                      <X size={18} />
                    </a>
                  )}
                </div>
              );
            }
            const cls =
              "flex items-center px-[27px] text-[15.5px] whitespace-nowrap text-text-2 transition-colors duration-150 hover:text-text";
            return t.route ? (
              <a key={t.label} href={hrefFor(t.route)} className={cls}>
                {t.label}
              </a>
            ) : (
              <button key={t.label} type="button" className={cls} onClick={() => showSection(t.section!)}>
                {t.label}
              </button>
            );
          })}
        </nav>

        {/* actions */}
        <div className="ml-auto flex items-center gap-2 pr-2 lg:gap-3 lg:pr-3">
          <button
            type="button"
            className={`${roundBtn} lg:hidden`}
            aria-label={theme === "dark" ? "Use light theme" : "Use dark theme"}
            onClick={() => onTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? <Sun size={20} /> : <Moon size={20} />}
          </button>

          <Popover label="Model and data settings" buttonClassName={`${roundBtn} hidden sm:grid`} button={<Gear size={22} />}>
            {() => <ModelFacts model={model} />}
          </Popover>

          <button type="button" className={`${roundBtn} relative`} aria-label="Alerts" onClick={() => showSection("alerts")}>
            <Bell size={22} />
            {alerting && <span className="absolute top-[10px] right-[12px] size-2 rounded-full bg-red ring-2 ring-chip" />}
          </button>

          <Popover
            label={`Store ${store}. Change store`}
            buttonClassName="flex h-12 items-center gap-3 rounded-full bg-chip py-1 pr-4 pl-1 text-left transition-[background-color] duration-150 hover:bg-line"
            button={
              <>
                <span className="grid size-10 place-items-center rounded-full bg-blue-soft text-blue-deep">
                  <Storefront size={20} />
                </span>
                <span className="hidden leading-tight sm:block">
                  <span className="block text-[12px] text-text-2">Planning for</span>
                  <span className="block text-[14.5px] font-semibold text-text">Store {store}</span>
                </span>
                <CaretDown size={16} className="ml-3 hidden text-text sm:block" />
              </>
            }
          >
            {(close) => (
              <div role="menu" aria-label="Store">
                <p className="px-3 pt-1.5 pb-1 text-[12px] text-text-3">Switch store</p>
                {storeList.map((s) => (
                  <button
                    key={s}
                    role="menuitemradio"
                    aria-checked={s === store}
                    type="button"
                    className={menuItem}
                    onClick={() => {
                      onStore(s);
                      close();
                    }}
                  >
                    <span className="flex-1">Store {s}</span>
                    {s === store && <Check size={16} className="text-blue" />}
                  </button>
                ))}
              </div>
            )}
          </Popover>
        </div>
      </div>

      {/* tabs (mobile and tablet): a scrolling strip under the bar */}
      <nav ref={strip} aria-label="Sections" className="no-scrollbar -mx-1 mt-3 flex gap-1 overflow-x-auto px-1 lg:hidden">
        {TABS.map((t) => {
          const active = t.route === route;
          const cls = `shrink-0 rounded-full px-4 py-2 text-[14px] whitespace-nowrap transition-colors duration-150 ${
            active ? "bg-card font-medium text-text" : "text-text-2 hover:text-text"
          }`;
          return t.route ? (
            <a key={t.label} href={hrefFor(t.route)} aria-current={active ? "page" : undefined} className={cls}>
              {t.label}
            </a>
          ) : (
            <button key={t.label} type="button" className={cls} onClick={() => showSection(t.section!)}>
              {t.label}
            </button>
          );
        })}
      </nav>
    </header>
  );
}

function ModelFacts({ model }: { model?: ChampionModel }) {
  if (!model) return <p className="px-3 py-2 text-[13px] text-text-2">Model card unavailable.</p>;
  const promoted = runDate(model.run_id);
  const rows: [string, string][] = [
    ["Champion", modelName(model.spec?.regular)],
    ["Promoted", promoted ? promoted.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : model.run_id],
    ["Horizon", model.spec?.horizon_days ? `${model.spec.horizon_days} days` : "not set"],
    ["Training rows", model.data?.rows ? fmtInt(model.data.rows) : "not recorded"],
    ["Data through", model.data?.end ? fmtDay(isoDay(model.data.end)) : "not recorded"],
  ];
  return (
    <dl className="w-[240px] px-3 py-2 text-[13px]">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-4 py-1">
          <dt className="text-text-2">{k}</dt>
          <dd className="tnum font-medium text-text">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

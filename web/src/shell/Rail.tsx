import {
  Archive,
  ChartLineUp,
  ChatCircleText,
  FileMagnifyingGlass,
  Gauge,
  Moon,
  Question,
  Scales,
  SignOut,
  SquaresFour,
  Sun,
  type Icon,
} from "@phosphor-icons/react";
import { hrefFor, type Page } from "./router";
import type { Theme } from "./theme";

// Each item opens a page; `view` narrows the inventory worklist, `match` says when the item is lit.
const ITEMS: { label: string; icon: Icon; href: string; match: (p: Page, view: string | null) => boolean }[] = [
  { label: "Overview", icon: SquaresFour, href: hrefFor("overview"), match: (p) => p === "overview" },
  { label: "Reorder worklist", icon: Archive, href: hrefFor("inventory"), match: (p, v) => p === "sku" || (p === "inventory" && v !== "risk") },
  { label: "Stockout alerts", icon: FileMagnifyingGlass, href: hrefFor("inventory", { view: "risk" }), match: (p, v) => p === "inventory" && v === "risk" },
  { label: "Demand forecasts", icon: ChartLineUp, href: hrefFor("forecasts"), match: (p) => p === "forecasts" },
  { label: "Decisions", icon: Scales, href: hrefFor("decisions"), match: (p) => p === "decisions" },
  { label: "Model health", icon: Gauge, href: hrefFor("forecasts", { focus: "drift" }), match: () => false },
  { label: "Copilot", icon: ChatCircleText, href: hrefFor("copilot"), match: (p) => p === "copilot" },
];

const item =
  "grid size-11 place-items-center rounded-[15px] text-text-2 transition-[background-color,color,transform] duration-150 " +
  "hover:bg-card-2 hover:text-text active:scale-[0.96]";
const activeItem =
  "grid size-11 place-items-center rounded-[15px] text-white shadow-[0_4px_10px_rgb(47_149_220/0.28)] " +
  "bg-[linear-gradient(160deg,#55b6f0,#2a88d6)]";

export function Rail({ page, theme, onTheme }: { page: Page; theme: Theme; onTheme: (t: Theme) => void }) {
  const view = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("view");
  return (
    <aside aria-label="Navigation" className="hidden w-[50px] shrink-0 flex-col items-center lg:flex">
      {/* theme */}
      <div role="group" aria-label="Theme" className="flex flex-col items-center gap-1 rounded-full bg-card p-[3px]">
        {(["light", "dark"] as const).map((t) => {
          const on = theme === t;
          const I = t === "light" ? Sun : Moon;
          return (
            <button
              key={t}
              type="button"
              aria-label={t === "light" ? "Light theme" : "Dark theme"}
              aria-pressed={on}
              onClick={() => onTheme(t)}
              className={`grid size-11 place-items-center rounded-full transition-[background-color,color] duration-200 ${
                on ? "bg-[#2f2f31] text-white dark-pill" : "text-text-2 hover:text-text"
              }`}
            >
              <I size={24} weight="regular" />
            </button>
          );
        })}
      </div>

      {/* sections */}
      <nav aria-label="Pages" className="mt-[86px] flex flex-col items-center gap-[9px] rounded-full bg-card p-[3px] pb-3">
        {ITEMS.map(({ label, icon: I, href, match }) => {
          const active = match(page, view);
          return (
            <a key={label} href={href} aria-label={label} title={label} aria-current={active ? "page" : undefined} className={active ? activeItem : item}>
              <I size={22} weight={active ? "fill" : "regular"} />
            </a>
          );
        })}
      </nav>

      {/* help and sign-out */}
      <div className="mt-auto mb-12 flex flex-col items-center gap-2 rounded-full bg-card p-[3px] py-2">
        <a href={hrefFor("copilot")} aria-label="Help: ask the copilot" title="Help: ask the copilot" className={item}>
          <Question size={22} />
        </a>
        <button
          type="button"
          disabled
          aria-label="Sign out (the API key is held by the server proxy)"
          title="Sign-in is handled by the server proxy"
          className={`${item} disabled:cursor-not-allowed disabled:hover:bg-transparent`}
        >
          <SignOut size={22} className="-scale-x-100" />
        </button>
      </div>
    </aside>
  );
}

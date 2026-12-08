import { Package, Receipt, Warning, type Icon } from "@phosphor-icons/react";
import type { Worklist } from "../api";
import { hrefFor } from "../shell/router";
import type { Load } from "../shell/useLoad";
import { fmtInt, fmtMoney } from "./format";

type Tone = "blue" | "violet" | "cyan";

const ICON_BG: Record<Tone, string> = {
  blue: "linear-gradient(150deg,#7ccaf6,#2a89d7)",
  violet: "linear-gradient(150deg,#bb9bf7,#7a4ee6)",
  cyan: "linear-gradient(150deg,#73dcef,#1aa3c8)",
};
const TINT: Record<Tone, string> = { blue: "var(--blue)", violet: "var(--violet)", cyan: "var(--cyan)" };

interface KpiProps {
  label: string;
  value: string | null;
  note?: { text: string; tone: "good" | "bad" | "quiet" };
  sub: string;
  icon: Icon;
  tone: Tone;
  href: string;
}

function Kpi({ label, value, note, sub, icon: I, tone, href }: KpiProps) {
  const t = TINT[tone];
  return (
    <a
      href={href}
      aria-label={`${label}: open the details`}
      className="group relative block min-w-0 overflow-hidden rounded-card bg-card transition-[transform,box-shadow] duration-150 hover:shadow-[var(--shadow-float)] active:scale-[0.99] px-4 pt-[18px] pb-4 lg:px-[15px] lg:pt-[22px] lg:pb-[18px] shadow-[var(--shadow-card)] lg:h-[136px]"
      style={{
        backgroundImage: `radial-gradient(circle at 82% 100%,
          color-mix(in srgb, ${t} 9%, transparent) 0 32px,
          color-mix(in srgb, ${t} 4.5%, transparent) 32.5px 54px,
          transparent 54.5px)`,
      }}
    >
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-[13.5px] leading-[18px] text-text-2">{label}</h3>
        <span
          className="-mt-[8px] grid size-9 shrink-0 place-items-center rounded-full text-white shadow-[inset_0_0_0_1.5px_rgb(255_255_255/0.35)]"
          style={{ background: ICON_BG[tone] }}
          aria-hidden="true"
        >
          <I size={18} />
        </span>
      </div>
      <p className="mt-2.5 flex items-baseline gap-2 lg:mt-[16px]">
        {value === null ? (
          <span className="skeleton inline-block h-7 w-24 animate-pulse" aria-label="Loading" />
        ) : (
          <span className="tnum text-[25px] leading-[30px] font-medium tracking-[-0.01em] text-text">{value}</span>
        )}
        {note && value !== null && (
          <span
            className={`tnum text-[12.5px] font-medium ${
              note.tone === "good" ? "text-green" : note.tone === "bad" ? "text-red" : "text-text-3"
            }`}
          >
            {note.text}
          </span>
        )}
      </p>
      <p className="mt-1.5 text-[13.5px] text-text-2 transition-colors duration-150 group-hover:text-blue lg:mt-[10px]">{sub}</p>
    </a>
  );
}

export function Kpis({ worklist, store }: { worklist: Load<Worklist>; store: string }) {
  const w = worklist.data;
  const failed = !!worklist.error && !w;
  const due = w?.items.filter((i) => i.should_order) ?? [];
  const dueValue = due.reduce((s, i) => s + i.order_value, 0);
  const healthy = w ? w.skus_checked - w.to_order : 0;
  const share = w && w.skus_checked ? w.to_order / w.skus_checked : 0;
  const show = (v: string) => (failed ? "–" : w ? v : null);

  return (
    <>
      <Kpi
        label="SKUs tracked"
        value={show(w ? fmtInt(w.skus_checked) : "")}
        note={w ? { text: `${healthy} healthy`, tone: "good" } : undefined}
        sub={failed ? "Worklist unavailable" : `Store ${store} worklist`}
        icon={Package}
        tone="blue"
        href={hrefFor("inventory", { view: "all" })}
      />
      <Kpi
        label="Order value due"
        value={show(w ? fmtMoney(dueValue) : "")}
        note={w ? { text: `${due.length} lines`, tone: "quiet" } : undefined}
        sub={failed ? "Worklist unavailable" : "Suggested orders, at cost"}
        icon={Receipt}
        tone="violet"
        href={hrefFor("inventory", { view: "order" })}
      />
      <Kpi
        label="Below reorder point"
        value={show(w ? fmtInt(w.to_order) : "")}
        note={w ? { text: `${Math.round(share * 100)}%`, tone: w.to_order ? "bad" : "good" } : undefined}
        sub={failed ? "Worklist unavailable" : "Of SKUs tracked"}
        icon={Warning}
        tone="cyan"
        href={hrefFor("inventory", { view: "order" })}
      />
    </>
  );
}

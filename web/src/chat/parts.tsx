import { useEffect, useId, useRef, useState, type ReactNode } from "react";

export interface MenuItem {
  label: string;
  onSelect: () => void;
  checked?: boolean;
  tone?: "danger";
  icon?: ReactNode;
}

/** A small popover menu: opens on click, closes on Escape, outside click or selection. */
export function Menu({
  trigger,
  label,
  items,
  align = "start",
  side = "bottom",
  title,
}: {
  trigger: (props: { "aria-haspopup": "menu"; "aria-expanded": boolean; "aria-controls": string; onClick: () => void }) => ReactNode;
  label: string;
  items: MenuItem[];
  align?: "start" | "end";
  side?: "top" | "bottom";
  title?: string;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        (root.current?.querySelector("[aria-haspopup]") as HTMLElement | null)?.focus();
      }
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    list.current?.querySelector<HTMLElement>("[role^=menuitem]")?.focus();
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const onListKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const els = [...(list.current?.querySelectorAll<HTMLElement>("[role^=menuitem]") ?? [])];
    const at = els.indexOf(document.activeElement as HTMLElement);
    els[(at + (e.key === "ArrowDown" ? 1 : -1) + els.length) % els.length]?.focus();
  };

  return (
    <div ref={root} className="relative">
      {trigger({ "aria-haspopup": "menu", "aria-expanded": open, "aria-controls": id, onClick: () => setOpen((o) => !o) })}
      {open && (
        <div
          ref={list}
          id={id}
          role="menu"
          aria-label={label}
          onKeyDown={onListKey}
          className={`chat-pop absolute z-30 min-w-[208px] rounded-[16px] bg-card p-1.5 shadow-[0_0_0_1px_var(--line),var(--shadow-float)]
            ${align === "end" ? "right-0" : "left-0"} ${side === "top" ? "bottom-[calc(100%+8px)] origin-bottom" : "top-[calc(100%+8px)] origin-top"}`}
        >
          {title && <div className="px-2.5 pt-1.5 pb-1 text-[12px] font-medium text-text-3">{title}</div>}
          {items.map((it) => (
            <button
              key={it.label}
              type="button"
              role={it.checked === undefined ? "menuitem" : "menuitemradio"}
              aria-checked={it.checked}
              onClick={() => {
                setOpen(false);
                it.onSelect();
              }}
              className={`flex h-9 w-full items-center gap-2.5 rounded-[10px] px-2.5 text-left text-[14px] font-medium outline-none hover:bg-card-2 focus-visible:bg-card-2
                ${it.tone === "danger" ? "text-red" : "text-text"}`}
            >
              {it.icon && <span className="grid w-4 place-items-center text-text-3">{it.icon}</span>}
              <span className="flex-1">{it.label}</span>
              {it.checked && (
                <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden className="text-blue">
                  <path d="M3 8.5 6.5 12 13 4.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Stores in the synthetic dataset. The scope only adds "at S0x" to a question that names no store. */
export const STORES = ["S01", "S02", "S03", "S04"];

export function scopeItems(scope: string | null, setScope: (s: string | null) => void): MenuItem[] {
  return [
    { label: "All stores", checked: scope === null, onSelect: () => setScope(null) },
    ...STORES.map((s) => ({ label: `Store ${s}`, checked: scope === s, onSelect: () => setScope(s) })),
  ];
}

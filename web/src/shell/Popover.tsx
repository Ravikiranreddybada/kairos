import { useEffect, useId, useRef, useState, type ReactNode } from "react";

interface Props {
  label: string;
  button: ReactNode;
  buttonClassName: string;
  panelClassName?: string;
  align?: "left" | "right";
  children: (close: () => void) => ReactNode;
}

/** A button that opens a small floating panel. Closes on outside click, Escape, or an item choice. */
export function Popover({ label, button, buttonClassName, panelClassName = "", align = "right", children }: Props) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();

  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        trigger.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function moveInMenu(event: React.KeyboardEvent<HTMLDivElement>) {
    const menu = root.current?.querySelector("[role='menu']");
    if (!menu || !["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    const items = [...menu.querySelectorAll<HTMLButtonElement>("button:not(:disabled)")];
    if (!items.length) return;
    const current = items.indexOf(document.activeElement as HTMLButtonElement);
    const next = event.key === "Home" ? 0 : event.key === "End" ? items.length - 1 :
      event.key === "ArrowDown" ? (current + 1) % items.length : (current <= 0 ? items.length - 1 : current - 1);
    event.preventDefault();
    items[next].focus();
  }

  return (
    <div ref={root} className="relative" onKeyDown={moveInMenu}>
      <button
        ref={trigger}
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={(event) => {
          // WebKit does not focus buttons on click. Keep arrow keys on the open trigger.
          event.currentTarget.focus();
          setOpen((o) => !o);
        }}
        className={buttonClassName}
      >
        {button}
      </button>
      {open && (
        <div
          id={id}
          className={`pop-in absolute top-[calc(100%+8px)] z-30 min-w-[200px] rounded-[18px] border border-line bg-card p-1.5
            shadow-[var(--shadow-float)] ${align === "right" ? "right-0" : "left-0"} ${panelClassName}`}
        >
          {children(() => { setOpen(false); trigger.current?.focus(); })}
        </div>
      )}
    </div>
  );
}

export const menuItem =
  "flex w-full items-center gap-2.5 rounded-[12px] px-3 py-2 text-left text-[13.5px] text-text " +
  "transition-[background-color] duration-150 hover:bg-card-2 focus-visible:bg-card-2";

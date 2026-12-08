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

  return (
    <div ref={root} className="relative">
      <button
        ref={trigger}
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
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
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}

export const menuItem =
  "flex w-full items-center gap-2.5 rounded-[12px] px-3 py-2 text-left text-[13.5px] text-text " +
  "transition-[background-color] duration-150 hover:bg-card-2 focus-visible:bg-card-2";

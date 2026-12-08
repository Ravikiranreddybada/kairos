import { ArrowClockwise, ChatCircleText, DotsThreeVertical, WarningCircle } from "@phosphor-icons/react";
import type { ReactNode } from "react";
import { menuItem, Popover } from "../shell/Popover";
import { hrefFor } from "../shell/router";

interface CardProps {
  id: string;
  title: string;
  className?: string;
  /** right side of the header; defaults to the kebab menu when onRefresh is given */
  aside?: ReactNode;
  onRefresh?: () => void;
  children: ReactNode;
}

export function Card({ id, title, className = "", aside, onRefresh, children }: CardProps) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={`flex min-w-0 scroll-mt-4 flex-col rounded-card bg-card p-5 shadow-[var(--shadow-card)] ${className}`}
    >
      <header className="flex min-h-[31px] items-center gap-3">
        <h2 id={`${id}-title`} className="min-w-0 flex-1 text-[19px] text-balance lg:truncate leading-[26px] font-medium tracking-[-0.005em] text-text">
          {title}
        </h2>
        {aside ?? (onRefresh && <CardMenu title={title} onRefresh={onRefresh} />)}
      </header>
      {children}
    </section>
  );
}

export function CardMenu({ title, onRefresh }: { title: string; onRefresh: () => void }) {
  return (
    <Popover
      label={`${title} options`}
      buttonClassName="grid size-[31px] place-items-center rounded-full border border-line text-text transition-[background-color] duration-150 hover:bg-card-2"
      button={<DotsThreeVertical size={17} weight="bold" />}
    >
      {(close) => (
        <div role="menu" aria-label={`${title} options`}>
          <button
            type="button"
            role="menuitem"
            className={menuItem}
            onClick={() => {
              onRefresh();
              close();
            }}
          >
            <ArrowClockwise size={16} className="text-text-2" />
            Refresh
          </button>
          <a role="menuitem" href={hrefFor("copilot")} className={menuItem} onClick={close}>
            <ChatCircleText size={16} className="text-text-2" />
            Ask the copilot
          </a>
        </div>
      )}
    </Popover>
  );
}

/** Shown inside a card when its endpoint failed or returned nothing. Never fake data. */
export function Empty({ title, detail, error }: { title: string; detail?: string; error?: boolean }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-1.5 px-6 py-8 text-center">
      {error && <WarningCircle size={22} className="mb-1 text-text-3" />}
      <p className="text-[14px] font-medium text-text">{title}</p>
      {detail && <p className="max-w-[34ch] text-[12.5px] text-pretty text-text-2">{detail}</p>}
    </div>
  );
}

export function RowsSkeleton({ rows, height }: { rows: number; height: number }) {
  return (
    <div className="mt-[13px] flex flex-col gap-3" aria-hidden="true">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton animate-pulse rounded-row" style={{ height }} />
      ))}
    </div>
  );
}

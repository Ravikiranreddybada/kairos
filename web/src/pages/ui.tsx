import { ArrowLeft, CaretDown, CaretUp, ChatCircleText } from "@phosphor-icons/react";
import { useId, useMemo, useState, type ReactNode } from "react";
import { askHref } from "../shell/router";

// Building blocks shared by the detail pages. Same tokens and radii as the overview cards.

export function PageHeader({
  title,
  sub,
  back,
  ask,
  children,
}: {
  title: ReactNode;
  sub?: ReactNode;
  back?: { href: string; label: string };
  ask?: string;
  children?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end gap-x-6 gap-y-4 pt-1 pb-1 lg:pt-3">
      <div className="min-w-0 basis-full sm:grow sm:basis-0">
        {back && (
          <a
            href={back.href}
            className="mb-3 inline-flex items-center gap-1.5 rounded-full text-[13px] text-text-2 transition-colors duration-150 hover:text-text"
          >
            <ArrowLeft size={14} />
            {back.label}
          </a>
        )}
        <h1 className="text-[24px] leading-tight font-medium tracking-[-0.015em] text-balance text-text lg:text-[28px]">{title}</h1>
        {sub && <div className="mt-2 text-[13.5px] text-pretty text-text-2">{sub}</div>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {children}
        {ask && (
          <a
            href={askHref(ask)}
            className="inline-flex h-10 items-center gap-2 rounded-full bg-card px-4 text-[13.5px] font-medium text-text shadow-[var(--shadow-card)]
              transition-[background-color] duration-150 hover:bg-card-2"
          >
            <ChatCircleText size={17} className="text-blue" />
            Ask the copilot
          </a>
        )}
      </div>
    </header>
  );
}

export type Tone = "blue" | "violet" | "cyan" | "amber" | "green" | "red" | "quiet";
export const toneVar: Record<Tone, string> = {
  blue: "var(--blue)",
  violet: "var(--violet)",
  cyan: "var(--cyan)",
  amber: "var(--amber)",
  green: "var(--green)",
  red: "var(--red)",
  quiet: "var(--text-3)",
};

/** A labelled number. `href` turns the tile into a link. */
export function Stat({
  label,
  value,
  note,
  tone = "quiet",
  sub,
  href,
  active,
}: {
  label: string;
  value: ReactNode;
  note?: ReactNode;
  tone?: Tone;
  sub?: ReactNode;
  href?: string;
  active?: boolean;
}) {
  const body = (
    <>
      <p className="text-[13px] text-text-2">{label}</p>
      <p className="mt-2 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <span className="tnum text-[23px] leading-7 font-medium tracking-[-0.01em] text-text">{value}</span>
        {note != null && (
          <span className="tnum text-[12.5px] font-medium" style={{ color: toneVar[tone] }}>
            {note}
          </span>
        )}
      </p>
      {sub && <p className="mt-1 text-[12.5px] text-text-3">{sub}</p>}
    </>
  );
  const cls = `block min-w-0 rounded-[20px] bg-card px-4 py-3.5 shadow-[var(--shadow-card)] ${
    active ? "ring-2 ring-blue" : ""
  }`;
  return href ? (
    <a href={href} className={`${cls} transition-[background-color,transform] duration-150 hover:bg-card-2 active:scale-[0.99]`}>
      {body}
    </a>
  ) : (
    <div className={cls}>{body}</div>
  );
}

export function Pill({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-[3px] text-[12px] font-medium whitespace-nowrap"
      style={{ background: `color-mix(in srgb, ${toneVar[tone]} 13%, transparent)`, color: toneVar[tone] }}
    >
      {children}
    </span>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  const name = useId();
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex max-w-full flex-wrap rounded-2xl bg-card p-1 shadow-[var(--shadow-card)]">
      {options.map((o) => {
        const on = o.value === value;
        return (
          <label key={o.value} className={`relative flex h-8 shrink-0 cursor-pointer items-center rounded-full px-3.5 text-[13px]
            whitespace-nowrap transition-[background-color,color] duration-150 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-blue ${
              on ? "bg-blue-action font-medium text-white" : "text-text-2 hover:text-text"
            }`}>
            <input className="absolute inset-0 h-full w-full cursor-pointer opacity-0" type="radio" name={name} value={o.value} checked={on} onChange={() => onChange(o.value)} />
            {o.label}
          </label>
        );
      })}
    </div>
  );
}

export function Slider({
  label,
  value,
  min,
  max,
  step,
  format,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  format: (v: number) => string;
  onChange: (v: number) => void;
}) {
  const pct = ((value - min) / (max - min)) * 100;
  return (
    <label className="block">
      <span className="flex items-baseline justify-between text-[13px]">
        <span className="text-text-2">{label}</span>
        <span className="tnum font-medium text-text">{format(value)}</span>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-label={label}
        aria-valuetext={format(value)}
        onChange={(e) => onChange(Number(e.target.value))}
        className="range mt-2 w-full"
        style={{ ["--fill" as string]: `${pct}%` }}
      />
    </label>
  );
}

/** A thin proportional bar, e.g. stockout probability in a table cell. */
export function Meter({ value, tone }: { value: number; tone: Tone }) {
  return (
    <span className="block h-1.5 w-full overflow-hidden rounded-full bg-line" aria-hidden="true">
      <span className="block h-full rounded-full" style={{ width: `${Math.max(2, Math.min(100, value * 100))}%`, background: toneVar[tone] }} />
    </span>
  );
}

export interface Column<T> {
  key: string;
  label: string;
  align?: "l" | "r";
  sort?: (row: T) => number | string;
  render: (row: T) => ReactNode;
  className?: string;
}

/** A sortable table whose rows can open a page. */
export function DataTable<T>({
  rows,
  columns,
  rowKey,
  rowHref,
  initialSort,
  empty,
  caption,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  rowHref?: (row: T) => string;
  initialSort?: { key: string; dir: "asc" | "desc" };
  empty?: ReactNode;
  caption: string;
}) {
  const [sort, setSort] = useState(initialSort);
  const sorted = useMemo(() => {
    const col = columns.find((c) => c.key === sort?.key);
    if (!col?.sort || !sort) return rows;
    const f = col.sort;
    const k = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = f(a);
      const y = f(b);
      return (x < y ? -1 : x > y ? 1 : 0) * k;
    });
  }, [rows, columns, sort]);

  if (!rows.length && empty) return <>{empty}</>;

  return (
    <div className="-mx-2 overflow-x-auto focus-visible:outline-offset-[-2px]" tabIndex={0} role="region" aria-label={`${caption}, scrollable table`}>
      <table className="w-full min-w-[640px] border-separate border-spacing-y-1.5 px-2 text-[13.5px]">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((c) => {
              const on = sort?.key === c.key;
              const align = c.align === "r" ? "text-right" : "text-left";
              return (
                <th
                  key={c.key}
                  scope="col"
                  aria-sort={on ? (sort!.dir === "asc" ? "ascending" : "descending") : undefined}
                  className={`px-3 pb-1 text-[12px] font-normal whitespace-nowrap text-text-3 ${align}`}
                >
                  {c.sort ? (
                    <button
                      type="button"
                      className={`inline-flex items-center gap-1 hover:text-text ${on ? "text-text" : ""}`}
                      onClick={() => setSort({ key: c.key, dir: on && sort!.dir === "desc" ? "asc" : "desc" })}
                    >
                      {c.label}
                      {on && (sort!.dir === "desc" ? <CaretDown size={11} weight="bold" /> : <CaretUp size={11} weight="bold" />)}
                    </button>
                  ) : (
                    c.label
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => {
            const href = rowHref?.(r);
            return (
              <tr
                key={rowKey(r)}
                className={`group ${href ? "cursor-pointer" : ""}`}
                onClick={href ? () => (window.location.hash = href) : undefined}
              >
                {columns.map((c, i) => {
                  const align = c.align === "r" ? "text-right" : "text-left";
                  const edge = `${i === 0 ? "rounded-l-[14px]" : ""} ${i === columns.length - 1 ? "rounded-r-[14px]" : ""}`;
                  return (
                    <td
                      key={c.key}
                      className={`tnum bg-card-2 px-3 py-3 align-middle transition-[background-color] duration-150 ${
                        href ? "group-hover:bg-line" : ""
                      } ${align} ${edge} ${c.className ?? ""}`}
                    >
                      {i === 0 && href ? (
                        <a href={href} className="font-medium text-text" onClick={(e) => e.stopPropagation()}>
                          {c.render(r)}
                        </a>
                      ) : (
                        c.render(r)
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

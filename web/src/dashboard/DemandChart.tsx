import { ArrowUpRight, CaretDown } from "@phosphor-icons/react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { fetchForecast, type Forecast } from "../api";
import { go, skuHref } from "../shell/router";
import { useLoad } from "../shell/useLoad";
import { Card, Empty } from "./Card";
import { fmtDayLong, fmtInt, fmtMonthDay, isoDay } from "./format";

const HATCH_GAP = 3; // px between hairlines, as in the reference
const PLOT_TOP = 44;
const PLOT_H = 201;
const AXIS_W = 42;

/** The nice step (1, 2, 2.5, 5 x 10^k) giving 3-5 intervals with the tightest top above max. */
function niceStep(max: number): number {
  let best = 1;
  let bestTop = Infinity;
  const pow0 = 10 ** Math.floor(Math.log10(max || 1));
  for (const pow of [pow0 / 10, pow0, pow0 * 10])
    for (const m of [1, 2, 2.5, 5]) {
      const step = m * pow;
      const n = Math.ceil(max / step);
      if (n >= 3 && n <= 5 && n * step < bestTop) {
        best = step;
        bestTop = n * step;
      }
    }
  return best;
}

interface Props {
  store: string;
  skus: string[];
  sku?: string;
  onSku: (s: string) => void;
  /** The SKU list is still on its way. */
  pending: boolean;
}

export function DemandChart({ store, skus, sku, onSku, pending }: Props) {
  const fc = useLoad((s) => (sku ? fetchForecast(store, sku, 28, s) : Promise.reject(new Error("no-sku"))), [store, sku]);

  const legend = (
    <div className="flex flex-wrap items-center justify-end gap-3 md:gap-5">
      {/* One cap per day, like the reference. Its colour marks the weekend, where the weekly pattern
          shifts demand; the 80% band is in the tooltip and the table. */}
      <ul className="flex items-center gap-3 text-[12px] text-text-2 md:gap-5 md:text-[14px]" aria-label="Legend">
        <li className="flex items-center gap-2">
          <span className="size-2.5 rounded-full bg-blue" />
          Weekday
        </li>
        <li className="flex items-center gap-2">
          <span className="size-2.5 rounded-full bg-violet" />
          Weekend
        </li>
      </ul>
      {skus.length > 0 && (
        <label className="relative">
          <span className="sr-only">SKU</span>
          <select
            value={sku}
            onChange={(e) => onSku(e.target.value)}
            className="tnum h-[39px] cursor-pointer appearance-none rounded-full border-[1.5px] border-line bg-card pr-9 pl-4 text-[13.5px] text-text-2
              transition-[border-color] duration-150 hover:border-line-2"
          >
            {skus.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <CaretDown size={14} className="pointer-events-none absolute top-1/2 right-3.5 -translate-y-1/2 text-text-2" />
        </label>
      )}
      {sku && (
        <a
          href={skuHref(store, sku)}
          aria-label={`Open ${sku} in depth`}
          className="grid size-[39px] shrink-0 place-items-center rounded-full border-[1.5px] border-line text-text-2 transition-[background-color,color] duration-150 hover:bg-card-2 hover:text-text"
        >
          <ArrowUpRight size={16} />
        </a>
      )}
    </div>
  );

  return (
    <Card id="demand" title="Demand Statistics" aside={legend} className="lg:h-[351px]">
      {fc.data ? (
        <Plot data={fc.data} onOpen={() => go(skuHref(store, fc.data!.sku_id))} />
      ) : pending || (fc.loading && sku) ? (
        <div role="status" className="mt-6 flex min-h-[180px] flex-1">
          <span className="sr-only">Loading forecast</span>
          <div aria-hidden className="skeleton flex-1 animate-pulse" />
        </div>
      ) : (
        <Empty
          error={!!fc.error && fc.error !== "no-sku"}
          title={sku ? "Forecast unavailable" : "No SKU to chart"}
          detail={sku ? fc.error : "The worklist for this store is empty or did not load."}
        />
      )}
    </Card>
  );
}

function Plot({ data, onOpen }: { data: Forecast; onOpen: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const days = data.daily;
  const peak = useMemo(() => days.reduce((best, d, i) => (d.yhat > days[best].yhat ? i : best), 0), [days]);
  const [active, setActive] = useState(peak);
  useEffect(() => setActive(peak), [peak]);

  const max = Math.max(...days.map((d) => d.yhat), 1);
  const step = niceStep(max);
  const top = Math.ceil(max / step) * step;
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);
  const y = (v: number) => PLOT_TOP + PLOT_H - (v / top) * PLOT_H;

  const plotW = Math.max(0, width - AXIS_W);
  const colW = days.length ? plotW / days.length : 0;
  const colX = (i: number) => AXIS_W + i * colW;
  const labelEvery = colW < 18 ? 7 : 4;

  const pick = (clientX: number) => {
    const r = box.current?.getBoundingClientRect();
    if (!r || !colW) return;
    const i = Math.floor((clientX - r.left - AXIS_W) / colW);
    if (i >= 0 && i < days.length) setActive(i);
  };

  const a = days[active] ?? days[0];
  const tipLeft = colX(active) + colW + 6;
  const flip = tipLeft + 170 > width;

  return (
    <div
      ref={box}
      className="relative mt-2 h-[272px] min-w-0 cursor-pointer select-none lg:mt-auto lg:h-[280px]"
      // A tap reads a day; only a mouse click (or Enter) leaves the page.
      onClick={(e) => ((e.nativeEvent as PointerEvent).pointerType === "touch" ? pick(e.clientX) : onOpen())}
      tabIndex={0}
      role="group"
      aria-label={`${data.sku_id} at ${data.store_id}: ${data.horizon_days}-day demand forecast, ${fmtInt(data.total_units)} units in total. Use arrow keys to read each day, Enter to open the SKU.`}
      onPointerMove={(e) => pick(e.clientX)}
      onPointerLeave={(e) => e.pointerType === "mouse" && setActive(peak)}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight") setActive((i) => Math.min(days.length - 1, i + 1));
        else if (e.key === "ArrowLeft") setActive((i) => Math.max(0, i - 1));
        else if (e.key === "Enter") onOpen();
        else return;
        e.preventDefault();
      }}
    >
      {width > 0 && (
        <svg width={width} height="100%" className="block overflow-visible" aria-hidden="true">
          <defs>
            <linearGradient id="hl-hatch" gradientUnits="userSpaceOnUse" x1="0" y1={PLOT_TOP} x2="0" y2={PLOT_TOP + PLOT_H}>
              <stop offset="0" stopColor="var(--blue)" />
              <stop offset="1" stopColor="var(--blue)" stopOpacity="0.7" />
            </linearGradient>
          </defs>

          {ticks.map((t) => (
            <g key={t}>
              <line x1={AXIS_W} x2={width} y1={y(t)} y2={y(t)} stroke="var(--line)" strokeDasharray="4 5" />
              <text x={0} y={y(t)} dy="0.35em" className="tnum fill-text-2 text-[12px]">
                {fmtInt(t)}
              </text>
            </g>
          ))}

          {days.map((d, i) => {
            const x0 = colX(i);
            const on = i === active;
            const lines: number[] = [];
            for (let x = x0 + 1.5; x < x0 + colW - 0.5; x += HATCH_GAP) lines.push(Math.round(x) + 0.5);
            const yTop = y(d.yhat);
            const yBase = y(0);
            const dow = isoDay(d.date).getUTCDay();
            const weekend = dow === 0 || dow === 6;
            return (
              <g key={d.date}>
                {lines.map((lx) => (
                  <line
                    key={lx}
                    x1={lx}
                    x2={lx}
                    y1={yTop}
                    y2={yBase}
                    stroke={on ? "url(#hl-hatch)" : "var(--hatch)"}
                    strokeWidth={on ? 1.25 : 1}
                    style={{ transition: "stroke 150ms ease-out" }}
                  />
                ))}
                {!on && (
                  <line
                    x1={x0 + 1.5}
                    x2={x0 + colW - 1.5}
                    y1={yTop}
                    y2={yTop}
                    stroke={weekend ? "var(--violet)" : "var(--blue)"}
                    strokeWidth={2}
                    strokeLinecap="round"
                  />
                )}
                {i % labelEvery === 0 && (
                  <text x={x0 + colW / 2} y={PLOT_TOP + PLOT_H + 30} textAnchor="middle" className="tnum fill-text text-[12px] font-medium">
                    {fmtMonthDay(isoDay(d.date))}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      )}

      {width > 0 && a && (
        <div
          className="pointer-events-none absolute z-10 rounded-[14px] bg-card px-4 py-3 whitespace-nowrap shadow-[var(--shadow-float)]
            transition-[left,top] duration-150 ease-out"
          style={{
            left: flip ? undefined : tipLeft,
            right: flip ? width - colX(active) + 6 : undefined,
            top: Math.max(-36, y(a.yhat) - 40),
          }}
          aria-live="polite"
        >
          <p className="flex items-center gap-2 text-[12.5px] text-text-2">
            <span className="size-2.5 rounded-full bg-blue" />
            {fmtDayLong(isoDay(a.date))}
          </p>
          <p className="tnum mt-1 text-[22px] leading-7 font-medium text-text">
            {fmtInt(a.yhat)} <span className="text-[13px] font-normal text-text-2">units</span>
          </p>
          <p className="tnum mt-0.5 text-[12px] text-text-3">
            {data.interval} band {fmtInt(a.lo)} to {fmtInt(a.hi)}
          </p>
        </div>
      )}

      <table className="sr-only">
        <caption>Daily forecast for {data.sku_id}</caption>
        <thead>
          <tr>
            <th>Date</th>
            <th>P10</th>
            <th>Forecast</th>
            <th>P90</th>
          </tr>
        </thead>
        <tbody>
          {days.map((d) => (
            <tr key={d.date}>
              <td>{d.date}</td>
              <td>{d.lo}</td>
              <td>{d.yhat}</td>
              <td>{d.hi}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

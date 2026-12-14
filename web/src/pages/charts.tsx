import { useMoney } from "../currency";
import { useLayoutEffect, useRef, useState } from "react";
import type { Forecast, SalesDay } from "../api";
import { fmtDayLong, fmtInt, fmtMonthDay, isoDay } from "../dashboard/format";

// Hand-drawn SVG charts for the detail pages. Every mark comes from an API row.

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

function niceTop(max: number): number {
  if (max <= 0) return 1;
  const pow = 10 ** Math.floor(Math.log10(max));
  for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * pow >= max) return m * pow;
  return 10 * pow;
}

// ------------------------------------------------------------ actuals + forecast

interface Point {
  date: string;
  actual?: number;
  stockout?: boolean;
  promo?: boolean;
  yhat?: number;
  lo?: number;
  hi?: number;
}

export function HistoryForecastChart({ sales, forecast, height = 300 }: { sales: SalesDay[]; forecast?: Forecast; height?: number }) {
  const [box, width] = useWidth<HTMLDivElement>();
  const byDay = new Map<string, Point>(sales.map((s) => [
    s.date, { date: s.date, actual: s.units_sold, stockout: s.stockout, promo: s.on_promo },
  ]));
  for (const day of forecast?.daily ?? []) byDay.set(day.date, { ...byDay.get(day.date), ...day });
  const pts = [...byDay.values()].sort((a, b) => a.date.localeCompare(b.date));
  const [hover, setHover] = useState<number | null>(null);
  if (!pts.length) return null;

  const PAD = { l: 40, r: 10, t: 14, b: 30 };
  const plotW = Math.max(0, width - PAD.l - PAD.r);
  const plotH = height - PAD.t - PAD.b;
  const top = niceTop(Math.max(...pts.map((p) => Math.max(p.actual ?? 0, p.hi ?? 0, p.yhat ?? 0))) * 1.05);
  const step = plotW / pts.length;
  const x = (i: number) => PAD.l + i * step + step / 2;
  const y = (v: number) => PAD.t + plotH - (v / top) * plotH;
  const fcIdx = pts.map((_, i) => i).filter((i) => pts[i].yhat != null);
  const firstForecast = fcIdx[0];
  const band = fcIdx.length
    ? fcIdx.map((i, k) => `${k ? "L" : "M"}${x(i).toFixed(1)},${y(pts[i].hi!).toFixed(1)}`).join("") +
      [...fcIdx].reverse().map((i) => `L${x(i).toFixed(1)},${y(pts[i].lo!).toFixed(1)}`).join("") +
      "Z"
    : "";
  const line = fcIdx.map((i, k) => `${k ? "L" : "M"}${x(i).toFixed(1)},${y(pts[i].yhat!).toFixed(1)}`).join("");
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * top);
  const labelEvery = Math.max(1, Math.ceil(pts.length / Math.max(2, Math.floor(plotW / 70))));
  const barW = Math.max(1, Math.min(10, step * 0.62));
  const h = hover != null ? pts[hover] : null;

  return (
    <div
      ref={box}
      className="relative min-w-0 select-none"
      style={{ height }}
      role="group"
      tabIndex={0}
      aria-label="Daily units sold and forecast. Use arrow keys to read each day."
      onFocus={() => setHover((i) => i ?? firstForecast ?? 0)}
      onBlur={() => setHover(null)}
      onKeyDown={(e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        const delta = e.key === "ArrowRight" ? 1 : -1;
        setHover((i) => Math.min(pts.length - 1, Math.max(0, (i ?? 0) + delta)));
      }}
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        const i = Math.floor((e.clientX - r.left - PAD.l) / step);
        setHover(i >= 0 && i < pts.length ? i : null);
      }}
      onPointerLeave={(event) => { if (event.currentTarget !== document.activeElement) setHover(null); }}
    >
      {width > 0 && (
        <svg width={width} height={height} className="block" aria-hidden="true">
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.l} x2={width - PAD.r} y1={y(t)} y2={y(t)} stroke="var(--line)" strokeDasharray="4 5" />
              <text x={PAD.l - 8} y={y(t)} dy="0.35em" textAnchor="end" className="tnum fill-text-3 text-[11px]">
                {fmtInt(t)}
              </text>
            </g>
          ))}
          {fcIdx.length > 0 && (
            <>
              <rect x={x(firstForecast) - step / 2} y={PAD.t} width={(fcIdx[fcIdx.length - 1] - firstForecast + 1) * step} height={plotH} fill="var(--violet)" opacity={0.045} />
              <line x1={x(firstForecast) - step / 2} x2={x(firstForecast) - step / 2} y1={PAD.t - 4} y2={PAD.t + plotH} stroke="var(--line-2)" strokeDasharray="3 3" />
              <text x={Math.min(x(firstForecast) - step / 2 + 6, width - 54)} y={PAD.t + 8} className="fill-text-3 text-[11px]">
                Forecast
              </text>
            </>
          )}
          {pts.map((p, i) =>
            p.actual != null ? (
              <rect
                key={p.date}
                x={x(i) - barW / 2}
                y={y(p.actual)}
                width={barW}
                height={Math.max(0, y(0) - y(p.actual))}
                rx={Math.min(3, barW / 2)}
                fill={p.stockout ? "var(--red)" : p.promo ? "var(--amber)" : hover === i ? "var(--blue-deep)" : "var(--blue)"}
                opacity={p.stockout ? 0.55 : hover === i ? 1 : 0.78}
              />
            ) : null,
          )}
          {band && <path d={band} fill="var(--violet)" opacity={0.16} />}
          {line && <path d={line} fill="none" stroke="var(--violet)" strokeWidth={2} strokeLinejoin="round" />}
          {pts.map((p, i) =>
            i % labelEvery === 0 ? (
              <text key={p.date} x={x(i)} y={height - 8} textAnchor="middle" className="tnum fill-text-2 text-[11px]">
                {fmtMonthDay(isoDay(p.date))}
              </text>
            ) : null,
          )}
          {hover != null && <line x1={x(hover)} x2={x(hover)} y1={PAD.t} y2={PAD.t + plotH} stroke="var(--text-3)" strokeWidth={1} opacity={0.4} />}
        </svg>
      )}
      <div role="status">
      {h && hover != null && (
        <div
          className="pointer-events-none absolute z-10 rounded-[14px] bg-card px-3.5 py-2.5 whitespace-nowrap shadow-[var(--shadow-float)]"
          style={{ left: Math.max(0, Math.min(x(hover) + 10, width - 196)), top: 6 }}
        >
          <p className="text-[12px] text-text-2">{fmtDayLong(isoDay(h.date))}</p>
          {h.actual != null && (
            <>
              <p className="tnum mt-0.5 text-[18px] font-medium text-text">
                {fmtInt(h.actual)} <span className="text-[12px] font-normal text-text-2">sold</span>
              </p>
              {(h.stockout || h.promo) && (
                <p className="mt-0.5 text-[12px]" style={{ color: h.stockout ? "var(--red)" : "var(--amber)" }}>
                  {h.stockout ? "Stockout day: demand censored" : "On promotion"}
                </p>
              )}
            </>
          )}
          {h.yhat != null && (
            <>
              <p className="tnum mt-0.5 text-[18px] font-medium text-text">
                {fmtInt(h.yhat!)} <span className="text-[12px] font-normal text-text-2">forecast</span>
              </p>
              <p className="tnum mt-0.5 text-[12px] text-text-3">
                {forecast?.interval} band {fmtInt(h.lo!)} to {fmtInt(h.hi!)}
              </p>
            </>
          )}
        </div>
      )}
      </div>
    </div>
  );
}

export function ChartLegend({ items }: { items: { label: string; color: string; shape?: "dot" | "line" | "band" }[] }) {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12.5px] text-text-2">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-1.5">
          <span
            className={i.shape === "line" ? "h-0.5 w-4 rounded-full" : i.shape === "band" ? "h-2.5 w-4 rounded-[3px]" : "size-2.5 rounded-full"}
            style={{ background: i.color, opacity: i.shape === "band" ? 0.3 : 1 }}
          />
          {i.label}
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------ sparkline

export function Sparkline({ values, lo, hi, color = "var(--blue)", height = 44 }: { values: number[]; lo?: number[]; hi?: number[]; color?: string; height?: number }) {
  const W = 200;
  if (values.length < 2) return null;
  const top = Math.max(...values, ...(hi ?? [])) || 1;
  const x = (i: number) => (i / (values.length - 1)) * W;
  const y = (v: number) => height - 2 - (v / top) * (height - 4);
  const line = values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const band =
    lo && hi
      ? hi.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("") +
        lo.map((_, k) => {
          const i = lo.length - 1 - k;
          return `L${x(i).toFixed(1)},${y(lo[i]).toFixed(1)}`;
        }).join("") +
        "Z"
      : "";
  return (
    <svg viewBox={`0 0 ${W} ${height}`} preserveAspectRatio="none" className="block h-11 w-full" aria-hidden="true">
      {band && <path d={band} fill={color} opacity={0.14} />}
      <path d={line} fill="none" stroke={color} strokeWidth={1.75} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  );
}

// ------------------------------------------------------------ diverging bars

export function DriverBars({ drivers }: { drivers: { driver: string; effect_pct: number }[] }) {
  const max = Math.max(1, ...drivers.map((d) => Math.abs(d.effect_pct)));
  return (
    <ul className="flex flex-col gap-2.5">
      {drivers.map((d) => {
        const w = (Math.abs(d.effect_pct) / max) * 50;
        const up = d.effect_pct >= 0;
        return (
          <li key={d.driver} className="grid grid-cols-[minmax(0,150px)_1fr_56px] items-center gap-3 text-[13px]">
            <span className="truncate text-text-2 first-letter:uppercase">{d.driver}</span>
            <span className="relative h-2.5 rounded-full bg-card-2">
              <span className="absolute top-[-3px] bottom-[-3px] left-1/2 w-px bg-line-2" />
              <span
                className="absolute top-0 h-full rounded-full"
                style={{
                  left: up ? "50%" : `${50 - w}%`,
                  width: `${w}%`,
                  background: up ? "var(--blue)" : "var(--amber)",
                }}
              />
            </span>
            <span className="tnum text-right font-medium text-text">
              {up ? "+" : ""}
              {d.effect_pct.toFixed(1)}%
            </span>
          </li>
        );
      })}
    </ul>
  );
}

// ------------------------------------------------------------ service level trade-off

export function TradeoffChart({
  points,
  current,
}: {
  points: { service_level: number; safety_stock: number; annual_holding_cost_of_ss: number }[];
  current?: number;
}) {
  const money = useMoney();
  const [box, width] = useWidth<HTMLDivElement>();
  const H = 190;
  const PAD = { l: 54, r: 14, t: 12, b: 28 };
  const pts = [...points].sort((a, b) => a.service_level - b.service_level);
  if (pts.length < 2) return null;
  const xs = pts.map((p) => p.service_level);
  const x0 = Math.min(...xs);
  const x1 = Math.max(...xs);
  const top = niceTop(Math.max(...pts.map((p) => p.annual_holding_cost_of_ss)) * 1.05);
  const plotW = Math.max(0, width - PAD.l - PAD.r);
  const x = (v: number) => PAD.l + ((v - x0) / (x1 - x0 || 1)) * plotW;
  const y = (v: number) => PAD.t + (1 - v / top) * (H - PAD.t - PAD.b);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${x(p.service_level).toFixed(1)},${y(p.annual_holding_cost_of_ss).toFixed(1)}`).join("");
  const area = `${line}L${x(x1)},${y(0)}L${x(x0)},${y(0)}Z`;
  const cur = current != null ? pts.reduce((b, p) => (Math.abs(p.service_level - current) < Math.abs(b.service_level - current) ? p : b), pts[0]) : null;

  return (
    <div ref={box} style={{ height: H }} className="min-w-0">
      {width > 0 && (
        <svg width={width} height={H} role="img" aria-label="Annual holding cost of safety stock at each service level">
          <defs>
            <linearGradient id="tradeoff-fill" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor="var(--blue)" stopOpacity="0.22" />
              <stop offset="1" stopColor="var(--blue)" stopOpacity="0" />
            </linearGradient>
          </defs>
          {[0, 0.5, 1].map((f) => (
            <g key={f}>
              <line x1={PAD.l} x2={width - PAD.r} y1={y(f * top)} y2={y(f * top)} stroke="var(--line)" strokeDasharray="4 5" />
              <text x={PAD.l - 8} y={y(f * top)} dy="0.35em" textAnchor="end" className="tnum fill-text-3 text-[11px]">
                {money(f * top)}
              </text>
            </g>
          ))}
          <path d={area} fill="url(#tradeoff-fill)" />
          <path d={line} fill="none" stroke="var(--blue)" strokeWidth={2} />
          {pts.map((p) => (
            <g key={p.service_level}>
              <circle cx={x(p.service_level)} cy={y(p.annual_holding_cost_of_ss)} r={cur === p ? 5.5 : 3} fill={cur === p ? "var(--blue)" : "var(--card)"} stroke="var(--blue)" strokeWidth={1.75} />
              <text x={x(p.service_level)} y={H - 8} textAnchor="middle" className="tnum fill-text-2 text-[11px]">
                {Math.round(p.service_level * 1000) / 10}%
              </text>
            </g>
          ))}
          {cur && (
            <text x={x(cur.service_level)} y={y(cur.annual_holding_cost_of_ss) - 12} textAnchor="middle" className="tnum fill-text text-[11.5px] font-medium">
              {fmtInt(cur.safety_stock)} units · {money(cur.annual_holding_cost_of_ss)}/yr
            </text>
          )}
        </svg>
      )}
    </div>
  );
}

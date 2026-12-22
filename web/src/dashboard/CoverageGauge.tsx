import type { ModelHealth } from "../api";
import { hrefFor } from "../shell/router";
import type { Load } from "../shell/useLoad";
import { Card, Empty } from "./Card";
import { fmtPct } from "./format";
import type { ChampionModel } from "./model";

const TICKS = 128;
const R_OUT = 192;
const R_IN = 122;
const W = R_OUT * 2 + 4;
const H = R_OUT + 6;

// pale -> deep blue along the filled part of the arc; token-based so it follows the theme
const mix = (t: number) => `color-mix(in srgb, var(--blue-deep) ${Math.round(12 + 88 * t)}%, var(--blue-soft))`;

function Arc({ value }: { value: number }) {
  const cx = W / 2;
  const cy = R_OUT + 2;
  const filled = Math.round(Math.min(1, Math.max(0, value)) * TICKS);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="block w-full max-w-[388px]" aria-hidden="true">
      {Array.from({ length: TICKS }, (_, i) => {
        const t = i / (TICKS - 1);
        const ang = Math.PI * (1 - t); // left (180deg) to right (0deg)
        const cos = Math.cos(ang);
        const sin = Math.sin(ang);
        const on = i < filled;
        // the first ticks start faint and thin, like the reference's fade-in at the foot of the arc
        const foot = Math.min(1, t / 0.16);
        const tail = Math.min(1, (1 - t) / 0.18);
        const stroke = on ? mix(filled > 1 ? i / (filled - 1) : 1) : "var(--line)";
        const opacity = on ? 0.35 + 0.65 * foot : 0.25 + 0.75 * tail;
        return (
          <line
            key={i}
            x1={cx + cos * R_IN}
            y1={cy - sin * R_IN}
            x2={cx + cos * R_OUT}
            y2={cy - sin * R_OUT}
            stroke={stroke}
            strokeOpacity={opacity}
            strokeWidth={on ? 2 : 1.5}
          />
        );
      })}
    </svg>
  );
}

export function CoverageGauge({ model, health }: { model: Load<ChampionModel>; health: Load<ModelHealth> }) {
  const cov = model.data?.metrics?.coverage_empirical;
  const nominal = model.data?.spec?.alpha != null ? 1 - model.data.spec.alpha : undefined;
  const wape = model.data?.metrics?.wape;
  const h = health.data;
  const refresh = () => {
    model.reload();
    health.reload();
  };

  return (
    <Card id="coverage" title="Forecast Coverage" onRefresh={refresh} href={hrefFor("forecasts")} hrefLabel="Model" ask="Is the forecast model drifting?" className="lg:h-[351px]">
      {cov == null ? (
        model.loading ? (
          <div role="status">
            <span className="sr-only">Loading forecast coverage</span>
            <div className="skeleton mx-auto mt-8 h-[180px] w-full max-w-[388px] animate-pulse" aria-hidden />
          </div>
        ) : (
          <Empty error={!!model.error} title="Coverage unavailable" detail={model.error ?? "The champion model has no backtest coverage."} />
        )
      ) : (
        <>
          <a href={hrefFor("forecasts")} aria-label="Open forecast quality" className="relative mx-auto mt-4 block w-full max-w-[388px] transition-opacity duration-150 hover:opacity-85">
            <Arc value={cov} />
            <div className="absolute inset-x-0 bottom-[6px] text-center">
              <p className="tnum text-[38px] leading-none font-semibold tracking-[-0.02em] text-text">{fmtPct(cov)}</p>
              <p className="mt-3 text-[15px] text-text-2">
                Inside the {nominal != null ? fmtPct(nominal, 0) : "forecast"} band
              </p>
            </div>
          </a>
          <dl className="mt-auto flex items-end justify-between gap-4 pt-4">
            <div>
              <dt className="text-[15px] text-text-2">Backtest WAPE</dt>
              <dd className="tnum mt-1.5 text-[18px] font-medium text-text">{wape != null ? fmtPct(wape) : "–"}</dd>
            </div>
            <div className="text-right">
              <dt className="text-[15px] text-text-2">
                <a href={hrefFor("forecasts", { focus: "drift" })} className="hover:text-blue">Series drifting</a>
              </dt>
              <dd className="tnum mt-1.5 text-[18px] font-medium text-text">
                {h ? `${h.series_drifting} of ${h.series_checked}` : health.loading ? "…" : "–"}
              </dd>
            </div>
          </dl>
        </>
      )}
    </Card>
  );
}

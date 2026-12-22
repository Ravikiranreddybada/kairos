import { CheckCircle, XCircle } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { fetchAccuracy, fetchStoreForecasts, fetchModelHealth, type Catalog } from "../api";
import { Card, Empty, RowsSkeleton } from "../dashboard/Card";
import { fmtDay, fmtInt, fmtPct, isoDay } from "../dashboard/format";
import { modelName, runDate, type ChampionModel } from "../dashboard/model";
import { skuHref } from "../shell/router";
import { useLoad, type Load } from "../shell/useLoad";
import { Sparkline } from "./charts";
import { DataTable, PageHeader, Pill, Stat, titleCase, type Tone } from "./ui";

// Readable names for the GBM's features, so the importance list reads as plain language.
const FEATURE_NAMES: Record<string, string> = {
  dow_mean_8w: "Same weekday, last 8 weeks",
  roll_mean_28: "Mean of the last 28 days",
  roll_mean_91: "Mean of the last 91 days",
  roll_mean_7: "Mean of the last 7 days",
  roll_zero_share_28: "Share of zero-sale days",
  sku_id: "Product identity",
  store_id: "Store identity",
  price_ratio: "Price vs usual price",
  on_promo: "Promotion",
  dow: "Day of week",
  doy_cos: "Time of year",
  doy_sin: "Time of year (phase)",
  festival: "Festival window",
};
const featureName = (k: string) => FEATURE_NAMES[k] ?? titleCase(k);

const patternTone = (p?: string): Tone => (p === "smooth" ? "green" : p === "erratic" ? "amber" : p === "intermittent" ? "violet" : p === "lumpy" ? "red" : "quiet");
const PAGE_SIZE = 24;

export function ForecastsPage({ store, model, catalog, focus }: { store: string; model: Load<ChampionModel>; catalog: Load<Catalog>; focus?: string }) {
  const health = useLoad((s) => fetchModelHealth(s, 12), []);
  const accuracy = useLoad((s) => fetchAccuracy(s), []);
  const m = model.data;
  const patterns = (m?.demand_patterns ?? []).filter((p) => p.store_id === store);
  const [index, setIndex] = useState(0);
  const pageIndex = Math.min(index, Math.max(0, Math.ceil(patterns.length / PAGE_SIZE) - 1));
  const offset = pageIndex * PAGE_SIZE;
  const visible = patterns.slice(offset, offset + PAGE_SIZE);
  const skus = visible.map((p) => p.sku_id);
  const forecasts = useLoad(
    (s) => fetchStoreForecasts(store, skus, s),
    [store, m?.run_id, JSON.stringify(skus)],
    skus.length > 0,
  );
  const bySku = new Map(forecasts.data?.map((row) => [row.sku_id, row]));

  const metrics = m?.metrics;
  const nominal = m?.spec?.alpha != null ? 1 - m.spec.alpha : undefined;
  const pending = model.error ? "–" : "…";
  const promoted = m ? runDate(m.run_id) : null;
  const h = health.data;
  const imp = Object.entries((m as { feature_importance?: Record<string, number> } | undefined)?.feature_importance ?? {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8);
  const impMax = imp[0]?.[1] ?? 1;
  const cat = new Map((catalog.data?.skus ?? []).map((k) => [k.sku_id, k]));

  // ?focus=drift (or gates, importance) brings that card into view once it has content.
  const ready = !!h && !!m;
  useEffect(() => {
    if (focus && ready) document.getElementById(focus)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [focus, ready]);

  return (
    <div className="rise flex flex-col gap-4 lg:gap-[22px]">
      <PageHeader
        title={`Forecasts at ${store}`}
        sub={
          m
            ? `Champion ${modelName(m.spec?.regular)}${promoted ? `, promoted ${fmtDay(new Date(Date.UTC(promoted.getUTCFullYear(), promoted.getUTCMonth(), promoted.getUTCDate())))}` : ""}. ${
                m.spec?.horizon_days ?? 28
              }-day horizon, trained on ${fmtInt(m.data?.rows ?? 0)} rows through ${m.data?.end ? fmtDay(isoDay(m.data.end)) : "the latest load"}.`
            : model.error ?? "Loading the champion model"
        }
        ask="Is the forecast model drifting?"
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5 lg:gap-4">
        <Stat label="Backtest WAPE" value={metrics?.wape != null ? fmtPct(metrics.wape) : pending} sub="Lower is better" />
        <Stat
          label="MASE"
          value={metrics?.mase != null ? metrics.mase.toFixed(2) : pending}
          note={metrics?.mase != null ? (metrics.mase < 1 ? "beats naive" : "worse than naive") : undefined}
          tone={metrics?.mase != null && metrics.mase < 1 ? "green" : "red"}
          sub="Against a seasonal-naive forecast"
        />
        <Stat label="Bias" value={metrics?.bias != null ? `${metrics.bias >= 0 ? "+" : ""}${fmtPct(metrics.bias, 2)}` : pending} sub="Over-forecast is positive" />
        <Stat
          label="Interval coverage"
          value={metrics?.coverage_empirical != null ? fmtPct(metrics.coverage_empirical) : pending}
          note={nominal != null ? `target ${fmtPct(nominal, 0)}` : undefined}
          tone="blue"
          sub="Actuals inside the band"
        />
        <Stat
          label="Series drifting"
          value={h ? `${h.series_drifting} of ${h.series_checked}` : health.error ? "–" : "…"}
          note={h ? titleCase(h.status) : undefined}
          tone={h?.status === "ok" ? "green" : "amber"}
          sub={h ? `Champion ${h.champion_age_days.toFixed(0)} days old` : "Last 28 days vs forecast"}
        />
      </div>

      <Card id="by-sku" title={`Next 28 days by SKU at ${store}`} onRefresh={m ? forecasts.reload : model.reload}>
        {model.error ? (
          <Empty error title="Champion model unavailable" detail={model.error} onRetry={model.reload} />
        ) : !m ? (
          <div role="status" className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            <span className="sr-only">Loading SKU forecasts</span>
            {Array.from({ length: 12 }, (_, index) => <div key={index} aria-hidden className="skeleton h-[145px] animate-pulse rounded-[18px]" />)}
          </div>
        ) : !skus.length ? (
          <Empty title="No series for this store" detail="The champion was not trained on this store." />
        ) : forecasts.error ? (
          <Empty error title="SKU forecasts unavailable" detail={forecasts.error} onRetry={forecasts.reload} />
        ) : (
          <ul className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {visible.map((p) => {
              const k = p.sku_id;
              const f = bySku.get(k);
              return (
                <li key={k}>
                  <a
                    href={skuHref(store, k)}
                    className="block min-h-[145px] rounded-[18px] bg-card-2 p-4 transition-[background-color,transform] duration-150 hover:bg-line active:scale-[0.99]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[15px] font-medium text-text">{k}</span>
                      <Pill tone={patternTone(p?.pattern)}>{p?.pattern ?? "–"}</Pill>
                    </div>
                    <p className="mt-0.5 truncate text-[12.5px] text-text-3">{cat.get(k) ? titleCase(cat.get(k)!.category) : " "}</p>
                    <div className="mt-2">
                      {f ? (
                        <Sparkline values={f.daily.map((d) => d.yhat)} lo={f.daily.map((d) => d.lo)} hi={f.daily.map((d) => d.hi)} color="var(--violet)" />
                      ) : forecasts.loading ? (
                        <div className="skeleton h-11 animate-pulse rounded-[10px]" />
                      ) : (
                        <p className="flex h-11 items-center text-[12.5px] text-text-3">Forecast unavailable</p>
                      )}
                    </div>
                    <p className="tnum mt-2 flex items-baseline justify-between text-[12.5px] text-text-2">
                      <span>
                        <span className="text-[17px] font-medium text-text">{f ? fmtInt(f.total_units) : "–"}</span> units
                      </span>

                    </p>
                  </a>
                </li>
              );
            })}
          </ul>
        )}
        {patterns.length > PAGE_SIZE && (
          <nav aria-label="Forecast pages" className="mt-4 flex flex-wrap items-center gap-3 text-sm">
            <button type="button" disabled={pageIndex === 0} onClick={() => setIndex(pageIndex - 1)} className="rounded-lg border border-line-2 px-3 py-2 disabled:opacity-50">Previous</button>
            <span role="status">{offset + 1}–{offset + visible.length} of {patterns.length} SKUs</span>
            <button type="button" disabled={offset + PAGE_SIZE >= patterns.length} onClick={() => setIndex(pageIndex + 1)} className="rounded-lg border border-line-2 px-3 py-2 disabled:opacity-50">Next</button>
          </nav>
        )}
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[3fr_2fr] lg:gap-[22px]">
        <Card id="drift" title="Drift watch" onRefresh={health.reload}>
          {h?.worst ? (
            <div className="mt-3 flex flex-col gap-3">
              <DataTable
                caption="Series whose recent demand moved away from the forecast"
                rows={h.worst}
                rowKey={(r) => `${r.store_id}/${r.sku_id}`}
                rowHref={(r) => skuHref(r.store_id, r.sku_id)}
                initialSort={{ key: "shift", dir: "desc" }}
                columns={[
                  { key: "series", label: "Series", render: (r) => `${r.sku_id} at ${r.store_id}`, sort: (r) => r.sku_id },
                  { key: "psi", label: "PSI", align: "r", render: (r) => r.psi.toFixed(2), sort: (r) => r.psi },
                  {
                    key: "shift",
                    label: "Level shift",
                    align: "r",
                    render: (r) => (
                      <span style={{ color: Math.abs(r.level_shift_pct) >= 20 ? "var(--red)" : undefined }}>
                        {r.level_shift_pct > 0 ? "+" : ""}
                        {r.level_shift_pct.toFixed(1)}%
                      </span>
                    ),
                    sort: (r) => Math.abs(r.level_shift_pct),
                  },
                  { key: "state", label: "", render: (r) => (r.drifting ? <Pill tone="amber">Drifting</Pill> : <Pill tone="green">Stable</Pill>) },
                ]}
              />
              {h.recommendation && <p className="rounded-[14px] bg-card-2 px-4 py-3 text-[13px] text-text-2">{h.recommendation}</p>}
            </div>
          ) : health.loading ? (
            <RowsSkeleton rows={6} height={44} />
          ) : (
            <Empty error title="Drift check unavailable" detail={health.error} onRetry={health.reload} />
          )}
        </Card>

        <div className="flex flex-col gap-4 lg:gap-[22px]">
          <Card id="gates" title="Release gates">
            {m?.gates?.length ? (
              <ul className="mt-3 flex flex-col gap-2">
                {m.gates.map((g) => (
                  <li key={g.name} className="flex items-start gap-3 rounded-[14px] bg-card-2 px-3 py-2.5">
                    {g.passed ? <CheckCircle size={20} weight="fill" className="mt-px shrink-0 text-green" /> : <XCircle size={20} weight="fill" className="mt-px shrink-0 text-red" />}
                    <span className="min-w-0">
                      <span className="block text-[13.5px] font-medium text-text">{titleCase(g.name)}</span>
                      <span className="block text-[12.5px] text-text-2">{g.name === "beats_champion" && g.detail === "no champion yet" ? "First release. No previous champion for comparison." : g.detail}</span>
                    </span>
                  </li>
                ))}
              </ul>
            ) : model.loading ? (
              <RowsSkeleton rows={5} height={52} />
            ) : (
              <Empty title="No gate results" detail={model.error} />
            )}
          </Card>

          <Card id="importance" title="What the model listens to">
            {imp.length ? (
              <ul className="mt-4 flex flex-col gap-2.5">
                {imp.map(([k, v]) => (
                  <li key={k} className="grid grid-cols-[minmax(0,1fr)_90px_44px] items-center gap-3 text-[13px]">
                    <span className="truncate text-text-2">{featureName(k)}</span>
                    <span className="h-2 overflow-hidden rounded-full bg-card-2">
                      <span className="block h-full rounded-full bg-blue" style={{ width: `${(v / impMax) * 100}%` }} />
                    </span>
                    <span className="tnum text-right font-medium text-text">{fmtPct(v, 0)}</span>
                  </li>
                ))}
              </ul>
            ) : model.loading ? (
              <RowsSkeleton rows={6} height={20} />
            ) : (
              <Empty title="No feature importance" detail={model.error ?? "The champion is not a gradient-boosted model."} />
            )}
          </Card>
        </div>
      </div>

      {accuracy.data && accuracy.data.length > 0 && (
        <Card id="accuracy" title="Accuracy in production">
          <div className="mt-3">
            <DataTable
              caption="Served forecasts scored against realised sales"
              rows={accuracy.data}
              rowKey={(r) => JSON.stringify(r)}
              columns={Object.keys(accuracy.data[0])
                .slice(0, 8)
                .map((key) => ({
                  key,
                  label: titleCase(key),
                  align: typeof accuracy.data![0][key] === "number" ? ("r" as const) : ("l" as const),
                  render: (r: Record<string, unknown>) => {
                    const v = r[key];
                    return typeof v === "number" ? (Math.abs(v) < 2 && key !== "n" ? v.toFixed(3) : fmtInt(v)) : String(v ?? "–");
                  },
                  sort: (r: Record<string, unknown>) => (typeof r[key] === "number" ? (r[key] as number) : String(r[key] ?? "")),
                }))}
            />
          </div>
        </Card>
      )}
    </div>
  );
}

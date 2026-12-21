import { useMoney } from "../currency";
import { PlanningSettingsCard } from "./PlanningSettingsCard";
import { CheckCircle, ClipboardText, Spinner, WarningCircle, WaveSine } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import {
  type Catalog,
  type Worklist,
  fetchExplain,
  fetchForecast,
  fetchNetwork,
  fetchPolicy,
  fetchProposals,
  fetchSales,
  fetchSkuAnomalies,
  fetchStress,
  fetchWhatIf,
  proposeOrder,
  fetchCostComparison,
} from "../api";
import { Card, Empty, RowsSkeleton } from "../dashboard/Card";
import { fmtActor, fmtDate, fmtDay, fmtInt, fmtPct, fmtStamp, isoDay } from "../dashboard/format";
import { hrefFor, skuForQuestion, skuHref, storeForQuestion } from "../shell/router";
import { useLoad, type Load } from "../shell/useLoad";
import { ChartLegend, DriverBars, HistoryForecastChart, TradeoffChart } from "./charts";
import { DataTable, PageHeader, Pill, Segmented, Slider, Stat, titleCase, type Tone } from "./ui";

const riskTone = (p: number): Tone => (p >= 0.5 ? "red" : p >= 0.2 ? "amber" : "green");
const statusTone = (s: string): Tone => (s === "approved" ? "green" : s === "rejected" ? "red" : "amber");

type Range = "30" | "90" | "180";
type Level = "class" | "0.9" | "0.95" | "0.98" | "0.99";

export function SkuPage({ store, sku, catalog, worklist, signedIn, canPlan, onPolicySaved }: {
  store: string;
  sku: string;
  catalog: Load<Catalog>;
  worklist: Load<Worklist>;
  signedIn: boolean;
  canPlan: boolean;
  onPolicySaved: () => void;
}) {
  const fmtMoney = useMoney();
  const [range, setRange] = useState<Range>("90");
  const [level, setLevel] = useState<Level>("class");
  const [policyVersion, setPolicyVersion] = useState(0);
  const serviceLevel = level === "class" ? undefined : Number(level);

  const meta = catalog.data?.stores.some((s) => s.store_id === store) ? catalog.data.skus.find((k) => k.sku_id === sku) : undefined;
  const sales = useLoad((s) => fetchSales(store, sku, Number(range), s), [store, sku, range], !!meta);
  const forecast = useLoad((s) => fetchForecast(store, sku, 28, s), [store, sku], !!meta);
  const explain = useLoad((s) => fetchExplain(store, sku, s), [store, sku], !!meta);
  const policy = useLoad((s) => fetchPolicy(store, sku, serviceLevel, s), [store, sku, serviceLevel], !!meta);
  const network = useLoad((s) => fetchNetwork(sku, s, serviceLevel), [sku, serviceLevel], !!meta);
  const anomalies = useLoad((s) => fetchSkuAnomalies(store, sku, s), [store, sku], !!meta);
  const proposals = useLoad((s) => fetchProposals(store, 10, s, { sku }), [store, sku], !!meta);

  const line = worklist.data?.items.find((i) => i.sku_id === sku);
  const d = policy.data?.decision;
  const fc = forecast.data;

  useEffect(() => {
    document.title = `${sku} · ${store} · Kairos`;
  }, [sku, store]);

  if (!meta) {
    return (
      <div className="grid gap-4">
        <PageHeader title={`${sku} at ${store}`} back={{ href: hrefFor("inventory"), label: "Inventory" }} />
        {catalog.loading ? (
          <p role="status" className="text-text-2">Loading product details</p>
        ) : (
          <Card id="sku-unavailable" title="Product details">
            <Empty
              error={!!catalog.error}
              title={catalog.error ? "Could not load the catalog" : "Store or SKU unavailable"}
              detail={catalog.error ?? "Choose an available store and SKU from Inventory."}
              onRetry={catalog.error ? catalog.reload : undefined}
            />
          </Card>
        )}
      </div>
    );
  }

  const status: { tone: Tone; text: string } | null = d
    ? d.should_order
      ? { tone: "red", text: d.order_qty > 0 ? "Order now" : "Order blocked" }
      : d.stockout_probability >= 0.2
        ? { tone: "amber", text: "Watch" }
        : { tone: "green", text: "Covered" }
    : null;

  const orderValue = d && meta ? d.order_qty * meta.unit_cost : line?.order_value;

  return (
    <div className="rise flex flex-col gap-4 lg:gap-[22px]">
      <PageHeader
        back={{ href: hrefFor("inventory"), label: "Inventory" }}
        title={
          <span className="flex flex-wrap items-center gap-3">
            {sku}
            <span className="text-text-3">at {store}</span>
            {status && <Pill tone={status.tone}>{status.text}</Pill>}
          </span>
        }
        sub={
          (
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span>{titleCase(meta.category)}</span>
              <span className="text-text-3">·</span>
              <span>Supplied by {meta.supplier ?? meta.supplier_id}</span>
              {meta.lead_time_mean_days != null && (
                <>
                  <span className="text-text-3">·</span>
                  <span className="tnum">
                    {(policy.data?.inputs.lead_time_mean ?? meta.lead_time_mean_days).toFixed(1)}±{(policy.data?.inputs.lead_time_std ?? meta.lead_time_std_days ?? 0).toFixed(1)} day lead time
                  </span>
                </>
              )}
              {line && (
                <>
                  <span className="text-text-3">·</span>
                  <span>Class {line.abc_xyz}</span>
                </>
              )}
              <span className="text-text-3">·</span>
              <span className="tnum">
                {fmtMoney(meta.unit_cost)} cost, {fmtMoney(meta.base_price)} price
              </span>
            </span>
          )
        }
        ask={`Should we reorder ${skuForQuestion(sku)} at ${storeForQuestion(store)}?`}
      >
        {serviceLevel != null && <Pill tone="blue">Service level preview</Pill>}
        {serviceLevel == null && d?.should_order && d.order_qty > 0 && !policy.loading && (
          canPlan ? <ProposeButton store={store} sku={sku} onDone={proposals.reload} />
            : signedIn ? <p className="text-sm text-text-2">Your account needs planner access to propose this order.</p>
              : <a href={hrefFor("sign-in", { next: skuHref(store, sku) })} className="text-sm text-blue-deep underline">Sign in with planner access to propose this order</a>
        )}
      </PageHeader>

      {/* key numbers */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6 lg:gap-4">
        <Stat
          label="Stockout risk"
          value={d ? fmtPct(d.stockout_probability, 0) : policy.error ? "–" : "…"}
          tone={d ? riskTone(d.stockout_probability) : "quiet"}
          note={d ? (d.stockout_probability >= 0.5 ? "high" : d.stockout_probability >= 0.2 ? "elevated" : "low") : undefined}
          sub="Within the lead time"
        />
        <Stat
          label="Inventory position"
          value={d ? fmtInt(d.inventory_position) : policy.error ? "–" : "…"}
          note={d ? `ROP ${fmtInt(d.reorder_point)}` : undefined}
          tone={d && d.inventory_position < d.reorder_point ? "red" : "green"}
          sub="Usable on hand + on order"
        />
        <Stat label="Safety stock" value={d ? fmtInt(d.safety_stock) : policy.error ? "–" : "…"} sub={d ? `At ${fmtPct(d.service_level, 1)} service` : "units"} />
        <Stat label="Days of cover" value={d ? (d.days_of_cover?.toFixed(1) ?? "–") : policy.error ? "–" : "…"} tone={d?.days_of_cover != null && d.days_of_cover < 7 ? "red" : "quiet"} sub="At forecast demand" />
        <Stat
          label="Suggested order"
          value={d ? fmtInt(d.order_qty) : policy.error ? "–" : "…"}
          note={orderValue != null && d?.should_order ? fmtMoney(orderValue) : undefined}
          tone="violet"
          sub={d ? `EOQ ${fmtInt(d.eoq)} units` : "units"}
        />
        <Stat
          label="Next 28 days"
          value={fc ? fmtInt(fc.total_units) : forecast.error ? "–" : "…"}
          sub="units forecast"
        />
      </div>

      {canPlan && <PlanningSettingsCard store={store} sku={sku} onSaved={() => { policy.reload(); network.reload(); worklist.reload(); onPolicySaved(); setPolicyVersion((v) => v + 1); }} />}

      <CostComparisonCard store={store} sku={sku} policyVersion={policyVersion} />

      {/* history + forecast */}
      <Card
        id="sales"
        title="Sales history and forecast"
        aside={
          <Segmented
            label="History window"
            value={range}
            onChange={setRange}
            options={[
              { value: "30", label: "30 d" },
              { value: "90", label: "90 d" },
              { value: "180", label: "180 d" },
            ]}
          />
        }
      >
        <div className="mt-3">
          <ChartLegend
            items={[
              { label: "Units sold", color: "var(--blue)" },
              { label: "Promotion", color: "var(--amber)" },
              { label: "Stockout (censored)", color: "var(--red)" },
              { label: "Forecast", color: "var(--violet)", shape: "line" },
              { label: fc ? `${fc.interval} interval` : "Interval", color: "var(--violet)", shape: "band" },
            ]}
          />
        </div>
        <div className="mt-3">
          {sales.data ? (
            <HistoryForecastChart sales={sales.data.daily} forecast={fc} />
          ) : sales.loading ? (
            <div className="skeleton h-[300px] animate-pulse rounded-[16px]" />
          ) : (
            <Empty error title="Sales history unavailable" detail={sales.error} onRetry={sales.reload} />
          )}
        </div>
        {forecast.error && <Empty error title="Forecast unavailable" detail={forecast.error} onRetry={forecast.reload} />}
        {sales.data && <SalesFacts days={sales.data.daily} />}
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 lg:gap-[22px]">
        <Card id="drivers" title="What drives this forecast">
          {explain.data ? (
            <div className="mt-4 flex flex-1 flex-col gap-5">
              <p className="text-[13.5px] text-pretty text-text-2">
                The published {explain.data.served_model} forecast averages <strong className="text-text">{explain.data.served_units_per_day.toFixed(1)} units/day</strong>.
              </p>
              {Object.entries(explain.data.components ?? {}).filter(([, weight]) => weight > 0).map(([model, weight]) => (
                <p key={model} className="text-sm text-text-2">{model} {fmtPct(weight)}</p>
              ))}
              {explain.data.drivers.length > 0 && <DriverBars drivers={explain.data.drivers} />}
              {explain.data.note && <p className="text-[12.5px] text-text-3">{explain.data.note}</p>}
            </div>
          ) : explain.loading ? (
            <RowsSkeleton rows={5} height={22} />
          ) : (
            <Empty error title="No explanation available" detail={explain.error} onRetry={explain.reload} />
          )}
        </Card>

        <Card
          id="policy"
          title="Service level trade-off"
          aside={
            <Segmented
              label="Service level"
              value={level}
              onChange={setLevel}
              options={[
                { value: "class", label: "Saved target" },
                { value: "0.9", label: "90%" },
                { value: "0.95", label: "95%" },
                { value: "0.98", label: "98%" },
                { value: "0.99", label: "99%" },
              ]}
            />
          }
        >
          {policy.data ? (
            <div className="mt-3 flex flex-1 flex-col gap-3">
              <TradeoffChart points={policy.data.tradeoff} current={policy.data.decision.service_level} />
              <p className="text-[13px] text-pretty text-text-2">{policy.data.decision.rationale}</p>
              <p className="tnum text-[12.5px] text-text-3">
                Demand {policy.data.inputs.daily_mean.toFixed(1)}±{policy.data.inputs.daily_sigma.toFixed(1)}/day · lead time{" "}
                {policy.data.inputs.lead_time_mean.toFixed(1)}±{policy.data.inputs.lead_time_std.toFixed(1)} days · safety stock costs{" "}
                {fmtMoney(policy.data.decision.annual_holding_cost_of_ss)}/yr to hold
              </p>
            </div>
          ) : policy.loading ? (
            <div className="skeleton mt-4 h-[190px] animate-pulse rounded-[16px]" />
          ) : (
            <Empty error title="Policy unavailable" detail={policy.error} onRetry={policy.reload} />
          )}
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 lg:gap-[22px]">
        <StressCard store={store} sku={sku} policyVersion={policyVersion} />
        <PromoCard store={store} sku={sku} />
      </div>

      <Card id="network" title={`${sku} across stores`}>
        {network.data ? (
          <div className="mt-3 flex flex-col gap-3">
            <DataTable
              caption={`${sku} demand and safety stock at each store`}
              rows={network.data.stores}
              rowKey={(r) => r.store_id}
              rowHref={(r) => skuHref(r.store_id, sku)}
              initialSort={{ key: "mean", dir: "desc" }}
              columns={[
                { key: "store", label: "Store", render: (r) => (r.store_id === store ? `${r.store_id} (this store)` : r.store_id), sort: (r) => r.store_id },
                { key: "mean", label: "Mean demand / day", align: "r", render: (r) => r.daily_mean.toFixed(1), sort: (r) => r.daily_mean },
                {
                  key: "sigma",
                  label: "Std dev / day",
                  align: "r",
                  render: (r) => ((r as { daily_sigma?: number }).daily_sigma ?? 0).toFixed(1),
                  sort: (r) => (r as { daily_sigma?: number }).daily_sigma ?? 0,
                },
                { key: "ss", label: "Safety stock, store-direct", align: "r", render: (r) => fmtInt(r.store_direct_ss), sort: (r) => r.store_direct_ss },
                { key: "leg", label: "Safety stock with a DC", align: "r", render: (r) => fmtInt(r.store_leg_ss), sort: (r) => r.store_leg_ss },
              ]}
            />
            <p className="rounded-[14px] bg-card-2 px-4 py-3 text-[13px] text-pretty text-text-2">
              <span className="font-medium text-text">DC pooling: </span>
              {network.data.verdict}.
            </p>
          </div>
        ) : network.loading ? (
          <RowsSkeleton rows={4} height={44} />
        ) : (
          <Empty error title="Network view unavailable" detail={network.error} onRetry={network.reload} />
        )}
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 lg:gap-[22px]">
        <Card id="anomalies" title="Demand anomalies" onRefresh={anomalies.reload}>
          {anomalies.data ? (
            anomalies.data.anomalies.length ? (
              <ul className="mt-3 flex flex-col gap-2">
                {anomalies.data.anomalies.slice(0, 6).map((a) => (
                  <li key={a.date} className="flex items-center gap-3 rounded-[14px] bg-card-2 px-3 py-2.5">
                    <span className="grid size-9 shrink-0 place-items-center rounded-full bg-amber-soft text-amber">
                      <WaveSine size={18} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13.5px] font-medium text-text">
                        {fmtDate(isoDay(a.date))}: {fmtInt(a.units_sold)} sold vs {a.baseline.toFixed(1)} expected
                      </span>
                      <span className="block truncate text-[12px] text-text-2">{a.explained_by ? `Explained by ${a.explained_by}` : "No known cause"}</span>
                    </span>
                    <span className="tnum text-[12px] text-text-3">{a.score.toFixed(1)}σ</span>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty title="No anomalies" detail="Sales for this series stayed inside the expected range." />
            )
          ) : anomalies.loading ? (
            <RowsSkeleton rows={3} height={54} />
          ) : (
            <Empty error title="Anomaly scan unavailable" detail={anomalies.error} onRetry={anomalies.reload} />
          )}
        </Card>

        <Card id="decisions" title="Decisions on this SKU" onRefresh={proposals.reload}>
          {proposals.data ? (
            proposals.data.items.length ? (
              <ul className="mt-3 flex flex-col gap-2">
                {proposals.data.items.map((p) => (
                  <li key={p.id} className="flex items-center gap-3 rounded-[14px] bg-card-2 px-3 py-2.5">
                    <span className="grid size-9 shrink-0 place-items-center rounded-full bg-blue-soft text-blue">
                      <ClipboardText size={18} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="tnum block text-[13.5px] font-medium text-text">
                        {fmtInt(p.final_qty ?? p.recommended_qty ?? 0)} units
                        {p.final_qty != null && p.recommended_qty != null && p.final_qty !== p.recommended_qty && (
                          <span className="font-normal text-text-3"> (recommended {fmtInt(p.recommended_qty)})</span>
                        )}
                      </span>
                      <span className="block truncate text-[12px] text-text-2">
                        {p.id} · {fmtStamp(new Date(p.created_at * 1000))}
                        {p.proposed_by ? ` · by ${fmtActor(p.proposed_by)}` : ""}
                      </span>
                    </span>
                    <Pill tone={statusTone(p.status)}>{titleCase(p.status)}</Pill>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty
                title="No decisions yet"
                detail={d?.should_order ? (canPlan ? "Propose the suggested order for a second person to review." : "Proposing the suggested order requires planner access.") : "No order is recommended for this SKU right now."}
              />
            )
          ) : proposals.loading ? (
            <RowsSkeleton rows={3} height={54} />
          ) : (
            <Empty error title="Decision ledger unavailable" detail={proposals.error} onRetry={proposals.reload} />
          )}
        </Card>
      </div>
    </div>
  );
}

function SalesFacts({ days }: { days: { units_sold: number; stockout: boolean; on_promo: boolean }[] }) {
  const open = days.filter((d) => !d.stockout);
  const mean = open.length ? open.reduce((s, d) => s + d.units_sold, 0) / open.length : 0;
  const stockouts = days.length - open.length;
  const promos = days.filter((d) => d.on_promo).length;
  const total = days.reduce((s, d) => s + d.units_sold, 0);
  return (
    <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-4 sm:grid-cols-4">
      {[
        ["Units sold", fmtInt(total)],
        ["Mean per open day", mean.toFixed(1)],
        ["Stockout days", `${stockouts} of ${days.length}`],
        ["Promotion days", String(promos)],
      ].map(([k, v]) => (
        <div key={k}>
          <dt className="text-[12.5px] text-text-3">{k}</dt>
          <dd className="tnum mt-0.5 text-[16px] font-medium text-text">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function ProposeButton({ store, sku, onDone }: { store: string; sku: string; onDone: () => void }) {
  const [state, setState] = useState<{ phase: "idle" | "busy" | "done" | "error"; msg?: string }>({ phase: "idle" });
  if (state.phase === "done")
    return (
      <span className="inline-flex h-10 items-center gap-2 rounded-full bg-green-soft px-4 text-[13.5px] font-medium text-green">
        <CheckCircle size={17} />
        Proposed {state.msg}
      </span>
    );
  return (
    <span className="flex items-center gap-2">
      {state.phase === "error" && (
        <span className="inline-flex max-w-[280px] items-center gap-1.5 text-[12.5px] text-red" role="alert">
          <WarningCircle size={15} className="shrink-0" />
          <span className="truncate">{state.msg}</span>
        </span>
      )}
      <button
        type="button"
        disabled={state.phase === "busy"}
        onClick={async () => {
          setState({ phase: "busy" });
          try {
            const p = await proposeOrder(store, sku);
            setState({ phase: "done", msg: p.id });
            onDone();
          } catch (e) {
            setState({ phase: "error", msg: (e as Error).message });
          }
        }}
        className="inline-flex h-10 items-center gap-2 rounded-full bg-blue-action px-4 text-[13.5px] font-medium text-white transition-[filter,transform] duration-150
          hover:brightness-110 active:scale-[0.98] disabled:opacity-70"
      >
        {state.phase === "busy" ? <Spinner size={17} className="animate-spin" /> : <ClipboardText size={17} />}
        Propose this order
      </button>
    </span>
  );
}

function StressCard({ store, sku, policyVersion }: { store: string; sku: string; policyVersion: number }) {
  const [delay, setDelay] = useState(3);
  const [shock, setShock] = useState(20);
  const [scenario, setScenario] = useState<{ lead_time_delay_days: number; demand_shock_pct: number }>();
  const stress = useLoad((s) => fetchStress(store, sku, scenario!, s), [store, sku, scenario, policyVersion], !!scenario);
  const r = stress.data;
  type Side = NonNullable<typeof r>["disrupted"];
  const rows: [string, (x: Side) => number, (v: number) => string, boolean][] = [
    ["Stockout probability, 28 days", (x) => x.prob_stockout_in_horizon, (v) => fmtPct(v, 0), true],
    ["Expected stockout days", (x) => x.expected_stockout_days, (v) => v.toFixed(1), true],
    ["Fill rate", (x) => x.fill_rate, (v) => fmtPct(v, 1), false],
    ["Expected lost units", (x) => x.expected_lost_units, fmtInt, true],
    ["Ending stock (median)", (x) => x.ending_on_hand_p50, fmtInt, false],
  ];
  return (
    <Card id="stress" title="Supply risk simulator">
      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Slider label="Supplier delay" value={delay} min={0} max={21} step={1} format={(v) => `+${v} day${v === 1 ? "" : "s"}`} onChange={setDelay} />
        <Slider label="Demand shock" value={shock} min={-50} max={150} step={5} format={(v) => `${v > 0 ? "+" : ""}${v}%`} onChange={setShock} />
      </div>
      <button type="button" className="mt-4 w-fit rounded-xl border border-line-2 px-4 py-2 text-sm" onClick={() => setScenario({ lead_time_delay_days: delay, demand_shock_pct: shock })} disabled={stress.loading}>Run supply simulation</button>
      {r ? (
        <div className={`mt-4 transition-opacity duration-150 ${stress.loading ? "opacity-60" : ""}`}>
          <table className="w-full text-[13.5px]">
            <caption className="sr-only">Baseline against the disrupted scenario</caption>
            <thead>
              <tr className="text-[12px] text-text-3">
                <th className="pb-2 text-left font-normal" />
                <th className="pb-2 text-right font-normal">Baseline</th>
                <th className="pb-2 text-right font-normal">With disruption</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, get, fmt, worseUp]) => {
                const a = fmt(get(r.baseline));
                const b = fmt(get(r.disrupted));
                const worse = (get(r.disrupted) - get(r.baseline)) * (worseUp ? 1 : -1);
                const color = a === b ? "var(--text)" : worse > 0 ? "var(--red)" : "var(--green)";
                return (
                  <tr key={label} className="border-t border-line">
                    <td className="py-2 text-text-2">{label}</td>
                    <td className="tnum py-2 text-right text-text">{a}</td>
                    <td className="tnum py-2 text-right font-medium" style={{ color }}>
                      {b}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="mt-3 rounded-[14px] bg-card-2 px-4 py-3 text-[13px] text-pretty text-text-2">
            Risk moves <strong className="tnum font-medium text-text">{r.stockout_risk_change_pts > 0 ? "+" : ""}{r.stockout_risk_change_pts.toFixed(1)} pts</strong>.
            To hold service under this scenario, order{" "}
            <strong className="tnum font-medium text-text">{fmtInt(r.recommended_order_now)} units</strong> now.{" "}
            <span className="text-text-3">
              {fmtInt(r.baseline.n_paths)} simulated paths over {r.baseline.horizon_days} days.
            </span>
          </p>
        </div>
      ) : stress.loading ? (
        <RowsSkeleton rows={5} height={30} />
      ) : (
        stress.error ? <Empty error title="Simulation unavailable" detail={stress.error} onRetry={stress.reload} /> : null
      )}
    </Card>
  );
}

function PromoCard({ store, sku }: { store: string; sku: string }) {
  const [days, setDays] = useState(7);
  const [appliedDays, setAppliedDays] = useState<number>();
  const w = useLoad((s) => fetchWhatIf(store, sku, appliedDays!, s), [store, sku, appliedDays], appliedDays !== undefined);
  const r = w.data;
  const max = r ? Math.max(r.baseline_units, r.promo_units ?? 0, 1) : 1;
  return (
    <Card id="promo" title="Promotion what-if">
      <div className="mt-4">
        <Slider label="Promotion length" value={days} min={1} max={14} step={1} format={(v) => `${v} day${v === 1 ? "" : "s"}`} onChange={setDays} />
      </div>
      <button type="button" className="mt-4 w-fit rounded-xl border border-line-2 px-4 py-2 text-sm" onClick={() => setAppliedDays(days)} disabled={w.loading || appliedDays === days}>Run promotion scenario</button>
      {r ? (
        <div className={`mt-5 flex flex-1 flex-col gap-4 transition-opacity duration-150 ${w.loading ? "opacity-60" : ""}`}>
          {[
            ["Without promotion", r.baseline_units, "var(--blue)"],
            ["With promotion", r.promo_units, "var(--violet)"],
          ].filter(([, v]) => v !== null).map(([label, v, c]) => (
            <div key={label as string}>
              <div className="flex justify-between text-[13px]">
                <span className="text-text-2">{label}</span>
                <span className="tnum font-medium text-text">{fmtInt(v as number)} units</span>
              </div>
              <div className="mt-1.5 h-3 overflow-hidden rounded-full bg-card-2">
                <div className="h-full rounded-full transition-[width] duration-300" style={{ width: `${((v as number) / max) * 100}%`, background: c as string }} />
              </div>
            </div>
          ))}
          <p className="text-sm text-text">
            {r.uplift_pct == null ? "Insufficient history to estimate uplift." :
              `Estimated uplift ${r.uplift_pct.toFixed(1)}% · 95% interval ${r.uplift_estimate.promo_ci_low_pct}% to ${r.uplift_estimate.promo_ci_high_pct}%`}
          </p>
          <p className="text-[12.5px] text-text-3">
            Starting {fmtDay(isoDay(r.start_date))}, for {r.days} days. Estimates use historical sales at a 15% discount.
          </p>
        </div>
      ) : w.loading ? (
        <RowsSkeleton rows={3} height={30} />
      ) : (
        w.error ? <Empty error title="What-if unavailable" detail={w.error} onRetry={w.reload} /> : null
      )}
    </Card>
  );
}

function CostComparisonCard({ store, sku, policyVersion }: { store: string; sku: string; policyVersion: number }) {
  const [open, setOpen] = useState(false);
  const result = useLoad((signal) => fetchCostComparison(store, sku, signal), [store, sku, policyVersion], open);
  const comparison = result.data;
  const format = (value: number) => new Intl.NumberFormat(undefined, {
    style: "currency", currency: comparison?.currency ?? "USD", maximumFractionDigits: 2,
  }).format(value);

  return (
    <Card id="cost-comparison" title="Reorder cost comparison">
      <p className="mt-2 text-sm text-text-2">Compare the Kairos policy with a reorder rule based on recent sales.</p>
      {open ? (
        comparison ? (
          <div className="mt-3 grid gap-2 text-sm">
            <p>Over {comparison.horizon_days} days, the simulated Kairos policy costs {format(comparison.kairos.total)} at {fmtPct(comparison.kairos.fill_rate)} fill rate.</p>
            <p>The simple rule costs {format(comparison.baseline.total)} at {fmtPct(comparison.baseline.fill_rate)} fill rate.</p>
            <p className="font-medium">{comparison.expected_cost_difference < 0 ? "Estimated additional cost" : "Estimated savings"} {format(Math.abs(comparison.expected_cost_difference))}</p>
            <p className="text-text-2">{comparison.baseline_rule}. The simulation includes holding cost, ordering cost and lost margin across {comparison.paths} paths.</p>
          </div>
        ) : (
          result.error ? <Empty error title="Cost comparison unavailable" detail={result.error} onRetry={result.reload} /> : <p className="mt-3 text-sm" role="status">Simulating reorder costs…</p>
        )
      ) : <button type="button" className="mt-3 rounded-xl border border-line-2 px-4 py-2 text-sm" onClick={() => setOpen(true)}>Run comparison</button>}
    </Card>
  );
}

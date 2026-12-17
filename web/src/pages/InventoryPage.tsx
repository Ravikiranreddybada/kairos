import { useMoney } from "../currency";
import { useState } from "react";
import { fetchWorklist } from "../api";
import { Card, Empty, RowsSkeleton } from "../dashboard/Card";
import { fmtInt, fmtPct } from "../dashboard/format";
import { hrefFor, skuHref, storeForQuestion } from "../shell/router";
import { useLoad } from "../shell/useLoad";
import { DataTable, Meter, PageHeader, Pill, Segmented, Stat, titleCase, type Tone } from "./ui";

export type View = "all" | "order" | "risk" | "healthy";
type Level = "class" | "0.9" | "0.95" | "0.98" | "0.99";

const VIEWS: { value: View; label: string }[] = [
  { value: "all", label: "All SKUs" },
  { value: "order", label: "Order now" },
  { value: "risk", label: "At risk" },
  { value: "healthy", label: "Covered" },
];

const riskTone = (p: number): Tone => (p >= 0.5 ? "red" : p >= 0.2 ? "amber" : "green");

function useStored<T extends string>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      return (sessionStorage.getItem(key) as T | null) ?? initial;
    } catch {
      return initial;
    }
  });
  const set = (next: T) => {
    setValue(next);
    try {
      sessionStorage.setItem(key, next);
    } catch {
      // storage blocked: the choice lasts until the page is left
    }
  };
  return [value, set] as const;
}

export function InventoryPage({ store, view, onView, categories }: { store: string; view: View; categories: string[]; onView: (v: View) => void }) {
  const fmtMoney = useMoney();
  // Filters survive Back from a SKU page.
  const [level, setLevel] = useStored<Level>(`kairos.level.${store}`, "class");
  const sl = level === "class" ? undefined : Number(level);
  const [category, setCategory] = useStored<string>(`kairos.category.${store}`, "");
  const [cursor, setCursor] = useState({ view, offset: 0 });
  const offset = cursor.view === view ? cursor.offset : 0;
  const worklist = useLoad(
    (signal) => fetchWorklist(store, signal, sl, { offset, view, category: category || undefined }),
    [store, sl, offset, view, category],
  );
  const w = worklist.data;
  const value = (number: number | null | undefined) =>
    number != null ? fmtInt(number) : worklist.loading ? "…" : "–";

  return (
    <div className="rise flex flex-col gap-4 lg:gap-[22px]">
      <PageHeader
        title={`Inventory at ${store}`}
        sub={
          w
            ? `${w.total_to_order} of ${w.skus_checked} SKUs are due for replenishment. Service targets: ${
                sl ? `${fmtPct(sl, 0)} for every SKU` : "saved targets and ABC/XYZ defaults"
              }.`
            : worklist.error ? "The reorder worklist did not load." : "Loading the reorder worklist"
        }
        ask={`Which SKUs at ${storeForQuestion(store)} carry the most stockout risk?`}
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 lg:gap-4">
        <Stat label="SKUs tracked" value={value(w?.skus_checked)} href={hrefFor("inventory", { view: "all" })} active={view === "all"} sub="Click to show all" />
        <Stat
          label="Order now"
          value={value(w?.total_to_order)}
          note={w ? fmtMoney(w.budget_used ?? 0) : undefined}
          tone="violet"
          href={hrefFor("inventory", { view: "order" })}
          active={view === "order"}
          sub="At or below reorder point"
        />
        <Stat
          label="Stockout risk 50% or higher"
          value={value(w?.total_at_risk)}
          tone="red"
          note={w?.skus_checked ? fmtPct(w.total_at_risk / w.skus_checked, 0) : undefined}
          href={hrefFor("inventory", { view: "risk" })}
          active={view === "risk"}
          sub="Within the lead time"
        />
        <Stat
          label="Mean days of cover"
          value={w?.mean_days_of_cover?.toFixed(1) ?? (worklist.loading ? "…" : "–")}
          sub="SKUs with forecast demand"
        />
      </div>

      <Card id="worklist" title="Reorder worklist" onRefresh={worklist.reload}>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Segmented label="Filter" value={view} onChange={(next) => { setCursor({ view: next, offset: 0 }); onView(next); }} options={VIEWS} />
          {categories.length > 0 && (
            <label className="inline-flex items-center gap-2 text-sm text-text-2">
              Category
              <select
                className="min-w-0 rounded-xl border border-line-2 bg-card px-3 py-2 text-text"
                value={category}
                onChange={(event) => { setCategory(event.target.value); setCursor({ view, offset: 0 }); }}
              >
                <option value="">Every category</option>
                {categories.map((name) => <option key={name} value={name}>{titleCase(name)}</option>)}
              </select>
            </label>
          )}
          <span className="ml-auto" />
          <Segmented
            label="Service level"
            value={level}
            onChange={(next) => { setLevel(next); setCursor({ view, offset: 0 }); }}
            options={[
              { value: "class", label: "Saved targets" },
              { value: "0.9", label: "90%" },
              { value: "0.95", label: "95%" },
              { value: "0.98", label: "98%" },
              { value: "0.99", label: "99%" },
            ]}
          />
        </div>
        <div className={`mt-3 transition-opacity duration-150 ${worklist.loading && w ? "opacity-60" : ""}`}>
          {!w && worklist.loading ? (
            <RowsSkeleton rows={8} height={46} />
          ) : !w ? (
            <Empty error title="Worklist unavailable" detail={worklist.error} onRetry={worklist.reload} />
          ) : (
            <DataTable
              caption={`Reorder worklist for ${store}`}
              rows={w.items}
              rowKey={(r) => r.sku_id}
              rowHref={(r) => skuHref(store, r.sku_id)}
              initialSort={{ key: "risk", dir: "desc" }}
              empty={<Empty title="No SKUs match" detail="Try another filter or category." />}
              columns={[
                { key: "sku", label: "SKU", render: (r) => r.sku_id, sort: (r) => r.sku_id },
                {
                  key: "cat",
                  label: "Category",
                  render: (r) => <span className="text-text-2">{titleCase(r.category)}</span>,
                  sort: (r) => r.category,
                },
                { key: "class", label: "Class", render: (r) => <span className="text-text-2">{r.abc_xyz}</span>, sort: (r) => r.abc_xyz },
                {
                  key: "risk",
                  label: "Stockout risk",
                  render: (r) => (
                    <span className="flex min-w-[120px] items-center gap-2.5">
                      <span className="w-9 text-right font-medium" style={{ color: `var(--${riskTone(r.stockout_probability)})` }}>
                        {fmtPct(r.stockout_probability, 0)}
                      </span>
                      <Meter value={r.stockout_probability} tone={riskTone(r.stockout_probability)} />
                    </span>
                  ),
                  sort: (r) => r.stockout_probability,
                },
                { key: "pos", label: "Position", align: "r", render: (r) => fmtInt(r.inventory_position), sort: (r) => r.inventory_position },
                { key: "rop", label: "Reorder point", align: "r", render: (r) => fmtInt(r.reorder_point), sort: (r) => r.reorder_point },
                { key: "cover", label: "Days cover", align: "r", render: (r) => r.days_of_cover?.toFixed(1) ?? "–", sort: (r) => r.days_of_cover ?? -1 },
                { key: "sl", label: "Service", align: "r", render: (r) => fmtPct(r.service_level, 0), sort: (r) => r.service_level },
                { key: "qty", label: "Order qty", align: "r", render: (r) => (r.should_order ? fmtInt(r.order_qty) : "–"), sort: (r) => r.order_qty },
                {
                  key: "value",
                  label: "Order value",
                  align: "r",
                  render: (r) => (r.should_order ? <span className="font-medium text-text">{fmtMoney(r.order_value)}</span> : "–"),
                  sort: (r) => (r.should_order ? r.order_value : 0),
                },
                {
                  key: "status",
                  label: "",
                  render: (r) =>
                    r.should_order ? <Pill tone="red">{r.order_qty > 0 ? "Order" : "Blocked"}</Pill> : r.stockout_probability >= 0.2 ? <Pill tone="amber">Watch</Pill> : <Pill tone="green">Covered</Pill>,
                },
              ]}
            />
          )}
        </div>
        {w && (w.matched > 50 || offset > 0) && (
          <nav aria-label="Worklist pages" className="mt-4 flex flex-wrap items-center gap-3 text-sm">
            <button type="button" disabled={offset === 0} onClick={() => setCursor({ view, offset: Math.max(0, offset - 50) })} className="rounded-lg border border-line-2 px-3 py-2 disabled:opacity-50">Previous</button>
            <span role="status">{w.items.length ? offset + 1 : 0}–{offset + w.items.length} of {w.matched} SKUs</span>
            <button type="button" disabled={offset + 50 >= w.matched} onClick={() => setCursor({ view, offset: offset + 50 })} className="rounded-lg border border-line-2 px-3 py-2 disabled:opacity-50">Next</button>
          </nav>
        )}
      </Card>
    </div>
  );
}

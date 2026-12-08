import { useState } from "react";
import { fetchCatalog, fetchWorklist, type WorklistItem } from "../api";
import { Card, Empty, RowsSkeleton } from "../dashboard/Card";
import { fmtInt, fmtMoney, fmtPct } from "../dashboard/format";
import { hrefFor, skuHref } from "../shell/router";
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

const keep: Record<View, (i: WorklistItem) => boolean> = {
  all: () => true,
  order: (i) => i.should_order,
  risk: (i) => i.stockout_probability >= 0.5,
  healthy: (i) => !i.should_order,
};

const riskTone = (p: number): Tone => (p >= 0.5 ? "red" : p >= 0.2 ? "amber" : "green");

export function InventoryPage({ store, view, onView }: { store: string; view: View; onView: (v: View) => void }) {
  const [level, setLevel] = useState<Level>("class");
  const sl = level === "class" ? undefined : Number(level);
  const worklist = useLoad((s) => fetchWorklist(store, s, sl), [store, sl]);
  const catalog = useLoad((s) => fetchCatalog(s), []);
  const [category, setCategory] = useState("all");

  const items = worklist.data?.items ?? [];
  const cat = new Map((catalog.data?.skus ?? []).map((k) => [k.sku_id, k]));
  const categories = [...new Set((catalog.data?.skus ?? []).map((k) => k.category))].sort();
  const rows = items.filter(keep[view]).filter((i) => category === "all" || cat.get(i.sku_id)?.category === category);

  const due = items.filter((i) => i.should_order);
  const risky = items.filter((i) => i.stockout_probability >= 0.5);
  const dueValue = due.reduce((s, i) => s + i.order_value, 0);
  const meanCover = items.length ? items.reduce((s, i) => s + i.days_of_cover, 0) / items.length : 0;
  const w = worklist.data;

  return (
    <div className="rise flex flex-col gap-4 lg:gap-[22px]">
      <PageHeader
        title={`Inventory at ${store}`}
        sub={
          w
            ? `${w.to_order} of ${w.skus_checked} SKUs are below their reorder point. Service targets: ${
                sl ? `${fmtPct(sl, 0)} for every SKU` : "set per ABC/XYZ class"
              }.`
            : "Loading the reorder worklist"
        }
        ask={`Which SKUs at ${store} carry the most stockout risk?`}
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 lg:gap-4">
        <Stat label="SKUs tracked" value={w ? fmtInt(w.skus_checked) : "…"} href={hrefFor("inventory", { view: "all" })} active={view === "all"} sub="Click to show all" />
        <Stat
          label="Order now"
          value={w ? fmtInt(due.length) : "…"}
          note={w ? fmtMoney(dueValue) : undefined}
          tone="violet"
          href={hrefFor("inventory", { view: "order" })}
          active={view === "order"}
          sub="Below reorder point"
        />
        <Stat
          label="Stockout risk above 50%"
          value={w ? fmtInt(risky.length) : "…"}
          tone="red"
          note={w && items.length ? fmtPct(risky.length / items.length, 0) : undefined}
          href={hrefFor("inventory", { view: "risk" })}
          active={view === "risk"}
          sub="Within the lead time"
        />
        <Stat
          label="Mean days of cover"
          value={w ? meanCover.toFixed(1) : "…"}
          href={hrefFor("inventory", { view: "healthy" })}
          active={view === "healthy"}
          sub="Across tracked SKUs"
        />
      </div>

      <Card id="worklist" title="Reorder worklist" onRefresh={worklist.reload}>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Segmented label="Filter" value={view} onChange={onView} options={VIEWS} />
          {categories.length > 0 && (
            <Segmented
              label="Category"
              value={category}
              onChange={setCategory}
              options={[{ value: "all", label: "Every category" }, ...categories.map((c) => ({ value: c, label: titleCase(c) }))]}
            />
          )}
          <span className="ml-auto" />
          <Segmented
            label="Service level"
            value={level}
            onChange={setLevel}
            options={[
              { value: "class", label: "Class targets" },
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
            <Empty error title="Worklist unavailable" detail={worklist.error} />
          ) : (
            <DataTable
              caption={`Reorder worklist for ${store}`}
              rows={rows}
              rowKey={(r) => r.sku_id}
              rowHref={(r) => skuHref(store, r.sku_id)}
              initialSort={{ key: "risk", dir: "desc" }}
              empty={<Empty title="No SKUs match" detail="Try another filter or category." />}
              columns={[
                { key: "sku", label: "SKU", render: (r) => r.sku_id, sort: (r) => r.sku_id },
                {
                  key: "cat",
                  label: "Category",
                  render: (r) => <span className="text-text-2">{cat.get(r.sku_id) ? titleCase(cat.get(r.sku_id)!.category) : "–"}</span>,
                  sort: (r) => cat.get(r.sku_id)?.category ?? "",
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
                { key: "cover", label: "Days cover", align: "r", render: (r) => r.days_of_cover.toFixed(1), sort: (r) => r.days_of_cover },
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
                    r.should_order ? <Pill tone="red">Order</Pill> : r.stockout_probability >= 0.2 ? <Pill tone="amber">Watch</Pill> : <Pill tone="green">Covered</Pill>,
                },
              ]}
            />
          )}
        </div>
      </Card>
    </div>
  );
}

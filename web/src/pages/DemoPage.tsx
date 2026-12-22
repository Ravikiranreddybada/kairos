import { ArrowRight, CheckCircle, ClipboardText, DownloadSimple, Package } from "@phosphor-icons/react";
import { useState } from "react";
import { ForecastFan } from "../chat/evidence/ForecastFan";
import { fmtDay, fmtInt, fmtPct, isoDay } from "../dashboard/format";
import { LogoMark } from "../shell/Logo";
import { askHref, hrefFor, skuHref } from "../shell/router";
import sample from "./demo-data.json";
import { Segmented, Stat } from "./ui";

type Stage = "forecast" | "policy" | "order";
const stages: { value: Stage; label: string }[] = [
  { value: "forecast", label: "Forecast" },
  { value: "policy", label: "Reorder" },
  { value: "order", label: "Order lifecycle" },
];
const primary = "inline-flex w-fit items-center gap-2 rounded-full bg-blue-action px-5 py-3 text-sm font-medium text-white hover:bg-blue-action-hover";

export function DemoPage() {
  const [stage, setStage] = useState<Stage>("forecast");
  const { forecast, policy, dataThrough } = sample;
  const { sku_id: sku, store_id: store } = forecast;
  const detail = skuHref(store, sku);
  const question = `Why does ${sku} at ${store} need a reorder?`;
  const quantity = fmtInt(policy.order_qty);

  return (
    <main className="h-full overflow-y-auto bg-frame px-5 pb-12 text-text sm:px-10">
      <div className="mx-auto max-w-5xl">
        <header className="flex items-center justify-between border-b border-line-2 py-5">
          <a href="/" className="flex items-center gap-3 text-lg font-semibold"><LogoMark size={36} /> Kairos</a>
          <a href={hrefFor("sign-in", { next: hrefFor("sample") })} className="text-sm font-medium text-blue-deep underline">Sign in</a>
        </header>
        <section className="grid gap-4 py-9 sm:py-12">
          <p className="text-sm text-text-2">Read-only walkthrough · Synthetic retail data through {fmtDay(isoDay(dataThrough))}, {dataThrough.slice(0, 4)}</p>
          <h1 className="max-w-3xl text-balance text-4xl font-semibold tracking-tight sm:text-6xl">From demand forecast to received order</h1>
          <p className="max-w-2xl text-pretty text-lg text-text-2">Follow {sku} at {store} from the daily forecast and reorder point to a two-person approval and receipt.</p>
        </section>
        <Segmented label="Walkthrough stage" value={stage} onChange={setStage} options={stages} />
        <section aria-label="Walkthrough details" className="mt-4 grid gap-5 rounded-3xl bg-card p-5 sm:p-8">
          {stage === "forecast" && (
            <>
              <div>
                <h2 className="text-2xl font-semibold">Demand forecast</h2>
                <p className="mt-2 text-sm text-text-2">The shaded band is the model’s daily prediction interval. The policy uses this uncertainty to set safety stock.</p>
              </div>
              <div className="[--chat-band:var(--violet-soft)]"><ForecastFan f={forecast} /></div>
              <button type="button" className={primary} onClick={() => setStage("policy")}>See the reorder recommendation <ArrowRight size={17} aria-hidden /></button>
            </>
          )}
          {stage === "policy" && (
            <>
              <div>
                <h2 className="text-2xl font-semibold">Why replenish {sku}?</h2>
                <p className="mt-2 text-sm text-text-2">{policy.rationale}</p>
              </div>
              <div className="grid grid-cols-2 gap-2 rounded-2xl bg-frame p-2 sm:grid-cols-4">
                <Stat label="Inventory position" value={fmtInt(policy.inventory_position)} sub="On hand plus on order" />
                <Stat label="Reorder point" value={fmtInt(policy.reorder_point)} sub="Policy trigger" />
                <Stat label="Suggested order" value={quantity} sub="Units" />
                <Stat label="Stockout risk" value={fmtPct(policy.stockout_probability)} sub="Over supplier lead time" />
              </div>
              <button type="button" className={primary} onClick={() => setStage("order")}>Follow the order through receipt <ArrowRight size={17} aria-hidden /></button>
              <a className="w-fit text-sm text-blue-deep underline" href={hrefFor("sign-in", { next: hrefFor("sample", { next: askHref(question) }) })}>Ask Copilot in the live workspace</a>
            </>
          )}
          {stage === "order" && (
            <>
              <div>
                <h2 className="text-2xl font-semibold">Example decision record</h2>
                <p className="mt-2 text-sm text-text-2">This example uses the sample recommendation of {quantity} units. Each transition records an actor and is available to review in the live ledger.</p>
              </div>
              <ol className="grid gap-2">
                {[
                  { icon: ClipboardText, title: "Proposed", detail: `Planner reviews the forecast and proposes ${quantity} units.` },
                  { icon: CheckCircle, title: "Approved", detail: "A separate approver reviews and confirms the quantity." },
                  { icon: Package, title: "Ordered and received", detail: "The planner exports the order, records placement, and confirms receipt." },
                  { icon: CheckCircle, title: "Outcome recorded", detail: "The planner records actual demand so the team can evaluate the decision against the original policy." },
                ].map(({ icon: Icon, title, detail: description }) => (
                  <li key={title} className="flex gap-3 rounded-2xl bg-card-2 p-4">
                    <Icon size={21} className="mt-0.5 shrink-0 text-blue" aria-hidden />
                    <div><h3 className="font-semibold">{title}</h3><p className="text-sm text-text-2">{description}</p></div>
                  </li>
                ))}
              </ol>
              <a className={primary} href={hrefFor("sign-in", { next: hrefFor("sample", { next: detail }) })}>Open the live SKU <ArrowRight size={17} aria-hidden /></a>
            </>
          )}
        </section>
        <a href="/data/kairos-planning-sample.zip" download className="mt-6 inline-flex items-center gap-2 text-sm text-blue-deep underline">
          <DownloadSimple size={17} aria-hidden /> Download upload-ready sample CSVs
        </a>
      </div>
    </main>
  );
}

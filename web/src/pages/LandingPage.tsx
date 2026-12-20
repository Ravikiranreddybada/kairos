import { ArrowRight, ChartLineUp, ClipboardText, Package } from "@phosphor-icons/react";
import { LogoMark } from "../shell/Logo";
import { hrefFor } from "../shell/router";

const features = [
  { icon: ChartLineUp, title: "Demand forecasts", detail: "See expected daily demand, prediction intervals and the history behind each forecast." },
  { icon: Package, title: "Reorder worklist", detail: "Find SKUs at risk of stocking out and see the quantities the policy recommends." },
  { icon: ClipboardText, title: "Order approvals", detail: "Workspace planners propose orders. A separate approver reviews them, and the planner tracks shipment and receipt." },
];

export function LandingPage() {
  return (
    <main className="h-full overflow-y-auto bg-frame px-5 text-text sm:px-10">
      <div className="mx-auto max-w-6xl">
        <header className="flex items-center justify-between border-b border-line-2 py-5">
          <div className="flex items-center gap-3 text-lg font-semibold"><LogoMark size={36} /> Kairos</div>
          <a href={hrefFor("sign-in")} className="text-sm font-medium text-text-2 underline">Sign in</a>
        </header>
        <section className="grid gap-6 py-14 sm:py-24">
          <h1 className="max-w-4xl text-balance text-5xl leading-[1.02] font-semibold tracking-tight sm:text-7xl">Inventory planning, from forecast to purchase order</h1>
          <p className="max-w-xl text-pretty text-lg text-text-2">Plan replenishment across stores using sales history, inventory snapshots and supplier lead times.</p>
          <a href={hrefFor("sign-in", { next: hrefFor("overview") })} className="flex w-fit items-center gap-2 rounded-full bg-blue-action px-5 py-3 text-sm font-medium text-white">
            Sign in to the workspace <ArrowRight size={17} aria-hidden />
          </a>
          <p className="text-sm text-text-3">The workspace uses synthetic retail data. Sign in to access it. New accounts have read access. Proposing orders, approving orders and uploading data require workspace permissions.</p>
          <p className="max-w-xl text-sm text-text-2">For a real sales example, download the UK weekly sales sample from the UCI Online Retail dataset (2010–2011).
            <a href="/data/uci-online-retail-weekly.csv" download className="ml-2 text-blue-deep underline">Download CSV</a>
          </p>
        </section>
        <section aria-label="Planning features" className="grid gap-4 border-t border-line-2 py-8 sm:grid-cols-3">
          {features.map(({ icon: Icon, title, detail }) => (
            <article key={title} className="rounded-[24px] bg-card p-6">
              <Icon size={27} className="text-blue" aria-hidden />
              <h2 className="mt-4 text-lg font-semibold">{title}</h2>
              <p className="mt-2 text-sm text-text-2">{detail}</p>
            </article>
          ))}
        </section>
      </div>
    </main>
  );
}

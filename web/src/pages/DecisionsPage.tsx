import type { Session } from "../api";
import { OrderActions } from "./OrderActions";
import { LinkSimple, ShieldCheck, ShieldWarning } from "@phosphor-icons/react";
import { useState } from "react";
import { fetchAudit, fetchFva, fetchLessons, fetchProposals, type Proposal } from "../api";
import { Card, Empty, RowsSkeleton } from "../dashboard/Card";
import { fmtActor, fmtInt, fmtStamp } from "../dashboard/format";
import { hrefFor, skuHref, storeForQuestion } from "../shell/router";
import { useLoad } from "../shell/useLoad";
import { DataTable, PageHeader, Pill, Segmented, Stat, titleCase, type Tone } from "./ui";

type Status = "all" | "pending" | "approved" | "rejected";
const statusTone = (s: string): Tone => (s === "approved" ? "green" : s === "rejected" ? "red" : "amber");

export function DecisionsPage({ store, session }: { store: string; session?: Session }) {
  const [scope, setScope] = useState<"store" | "all">("store");
  const [status, setStatus] = useState<Status>("all");
  const proposals = useLoad((s) => fetchProposals(scope === "store" ? store : undefined, 200, s), [store, scope]);
  const audit = useLoad((s) => fetchAudit(s), []);
  const lessons = useLoad((s) => fetchLessons(s), []);
  const fva = useLoad((s) => fetchFva(s), []);

  const reload = () => { proposals.reload(); audit.reload(); lessons.reload(); fva.reload(); };
  const all = proposals.data?.items ?? [];
  const count = (st: string) => all.filter((p) => p.status === st).length;
  const rows = all.filter((p) => status === "all" || p.status === status);
  const a = audit.data;

  return (
    <div className="rise flex flex-col gap-4 lg:gap-[22px]">
      <PageHeader
        title="Decisions"
        sub="Every order goes through the ledger: a planner proposes it, a different person approves or rejects it, and each step is hash-chained."
        ask={`Show recent order decisions at ${storeForQuestion(store)}`}
      >
        <Segmented
          label="Scope"
          value={scope}
          onChange={setScope}
          options={[
            { value: "store", label: `Store ${store}` },
            { value: "all", label: "All stores" },
          ]}
        />
      </PageHeader>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 lg:gap-4">
        <Stat label="Pending approval" value={proposals.data ? fmtInt(count("pending")) : proposals.error ? "–" : "…"} tone="amber" sub="Waiting for a second person" />
        <Stat label="Approved" value={proposals.data ? fmtInt(count("approved")) : proposals.error ? "–" : "…"} tone="green" sub="Nothing is sent to a supplier" />
        <Stat label="Rejected" value={proposals.data ? fmtInt(count("rejected")) : proposals.error ? "–" : "…"} tone="red" sub="With a recorded reason" />
        <div className="flex min-w-0 items-center gap-3 rounded-[20px] bg-card px-4 py-3.5 shadow-[var(--shadow-card)]">
          <span
            className={`grid size-11 shrink-0 place-items-center rounded-full ${a?.ok === false ? "bg-red-soft text-red" : "bg-green-soft text-green"}`}
            aria-hidden="true"
          >
            {a?.ok === false ? <ShieldWarning size={22} /> : <ShieldCheck size={22} />}
          </span>
          <span className="min-w-0">
            <span className="block text-[13px] text-text-2">Audit chain</span>
            <span className="block text-[16px] font-medium text-text">
              {a ? (a.ok ? "Intact" : `Broken at #${a.broken_at_seq}`) : audit.error ? "Unavailable" : "Checking…"}
            </span>
            {a && <span className="tnum block text-[12px] text-text-3">{fmtInt(a.entries)} entries verified</span>}
          </span>
        </div>
      </div>

      <Card id="proposals" title="Order proposals" onRefresh={proposals.reload}>
        <div className="mt-3">
          <Segmented
            label="Status"
            value={status}
            onChange={setStatus}
            options={[
              { value: "all", label: "All" },
              { value: "pending", label: "Pending" },
              { value: "approved", label: "Approved" },
              { value: "rejected", label: "Rejected" },
            ]}
          />
        </div>
        <div className="mt-3">
          {!proposals.data && proposals.loading ? (
            <RowsSkeleton rows={5} height={46} />
          ) : !proposals.data ? (
            <Empty error title="Decision ledger unavailable" detail={proposals.error} onRetry={proposals.reload} />
          ) : (
            <DataTable<Proposal>
              caption="Order proposals"
              rows={rows}
              rowKey={(p) => p.id}
              rowHref={(p) => skuHref(p.store_id, p.sku_id)}
              initialSort={{ key: "when", dir: "desc" }}
              empty={
                <div className="flex flex-col items-center gap-3 py-10 text-center">
                  <p className="text-[14px] font-medium text-text">No proposals {status === "all" ? "yet" : `marked ${status}`}</p>
                  <p className="max-w-[46ch] text-[12.5px] text-pretty text-text-2">
                    {session?.scopes.includes("plan")
                      ? "Open a SKU that needs an order and choose Propose this order. A different person with approval access must review it."
                      : "This view is read-only for you. Creating proposals requires planner access. Approval requires a separate approver."}
                  </p>
                  <a href={session?.scopes.includes("plan") ? hrefFor("inventory", { view: "order" }) : hrefFor("demo")} className="inline-flex items-center gap-1.5 rounded-full bg-blue-action px-4 py-2 text-[13px] font-medium text-white">
                    <LinkSimple size={15} />
                    {session?.scopes.includes("plan") ? "SKUs that need an order" : "Explore the order walkthrough"}
                  </a>
                </div>
              }
              columns={[
                { key: "id", label: "Proposal", render: (p) => p.id, sort: (p) => p.id },
                { key: "series", label: "Series", render: (p) => `${p.sku_id} at ${p.store_id}`, sort: (p) => `${p.sku_id}${p.store_id}` },
                { key: "rec", label: "Recommended", align: "r", render: (p) => (p.recommended_qty != null ? fmtInt(p.recommended_qty) : "–"), sort: (p) => p.recommended_qty ?? 0 },
                {
                  key: "final",
                  label: "Final",
                  align: "r",
                  render: (p) =>
                    p.final_qty != null ? (
                      <span style={{ color: p.final_qty !== p.recommended_qty ? "var(--violet)" : undefined }}>{fmtInt(p.final_qty)}</span>
                    ) : (
                      "–"
                    ),
                  sort: (p) => p.final_qty ?? 0,
                },
                { key: "who", label: "Proposed by", render: (p) => <span className="text-text-2">{p.proposed_by ? fmtActor(p.proposed_by) : "–"}</span> },
                { key: "approver", label: "Decided by", render: (p) => <span className="text-text-2">{p.decided_by ? fmtActor(p.decided_by) : "–"}</span> },
                { key: "when", label: "Created", render: (p) => <span className="text-text-2">{fmtStamp(new Date(p.created_at * 1000))}</span>, sort: (p) => p.created_at },
                { key: "status", label: "Status", render: (p) => <Pill tone={statusTone(p.status)}>{titleCase(p.status)}</Pill>, sort: (p) => p.status },
                { key: "order", label: "Order management", render: (p) => <OrderActions proposal={p} session={session} reload={reload} /> },
              ]}
            />
          )}
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 lg:gap-[22px]">
        <Card id="lessons" title="What past decisions taught" onRefresh={lessons.reload}>
          {lessons.data ? (
            lessons.data.lessons.length ? (
              <ul className="mt-3 flex flex-col gap-2">
                {lessons.data.lessons.map((l) => (
                  <li key={`${l.store_id}/${l.sku_id}`}>
                    <a href={skuHref(l.store_id, l.sku_id)} className="block rounded-[14px] bg-card-2 px-4 py-3 transition-colors duration-150 hover:bg-line">
                      <span className="flex items-center justify-between gap-2">
                        <span className="text-[13.5px] font-medium text-text">
                          {l.sku_id} at {l.store_id}
                        </span>
                        <Pill tone="blue">{l.confidence} confidence</Pill>
                      </span>
                      <span className="mt-1 block text-[12.5px] text-pretty text-text-2">{l.observation}</span>
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty title="No lessons yet" detail="Lessons appear once approved orders have recorded outcomes." />
            )
          ) : lessons.loading ? (
            <RowsSkeleton rows={3} height={60} />
          ) : (
            <Empty error title="Lessons unavailable" detail={lessons.error} />
          )}
        </Card>

        <Card id="fva" title="Order override score" onRefresh={fva.reload}>
          {fva.data ? (
            fva.data.fva.length ? (
              <div className="mt-3">
                <DataTable
                  caption="Order override score by planner"
                  rows={fva.data.fva}
                  rowKey={(r) => JSON.stringify(r)}
                  columns={[
                    ["planner", "Approver"], ["sku_id", "SKU"], ["outcomes", "Outcomes"],
                    ["model_mae", "Suggested error (units)"], ["planner_mae", "Approved error (units)"],
                    ["fva_pct", "Error reduction (%)"],
                  ].map(([key, label]) => ({
                      key,
                      label,
                      align: typeof fva.data!.fva[0][key] === "number" ? ("r" as const) : ("l" as const),
                      render: (r: Record<string, unknown>) => {
                        const v = r[key];
                        if (key === "planner") return fmtActor(String(v ?? "–"));
                        return typeof v === "number" ? (Number.isInteger(v) ? fmtInt(v) : v.toFixed(1)) : String(v ?? "–");
                      },
                    }))}
                />
              </div>
            ) : (
              <Empty title="Nothing to score yet" detail="Scores compare suggested and approved orders with a replay of the original policy using recorded demand." />
            )
          ) : fva.loading ? (
            <RowsSkeleton rows={3} height={44} />
          ) : (
            <Empty error title="Order scores unavailable" detail={fva.error} />
          )}
        </Card>
      </div>
    </div>
  );
}

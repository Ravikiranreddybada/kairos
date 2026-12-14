import { useRef, useState, type FormEvent } from "react";
import { decideOrder, type Proposal, type Session } from "../api";

type Action = Parameters<typeof decideOrder>[1];

function saveOrder(proposal: Proposal) {
  const fields = [proposal.id, proposal.store_id, proposal.sku_id, String(proposal.final_qty ?? 0)];
  const safe = fields.map((value) => `"${(/^[=+\-@\t\r]/.test(value) ? "'" + value : value).replaceAll('"', '""')}"`);
  const csv = new Blob([`order_id,store_id,sku_id,quantity\r\n${safe.join(",")}\r\n`], { type: "text/csv" });
  const url = URL.createObjectURL(csv);
  const download = document.createElement("a");
  download.href = url;
  download.download = `${proposal.id}.csv`;
  download.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const button = "rounded-lg border border-line-2 bg-card px-2 py-1 text-sm hover:bg-card-2 disabled:opacity-60";

export function OrderActions({ proposal, session, reload }: { proposal: Proposal; session?: Session; reload: () => void }) {
  const [action, setAction] = useState<Action>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const attempt = useRef<{ payload: string; key: string }>();
  const trigger = useRef<HTMLButtonElement>();
  const plan = session?.scopes.includes("plan");
  const review = session?.scopes.includes("approve") && session.subject !== proposal.proposed_by;
  const labels: Record<Action, string> = {
    approve: "Approve", reject: "Reject", outcome: "Record outcome", ordered: "Mark ordered", received: "Mark received",
  };

  async function send(verb: Action, body: Record<string, number | string> = {}) {
    setBusy(true);
    setError("");
    const payload = JSON.stringify([verb, body]);
    if (attempt.current?.payload !== payload) attempt.current = { payload, key: crypto.randomUUID() };
    try {
      await decideOrder(proposal.id, verb, body, attempt.current.key);
      setAction(undefined);
      reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!action) return;
    const form = new FormData(e.currentTarget);
    const reason = String(form.get("reason") ?? "").trim();
    const qty = String(form.get("qty") ?? "");
    if (!reason && (action === "reject" || (action === "approve" && qty && Number(qty) !== proposal.recommended_qty))) {
      setError(action === "reject" ? "Enter a reason for rejecting this proposal." : "Enter a reason for overriding the suggested quantity.");
      e.currentTarget.querySelector<HTMLInputElement>('[name="reason"]')?.focus();
      return;
    }
    if (action === "outcome") void send(action, { actual_demand: Number(qty) });
    else void send(action, { ...(qty ? { qty: Number(qty) } : {}), ...(reason ? { reason } : {}) });
  }

  const actions: Action[] = [];
  if (proposal.status === "pending" && review) actions.push("approve", "reject");
  if (proposal.status === "approved" && plan) {
    if (proposal.final_qty && !proposal.ordered_at) actions.push("ordered");
    if (proposal.ordered_at && !proposal.received_at) actions.push("received");
    if (proposal.actual_demand == null) actions.push("outcome");
  }

  return (
    <div className="min-w-40" onClick={(e) => e.stopPropagation()}>
      {proposal.received_at ? <p>Received</p> : proposal.ordered_at ? <p>Ordered</p> : null}
      <div className="flex flex-wrap gap-1">
        {actions.map((verb) => (
          <button key={verb} type="button" className={button} disabled={busy} aria-expanded={action === verb} onClick={(event) => {
            trigger.current = event.currentTarget;
            setError("");
            setAction(verb);
          }}>{labels[verb]}</button>
        ))}
        {!!proposal.final_qty && proposal.status === "approved" && session &&
          <button type="button" className={button} onClick={() => saveOrder(proposal)}>Export CSV</button>}
      </div>
      {action && (
        <form onSubmit={submit} className="mt-2 grid gap-2 whitespace-normal" key={action}>
          {action === "outcome" &&
            <label>Actual demand{proposal.outcome_window_days ? ` over ${proposal.outcome_window_days.toFixed(1)} days` : ""}
              <input name="qty" type="number" min={0} step="any" required className="block w-full rounded border border-line-2 p-1" />
            </label>}
          {action === "approve" &&
            <label>Override quantity
              <input name="qty" type="number" min={0} max={1_000_000} step="any" placeholder={String(proposal.recommended_qty)} className="block w-full rounded border border-line-2 p-1" />
            </label>}
          {(action === "approve" || action === "reject") &&
            <label>{action === "reject" ? "Rejection reason" : "Reason for override"}
              <input name="reason" maxLength={500} required={action === "reject"} className="block w-full rounded border border-line-2 p-1" />
            </label>}
          {action === "ordered" && <p>Confirm you placed this order with the supplier.</p>}
          {action === "received" && <p>Confirm the full order was received.</p>}
          <div className="flex gap-2">
            <button type="submit" disabled={busy} className={button}>Confirm</button>
            <button type="button" disabled={busy} className={button} onClick={() => {
              setAction(undefined);
              setError("");
              trigger.current?.focus();
            }}>Cancel</button>
          </div>
        </form>
      )}
      {error && <p className="mt-2 max-w-64 whitespace-normal text-red" role="alert">{error}</p>}
    </div>
  );
}

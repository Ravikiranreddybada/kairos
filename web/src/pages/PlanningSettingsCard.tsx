import { useState, type FormEvent } from "react";
import { fetchPlanningSettings, savePlanningSettings, type PlanningSettings } from "../api";
import { Card } from "../dashboard/Card";
import { useLoad } from "../shell/useLoad";

const fields = [
  { key: "lead_time_days", label: "Lead time (days)", min: 0.1, max: 60, step: "any" },
  { key: "minimum_order", label: "Minimum order (units)", min: 0, max: 1_000_000, step: "1" },
  { key: "pack_size", label: "Pack size (units)", min: 1, max: 1_000_000, step: "1" },
  { key: "capacity_units", label: "Capacity (units)", min: 0, max: 10_000_000, step: "1" },
  { key: "expiring_units", label: "Units in expiring batch", min: 1, max: 10_000_000, step: "1" },
  { key: "service_level", label: "Target service level (%)", min: 50, max: 99.99, step: "any" },
] as const;

export function PlanningSettingsCard({ store, sku, onSaved }: { store: string; sku: string; onSaved: () => void }) {
  const saved = useLoad((signal) => fetchPlanningSettings(store, sku, signal), [store, sku]);
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const settings = Object.fromEntries(fields.map(({ key }) => {
      const value = String(form.get(key) ?? "").trim();
      return [key, value ? Number(value) / (key === "service_level" ? 100 : 1) : null];
    })) as Omit<PlanningSettings, "expiry_date">;
    setBusy(true);
    setFeedback("");
    try {
      await savePlanningSettings(store, sku, { ...settings, expiry_date: String(form.get("expiry_date") ?? "") || null });
      setFeedback("Planning settings saved.");
      saved.reload();
      onSaved();
    } catch (err) {
      setFeedback((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card id="planning-settings" title="Planning settings" onRefresh={saved.reload}>
      {saved.data ? (
        <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3" key={JSON.stringify(saved.data)}>
          <p className="sm:col-span-full text-sm text-text-2">Leave a field blank to use the default policy for this series.</p>
          {fields.map(({ key, label, ...bounds }) => {
            const value = saved.data?.[key];
            return <label key={key} className="grid gap-1 text-sm">{label}
              <input type="number" name={key} {...bounds} defaultValue={value == null ? "" : value * (key === "service_level" ? 100 : 1)}
                className="min-w-0 rounded-xl border border-line-2 bg-card px-3 py-2" />
            </label>;
          })}
          <label className="grid gap-1 text-sm">Batch expiry date
            <input type="date" name="expiry_date" defaultValue={saved.data.expiry_date ?? ""}
              className="min-w-0 rounded-xl border border-line-2 bg-card px-3 py-2" />
          </label>
          <button type="submit" disabled={busy} className="self-end rounded-xl bg-blue-action px-4 py-2 text-white">Save settings</button>
          {feedback && <p role="status" className="sm:col-span-full text-sm">{feedback}</p>}
        </form>
      ) : <p role="status" className="mt-3 text-sm">{saved.error ?? "Loading settings…"}</p>}
    </Card>
  );
}

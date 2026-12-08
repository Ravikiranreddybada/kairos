import {
  Basket,
  CaretRight,
  CheckCircle,
  ClipboardText,
  Database,
  Pulse,
  RocketLaunch,
  Scales,
  Warning,
  WaveSine,
  type Icon,
} from "@phosphor-icons/react";
import type { ReactNode } from "react";
import type { Anomaly, ModelHealth, Proposal, Worklist } from "../api";
import { hrefFor, showSection } from "../shell/router";
import type { Load } from "../shell/useLoad";
import { Card, Empty, RowsSkeleton } from "./Card";
import { fmtDay, fmtInt, fmtMoney, fmtPct, fmtStamp, isoDay } from "./format";
import { modelName, runDate, type ChampionModel } from "./model";

type Tone = "violet" | "amber" | "blue" | "green" | "red";
const C: Record<Tone, string> = {
  violet: "var(--violet)",
  amber: "var(--amber)",
  blue: "var(--blue)",
  green: "var(--green)",
  red: "var(--red)",
};

function IconDot({ icon: I, tone, strength = 12 }: { icon: Icon; tone: Tone; strength?: number }) {
  return (
    <span
      className="grid size-[39px] shrink-0 place-items-center rounded-full"
      style={{ background: `color-mix(in srgb, ${C[tone]} ${strength}%, var(--card))`, color: C[tone] }}
      aria-hidden="true"
    >
      <I size={20} />
    </span>
  );
}

const rowBase = "flex min-h-[61px] items-center gap-3 rounded-row py-[11px] pr-4 pl-3 shadow-[var(--shadow-row)]";

// ------------------------------------------------------------ recent activity

interface Activity {
  key: string;
  icon: Icon;
  tone: Tone;
  title: string;
  sub: string;
  when?: string;
}

function activities(model?: ChampionModel, anomalies?: Anomaly[], proposals?: Proposal[], store?: string): Activity[] {
  const out: Activity[] = [];
  for (const p of proposals ?? []) {
    const verb = p.status === "approved" ? "Order approved" : p.status === "rejected" ? "Order rejected" : "Order proposed";
    const qty = p.final_qty ?? p.recommended_qty;
    out.push({
      key: p.id,
      icon: ClipboardText,
      tone: p.status === "rejected" ? "red" : "blue",
      title: verb,
      sub: `${p.sku_id}${qty != null ? ` · ${fmtInt(qty)} units` : ""}`,
      when: fmtStamp(new Date((p.decided_at ?? p.created_at) * 1000)),
    });
    if (out.length >= 2) break;
  }
  if (model) {
    const d = runDate(model.run_id);
    const passed = model.gates?.filter((g) => g.passed).length ?? 0;
    out.push({
      key: "promoted",
      icon: RocketLaunch,
      tone: "violet",
      title: "Champion promoted",
      sub: `${modelName(model.spec?.regular)}, ${passed} of ${model.gates?.length ?? 0} gates passed`,
      when: d ? fmtStamp(d) : undefined,
    });
  }
  const spike = [...(anomalies ?? [])].sort((a, b) => b.date.localeCompare(a.date))[0];
  if (spike) {
    out.push({
      key: "spike",
      icon: WaveSine,
      tone: "amber",
      title: "Demand spike logged",
      sub: `${spike.sku_id}: ${fmtInt(spike.units_sold)} sold vs ${fmtInt(spike.baseline)} expected`,
      when: fmtDay(isoDay(spike.date)),
    });
  }
  if (model?.data?.end) {
    out.push({
      key: "data",
      icon: Database,
      tone: "green",
      title: "Sales history loaded",
      sub: `${fmtInt(model.data.rows ?? 0)} rows through ${fmtDay(isoDay(model.data.end))}`,
      when: fmtDay(isoDay(model.data.end)),
    });
  }
  if (proposals && proposals.length === 0) {
    out.push({ key: "ledger", icon: Scales, tone: "blue", title: "Decision ledger", sub: `No order proposals yet at ${store}` });
  }
  return out.slice(0, 4);
}

export function ActivityCard({
  model,
  anomalies,
  proposals,
  store,
}: {
  model: Load<ChampionModel>;
  anomalies: Load<{ anomalies: Anomaly[] }>;
  proposals: Load<{ items: Proposal[] }>;
  store: string;
}) {
  const rows = activities(model.data, anomalies.data?.anomalies, proposals.data?.items, store);
  const loading = model.loading && !model.data;
  return (
    <Card
      id="activity"
      title="Recent Activities"
      onRefresh={() => {
        model.reload();
        anomalies.reload();
        proposals.reload();
      }}
    >
      {loading ? (
        <RowsSkeleton rows={4} height={61} />
      ) : rows.length === 0 ? (
        <Empty error title="No activity to show" detail="The model card, anomaly log and decision ledger did not load." />
      ) : (
        <ul className="mt-[13px] flex flex-col gap-3">
          {rows.map((r) => (
            <li key={r.key} className={`${rowBase} bg-card-2`}>
              <IconDot icon={r.icon} tone={r.tone} strength={11} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-[14.5px] leading-5 font-medium text-text">{r.title}</p>
                <p className="tnum mt-0.5 truncate text-[12px] text-text-2">{r.sub}</p>
              </div>
              {r.when && <time className="tnum shrink-0 text-[12px] text-text-2">{r.when}</time>}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

// ------------------------------------------------------------ alerts

interface Alert {
  key: string;
  icon: Icon;
  tone: Tone;
  title: string;
  sub: string;
  go: () => void;
}

export function AlertsCard({
  worklist,
  anomalies,
  health,
  store,
}: {
  worklist: Load<Worklist>;
  anomalies: Load<{ anomalies: Anomaly[] }>;
  health: Load<ModelHealth>;
  store: string;
}) {
  const alerts: Alert[] = [];
  const w = worklist.data;
  if (w) {
    const risky = w.items.filter((i) => i.stockout_probability >= 0.5).length;
    alerts.push({
      key: "stockout",
      icon: Basket,
      tone: "red",
      title: "Stockout risk",
      sub: risky ? `${risky} SKUs above 50% stockout risk` : "No SKU above 50% stockout risk",
      go: () => showSection("reorders"),
    });
    alerts.push({
      key: "covered",
      icon: CheckCircle,
      tone: "green",
      title: "Covered SKUs",
      sub: `${w.skus_checked - w.to_order} of ${w.skus_checked} above reorder point`,
      go: () => showSection("reorders"),
    });
  }
  const a = anomalies.data?.anomalies;
  if (a) {
    const unexplained = a.filter((x) => !x.explained_by).length;
    alerts.push({
      key: "spikes",
      icon: Warning,
      tone: "amber",
      title: "Unexplained demand spikes",
      sub: `${unexplained} at ${store} with no known cause`,
      go: () => (window.location.hash = hrefFor("copilot")),
    });
  }
  const h = health.data;
  if (h) {
    alerts.push({
      key: "drift",
      icon: Pulse,
      tone: "blue",
      title: "Forecast drift",
      sub: `${h.series_drifting} of ${h.series_checked} series drifting (${fmtPct(h.series_drifting / Math.max(1, h.series_checked), 0)})`,
      go: () => showSection("coverage"),
    });
  }
  const loading = (worklist.loading && !w) || (anomalies.loading && !a) || (health.loading && !h);

  return (
    <Card
      id="alerts"
      title="Alerts & Notifications"
      onRefresh={() => {
        worklist.reload();
        anomalies.reload();
        health.reload();
      }}
    >
      {alerts.length === 0 && loading ? (
        <RowsSkeleton rows={4} height={61} />
      ) : alerts.length === 0 ? (
        <Empty error title="No alerts loaded" detail="The worklist, anomaly log and drift check did not respond." />
      ) : (
        <ul className="mt-[13px] flex flex-col gap-3">
          {alerts.map((al) => (
            <li key={al.key}>
              <button
                type="button"
                onClick={al.go}
                className={`${rowBase} group w-full text-left transition-[filter] duration-150 hover:brightness-[0.985]`}
                style={{
                  background: `linear-gradient(90deg, color-mix(in srgb, ${C[al.tone]} 6%, var(--card)), color-mix(in srgb, ${C[al.tone]} 3%, var(--card)))`,
                }}
              >
                <IconDot icon={al.icon} tone={al.tone} strength={13} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[14.5px] leading-5 font-medium text-text">{al.title}</span>
                  <span className="tnum mt-0.5 block truncate text-[12px] text-text-2">{al.sub}</span>
                </span>
                <CaretRight size={20} className="shrink-0 text-text transition-transform duration-150 group-hover:translate-x-0.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

// ------------------------------------------------------------ reorders

export function ReorderCard({ worklist }: { worklist: Load<Worklist> }) {
  const w = worklist.data;
  const picks = (w?.items ?? []).filter((i) => i.should_order).slice(0, 3);
  let body: ReactNode;
  if (!w && worklist.loading) body = <RowsSkeleton rows={3} height={83} />;
  else if (!w) body = <Empty error title="Worklist unavailable" detail={worklist.error} />;
  else if (picks.length === 0) body = <Empty title="Nothing to reorder" detail="Every SKU at this store is above its reorder point." />;
  else
    body = (
      <ul className="mt-[13px] flex flex-col gap-3">
        {picks.map((i) => (
          <li key={i.sku_id} className="flex min-h-[83px] items-center gap-3.5 rounded-[18px] bg-card-2 py-[5px] pr-4 pl-[5px] shadow-[var(--shadow-row)]">
            <span
              className="grid size-[73px] shrink-0 place-content-center rounded-[14px] bg-card text-center"
              aria-hidden="true"
            >
              <span className="tnum text-[21px] leading-none font-semibold tracking-[-0.02em] text-blue">{i.sku_id.replace(/^\D+/, "")}</span>
              <span className="mt-1.5 text-[10.5px] font-medium tracking-[0.06em] text-text-3">{i.abc_xyz}</span>
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[15.5px] font-medium text-text">{i.sku_id}</p>
              <p className="tnum mt-1.5 text-[13px] text-pretty text-text-2 lg:truncate">
                {fmtPct(i.stockout_probability, 0)}&nbsp;stockout · {i.days_of_cover.toFixed(1)}&nbsp;days cover
              </p>
            </div>
            <div className="shrink-0 text-left">
              <p className="tnum text-[18px] font-medium text-text">{fmtMoney(i.order_value)}</p>
              <p className="tnum mt-1 text-[12px] text-text-2">{fmtInt(i.order_qty)} units</p>
            </div>
          </li>
        ))}
      </ul>
    );
  return (
    <Card id="reorders" title="Top Reorder Recommendations" onRefresh={worklist.reload}>
      {body}
    </Card>
  );
}

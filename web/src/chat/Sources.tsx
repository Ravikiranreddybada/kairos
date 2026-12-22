import {
  CaretDown,
  BookOpen,
  ChartLineUp,
  Database,
  Gauge,
  ListChecks,
  Megaphone,
  Package,
  Pulse,
  Scales,
  TreeStructure,
  Warning,
  type Icon,
} from "@phosphor-icons/react";
import { useEffect, useId, useState } from "react";
import { evidenceFor } from "../api";
import { ms, toolLabel } from "../format";
import type { ToolCall } from "../types";
import { EvidenceView } from "./evidence/Views";

const ICON: Record<string, { icon: Icon; tone: string }> = {
  get_forecast: { icon: ChartLineUp, tone: "text-blue bg-blue-soft" },
  explain_forecast: { icon: ChartLineUp, tone: "text-blue bg-blue-soft" },
  inventory_policy: { icon: Package, tone: "text-violet bg-violet-soft" },
  inventory_status: { icon: Package, tone: "text-violet bg-violet-soft" },
  sales_totals: { icon: ChartLineUp, tone: "text-blue bg-blue-soft" },
  reorder_worklist: { icon: ListChecks, tone: "text-violet bg-violet-soft" },
  simulate_supply_risk: { icon: Warning, tone: "text-amber bg-amber-soft" },
  network_pooling: { icon: TreeStructure, tone: "text-cyan bg-blue-soft" },
  what_if_promo: { icon: Megaphone, tone: "text-green bg-green-soft" },
  model_health: { icon: Gauge, tone: "text-green bg-green-soft" },
  detect_anomalies: { icon: Pulse, tone: "text-red bg-red-soft" },
  decision_history: { icon: Scales, tone: "text-text-2 bg-card shadow-[inset_0_0_0_1px_var(--line)]" },
  run_sql: { icon: Database, tone: "text-text-2 bg-card shadow-[inset_0_0_0_1px_var(--line)]" },
  search_docs: { icon: BookOpen, tone: "text-text-2 bg-card shadow-[inset_0_0_0_1px_var(--line)]" },
  browse_docs: { icon: BookOpen, tone: "text-text-2 bg-card shadow-[inset_0_0_0_1px_var(--line)]" },
};

// Evidence is re-read once per turn and tool call, then kept for the tab's life.
const cache = new Map<string, Promise<unknown>>();

type State = { kind: "loading" } | { kind: "ok"; data: unknown } | { kind: "error"; message: string } | { kind: "none" };

function Evidence({ cacheKey, call, citations }: { cacheKey: string; call: ToolCall; citations: string[] }) {
  const src = call.is_error ? null : evidenceFor(call);
  const [state, setState] = useState<State>(src ? { kind: "loading" } : { kind: "none" });
  useEffect(() => {
    if (!src) return;
    let live = true;
    let p = cache.get(cacheKey);
    if (!p) {
      p = src.load();
      cache.set(cacheKey, p);
      p.catch(() => cache.delete(cacheKey));
    }
    p.then(
      (data) => live && setState({ kind: "ok", data }),
      (e: Error) => live && setState({ kind: "error", message: e.message }),
    );
    return () => {
      live = false;
    };
    // the key identifies the call; src is derived from it
  }, [cacheKey]);

  const inputs = Object.entries(call.input ?? {}).filter(([k, v]) => v != null && k !== "query");
  return (
    <div className="chat-enter pt-2 pb-3 pl-1 pr-1 sm:pl-[34px]">
      {inputs.length > 0 && (
        <p className="mb-3 flex flex-wrap gap-x-3 gap-y-0.5 text-[12px] text-text-3">
          {inputs.map(([k, v]) => (
            <span key={k}>
              {k.replace(/_/g, " ")} <span className="font-medium tabular-nums text-text-2">{String(v)}</span>
            </span>
          ))}
        </p>
      )}
      {call.is_error ? (
        <p className="text-[13px] text-red">This tool call failed. The answer did not use it.</p>
      ) : state.kind === "loading" ? (
        <div role="status" className="grid gap-2">
          <span className="sr-only">Loading evidence</span>
          <div className="h-20 rounded-[12px] bg-card-2" aria-hidden />
          <div className="h-3 w-2/3 rounded-full bg-card-2" aria-hidden />
        </div>
      ) : state.kind === "error" ? (
        <p className="text-[13px] text-text-2">Could not re-read this evidence. {state.message}</p>
      ) : state.kind === "ok" ? (
        <EvidenceView name={call.name} data={state.data} />
      ) : (
        <EvidenceView name={call.name} data={null} input={call.input} citations={citations} />
      )}
      <p className="mt-3 text-[11.5px] text-text-3">
        Read-only tool, {ms(call.latency_ms)}.{state.kind === "ok" ? " Shows the data returned when this source was opened." : ""}
      </p>
    </div>
  );
}

function Source({ turnId, index, call, citations }: { turnId: string; index: number; call: ToolCall; citations: string[] }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const { icon: Glyph, tone } = ICON[call.name] ?? { icon: Database, tone: "text-text-2 bg-card shadow-[inset_0_0_0_1px_var(--line)]" };
  const endpoint = evidenceFor(call)?.endpoint;
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="chat-press group flex min-h-9 w-full items-center gap-2.5 rounded-[10px] px-1 text-left hover:bg-card"
      >
        <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-full ${tone}`}>
          <Glyph size={13} weight="bold" aria-hidden />
        </span>
        <span className="min-w-0 flex-1 truncate text-[14px] text-text">
          <span className="font-medium">{toolLabel[call.name] ?? call.name}</span>
          {endpoint && <span className="ml-2 font-mono text-[11.5px] text-text-3 max-sm:hidden">{endpoint}</span>}
          {call.is_error && <span className="ml-2 text-[12px] text-red">failed</span>}
        </span>
        <CaretDown
          size={13}
          weight="bold"
          aria-hidden
          className={`chat-caret mr-1.5 shrink-0 text-text-3 group-hover:text-text ${open ? "rotate-180" : ""}`}
        />
      </button>
      <div id={id} hidden={!open}>
        {open && <Evidence cacheKey={`${turnId}:${index}`} call={call} citations={citations} />}
      </div>
    </li>
  );
}

/** "N sources found": every tool the copilot called, each expandable into the data it read. */
export function Sources({ turnId, calls, citations }: { turnId: string; calls: ToolCall[]; citations: string[] }) {
  if (!calls.length) return null;
  return (
    <section aria-label="Sources" className="rounded-[14px] bg-card-2 px-3 pt-2.5 pb-2">
      <h3 className="px-1 pb-1 text-[13.5px] text-text-3">
        <span className="tabular-nums">{calls.length}</span> {calls.length === 1 ? "source" : "sources"} found
      </h3>
      <ul className="grid">
        {calls.map((c, i) => (
          <Source key={i} turnId={turnId} index={i} call={c} citations={citations} />
        ))}
      </ul>
    </section>
  );
}

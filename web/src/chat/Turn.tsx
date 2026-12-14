import { skuHref } from "../shell/router";
import { ArrowClockwise, CaretDown, Check, Copy } from "@phosphor-icons/react";
import { useEffect, useId, useRef, useState } from "react";
import { ms, runLabel, toolLabel } from "../format";
import type { ChatResult, NodeEvent } from "../types";
import { Answer, cleanAnswer } from "./Answer";
import { Sources } from "./Sources";
import type { Turn } from "./useChat";

function workingLine(nodes: NodeEvent[]): string {
  const last = nodes[nodes.length - 1];
  if (!last) return "Sending the question";
  const tools = [...nodes].reverse().find((n) => n.tools?.length)?.tools;
  switch (last.node) {
    case "guard":
    case "route":
      return "Reading the question";
    case "cache":
      return "Checking recent answers";
    case "llm":
      return last.tools?.length ? `Calling ${last.tools.map((t) => toolLabel[t] ?? t).join(", ")}` : "Writing the answer";
    case "tools":
      return tools?.length ? `Reading ${tools.map((t) => (toolLabel[t] ?? t).toLowerCase()).join(", ")}` : "Running tools";
    case "verify":
      return "Checking each figure against the tool results";
    case "finalize":
      return "Finishing";
  }
}

/** One line about how the answer was made, shown only when something is off. */
function notice(r: ChatResult): string | null {
  const g = r.grounding ?? {};
  switch (r.status) {
    case "blocked":
      return "The guard refused this request before any tool ran.";
    case "degraded":
      return "The model was unavailable, so this shows the tool results directly.";
    case "budget_exhausted":
      return "The step budget ran out, so this answer may be partial.";
  }
  if (g.passed === false) {
    const n = g.ungrounded?.length ?? 0;
    return `${n} ${n === 1 ? "figure" : "figures"} could not be traced to a tool result. ${n === 1 ? "It is" : "They are"} underlined.`;
  }
  return null;
}

function grounding(r: ChatResult): string {
  const g = r.grounding ?? {};
  if (g.checked == null) return "Not run";
  if (g.checked === 0) return "No figures to trace";
  const ok = g.checked - (g.ungrounded?.length ?? 0);
  return `${ok} of ${g.checked} figures traced to tool results`;
}

function DetailsList({ r, id }: { r: ChatResult; id: string }) {
  const u = r.usage ?? {};
  const rows: [string, string][] = [
    ["Grounding", grounding(r)],
    ["Status", r.status === "cached" ? "Answered from cache" : r.status],
    ["Model tier", r.tier],
    ["Tokens in / out", `${(u.input_tokens ?? 0).toLocaleString("en-US")} / ${(u.output_tokens ?? 0).toLocaleString("en-US")}`],
    ["Cache read", `${(u.cache_read_tokens ?? 0).toLocaleString("en-US")} tokens`],
    ["Cost", `$${r.cost_usd.toFixed(4)}`],
    ["Latency", ms(r.latency_ms)],
    ...(r.extra?.steps != null ? ([["Model steps", String(r.extra.steps)]] as [string, string][]) : []),
    ...(r.extra?.revisions ? ([["Revisions", String(r.extra.revisions)]] as [string, string][]) : []),
    ["Trace id", r.trace_id ?? "-"],
    ["Champion run", runLabel(r.data_version)],
  ];
  const ref = useRef<HTMLDListElement>(null);
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    ref.current?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  }, []);
  return (
    <dl
      ref={ref}
      id={id}
      className="chat-enter grid grid-cols-[max-content_minmax(0,1fr)] gap-x-6 gap-y-1.5 rounded-[14px] px-3.5 py-3 text-[13px] shadow-[inset_0_0_0_1px_var(--line)]"
    >
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-text-3">{k}</dt>
          <dd className="min-w-0 break-words tabular-nums text-text-2">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function OutlineButton({ onClick, disabled, children, label }: { onClick: () => void; disabled?: boolean; children: React.ReactNode; label?: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      className="chat-press inline-flex h-8 items-center gap-1.5 rounded-full bg-card px-3 text-[13px] font-medium text-text shadow-[inset_0_0_0_1px_var(--line-2)]
        hover:bg-card-2 disabled:cursor-not-allowed disabled:opacity-45"
    >
      {children}
    </button>
  );
}

export function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="chat-pretty max-w-[min(80%,460px)] rounded-[18px] bg-[var(--chat-bubble)] px-4 py-3 text-[15px] leading-[1.55] whitespace-pre-wrap text-text">
        {text}
      </p>
    </div>
  );
}

export function AssistantTurn({ turn, busy, onRetry, canPlan }: { turn: Turn; busy: boolean; onRetry: () => void; canPlan: boolean }) {
  const [copied, setCopied] = useState(false);
  const [details, setDetails] = useState(false);
  const detailsId = useId();

  if (turn.phase === "routing") {
    return (
      <p className="chat-working w-fit text-[15px] font-medium" role="status" aria-live="polite">
        {workingLine(turn.nodes)}
      </p>
    );
  }

  if (turn.phase === "error" || !turn.result) {
    return (
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2" role="alert">
        <p className="text-[14.5px] text-text-2">
          <span className="font-semibold text-text">No answer.</span> {turn.error ?? "Something went wrong."}
        </p>
        <OutlineButton onClick={onRetry} disabled={busy}>
          <ArrowClockwise size={14} weight="bold" aria-hidden />
          Try again
        </OutlineButton>
      </div>
    );
  }

  const r = turn.result;
  const note = notice(r);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(cleanAnswer(r.answer));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1400);
    } catch {
      // clipboard blocked: nothing to do
    }
  };

  return (
    <div className="grid gap-3">
      {note && <p className="text-[13.5px] text-text-2 [text-wrap:pretty]">{note}</p>}
      <div aria-live="polite">
        <Answer result={r} />
      </div>
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          aria-expanded={details}
          aria-controls={detailsId}
          onClick={() => setDetails((d) => !d)}
          className="chat-press -ml-2 inline-flex h-8 items-center gap-1 rounded-full px-2 text-[13px] font-medium text-text-3 hover:bg-card-2 hover:text-text-2"
        >
          Details
          <CaretDown size={12} weight="bold" aria-hidden className={`chat-caret ${details ? "rotate-180" : ""}`} />
        </button>
        <div className="flex items-center gap-2">
          <OutlineButton onClick={copy} label={copied ? "Copied" : "Copy answer"}>
            {copied ? <Check size={14} weight="bold" aria-hidden className="text-green" /> : <Copy size={14} aria-hidden />}
            {copied ? "Copied" : "Copy"}
          </OutlineButton>
          <OutlineButton onClick={onRetry} disabled={busy} label="Try again">
            <ArrowClockwise size={14} aria-hidden />
            Try again
          </OutlineButton>
        </div>
      </div>
      {details && <DetailsList r={r} id={detailsId} />}
      {canPlan && r.tool_calls.filter((tool) => tool.name === "inventory_policy" && !tool.is_error).map((tool, index) => {
        const store = tool.input?.store_id;
        const sku = tool.input?.sku_id;
        if (typeof store !== "string" || typeof sku !== "string") return null;
        return <a key={index} href={skuHref(store, sku)} className="text-sm text-blue-deep underline">Review order draft for {sku} at {store}</a>;
      })}
      <Sources turnId={turn.id} calls={r.tool_calls} citations={r.citations} />
    </div>
  );
}

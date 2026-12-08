import type { ReactNode } from "react";
import type { ChatResult } from "../types";

const DEGRADED_PREFIX = /^\(AI summary unavailable.*?\)\n?/;
const UNVERIFIED_SUFFIX = /\n*\W*Some figures above could not be verified against tool outputs\.?\s*$/u;
// Inline source refs, inline code, bold, identifiers (stores, SKUs, run ids), then free-standing figures.
const TOKEN =
  /(\[source:\s*[^\]]+\])|(`[^`]+`)|(\*\*[^*]+\*\*)|((?:SKU\d{3}|S\d{2}|\d{8}T\d+Z)(?![A-Za-z\d]))|((?<![A-Za-z_\d.])-?\d[\d,]*(?:\.\d+)?%?(?![A-Za-z_\d]))/g;

export function cleanAnswer(answer: string): string {
  return answer.replace(DEGRADED_PREFIX, "").replace(UNVERIFIED_SUFFIX, "").trim();
}

const norm = (s: string) => s.replace(/[,%]/g, "").replace(/\.0+$/, "");

function inline(text: string, ungrounded: Set<string>): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(TOKEN)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    if (m[1]) {
      const ref = m[1].replace(/^\[source:\s*/, "").replace(/\]$/, "");
      out.push(
        <cite key={at} className="mx-0.5 rounded-[6px] bg-card-2 px-1.5 py-px text-[12px] font-medium not-italic text-text-2">
          {ref}
        </cite>,
      );
    } else if (m[2]) {
      out.push(
        <code key={at} className="rounded-[6px] bg-card-2 px-1.5 py-px font-mono text-[12.5px] text-text">
          {m[2].slice(1, -1)}
        </code>,
      );
    } else if (m[3]) {
      out.push(
        <strong key={at} className="font-semibold text-text">
          {inline(m[3].slice(2, -2), ungrounded)}
        </strong>,
      );
    } else if (m[4]) {
      out.push(
        <span key={at} className="font-medium tabular-nums text-text">
          {m[4]}
        </span>,
      );
    } else {
      const bad = ungrounded.has(norm(m[5]));
      out.push(
        <span
          key={at}
          className={`font-semibold tabular-nums text-text ${bad ? "text-red underline decoration-red/60 decoration-wavy underline-offset-4" : ""}`}
          title={bad ? "Not found in any tool result" : undefined}
        >
          {m[5]}
        </span>,
      );
    }
    last = at + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Plain-text answer: bold section headings, numbered lists with small number markers. */
export function Answer({ result }: { result: ChatResult }) {
  const ungrounded = new Set((result.grounding?.ungrounded ?? []).map(norm));
  const lines = cleanAnswer(result.answer).split("\n");
  const blocks: ReactNode[] = [];
  let list: { n: number; body: string; key: number }[] = [];
  const flush = () => {
    if (!list.length) return;
    blocks.push(
      <ol key={`l${blocks.length}`} className="grid gap-2.5">
        {list.map((it) => (
          <li key={it.key} className="grid grid-cols-[18px_minmax(0,1fr)] gap-x-2.5">
            <span
              aria-hidden
              className="mt-[3px] grid h-[18px] w-[18px] place-items-center rounded-[5px] bg-card-2 text-[11px] font-semibold tabular-nums text-text-2 shadow-[inset_0_0_0_1px_var(--line)]"
            >
              {it.n}
            </span>
            <span className="chat-pretty">{inline(it.body, ungrounded)}</span>
          </li>
        ))}
      </ol>,
    );
    list = [];
  };
  lines.forEach((line, i) => {
    const item = /^\s*(?:(\d+)[.)]|[-*•])\s+(.*)$/.exec(line);
    if (item) {
      list.push({ n: item[1] ? Number(item[1]) : list.length + 1, body: item[2], key: i });
      return;
    }
    flush();
    const t = line.trim();
    if (!t) return;
    const heading = /^#{1,4}\s+(.*)$/.exec(t) ?? /^\*\*([^*]+)\*\*:?$/.exec(t);
    if (heading || (t.endsWith(":") && t.length <= 120)) {
      const text = heading ? heading[1] : t;
      blocks.push(
        <p key={i} className="chat-balance font-semibold text-text">
          {inline(text, ungrounded)}
        </p>,
      );
      return;
    }
    blocks.push(
      <p key={i} className="chat-pretty">
        {inline(t, ungrounded)}
      </p>,
    );
  });
  flush();

  return <div className="grid max-w-[68ch] gap-3 text-[15px] leading-[1.6] text-text-2">{blocks}</div>;
}

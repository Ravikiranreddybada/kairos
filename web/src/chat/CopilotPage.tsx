import {
  ChartLineUp,
  ClockCounterClockwise,
  Copy,
  DotsThree,
  Gauge,
  NotePencil,
  SidebarSimple,
  Trash,
  Warning,
  X,
  type Icon,
} from "@phosphor-icons/react";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import "./chat.css";
import { cleanAnswer } from "./Answer";
import { HaloComposer, ThreadComposer } from "./Composer";
import { History } from "./History";
import { LogoMark } from "../shell/Logo";
import { Menu, type MenuItem } from "./parts";
import { AssistantTurn, UserBubble } from "./Turn";
import { titleOf, useChat, type Conversation } from "./useChat";

const SUGGESTIONS: { q: string; title: string; caption: string; icon: Icon }[] = [
  { q: "Should we reorder SKU011 at S01?", title: "Should we reorder SKU011 at S01?", caption: "Reorder check", icon: ChartLineUp },
  {
    q: "Which SKUs at S01 carry the most stockout risk?",
    title: "Which SKUs at S01 carry the most stockout risk?",
    caption: "Stockout risk",
    icon: Warning,
  },
  { q: "Is the forecast model drifting?", title: "Is the forecast model drifting?", caption: "Model health", icon: Gauge },
];

function stamp(iso: string): string {
  const d = new Date(iso);
  const t = d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  const start = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((start(new Date()) - start(d)) / 86_400_000);
  if (days <= 0) return `Today ${t}`;
  if (days === 1) return `Yesterday ${t}`;
  return `${d.toLocaleDateString("en-US", { month: "short", day: "numeric" })}, ${t}`;
}

function asText(c: Conversation): string {
  return c.turns
    .map((t) => `Q: ${t.question}\n\nA: ${t.result ? cleanAnswer(t.result.answer) : (t.error ?? "(no answer)")}`)
    .join("\n\n---\n\n");
}

const roundGhost =
  "chat-press chat-ghost grid h-[46px] w-[46px] place-items-center rounded-full text-text-2 hover:bg-card hover:text-text";

// --------------------------------------------------------------------------- empty state

function EmptyState({ chat, settings }: { chat: ReturnType<typeof useChat>; settings: MenuItem[] }) {
  // No in-panel brand bar or avatar: the shell's top bar already carries the mark, and nobody is
  // signed in (the server proxy holds the API key), so there is no name to greet.
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="chat-scroll flex min-h-0 flex-1 flex-col overflow-y-auto">
        <section className="chat-enter flex flex-col items-center px-6 pt-[clamp(24px,8vh,104px)] text-center">
          <span className="max-sm:hidden">
            <LogoMark size={80} />
          </span>
          <span className="sm:hidden">
            <LogoMark size={52} />
          </span>
          <h1 className="chat-balance mt-5 text-[27px] leading-[1.18] font-semibold tracking-[-0.025em] sm:mt-8 sm:text-[40px]">
            <span className="block text-text-3">Copilot</span>
            <span className="block text-text">Ask about any SKU or store</span>
          </h1>
          <p className="chat-pretty mt-3 max-w-[500px] text-[15px] leading-[1.45] text-text-2 sm:text-[17px]">
            Answers are built from the forecast, inventory and decision tools, and each one lists the sources it
            read.
          </p>
        </section>

        <div className="min-h-8 flex-1" />

        <div className="mx-auto w-full max-w-[648px] px-4 pb-4 sm:px-0 sm:pb-6">
          <ul
            aria-label="Suggested questions"
            className="chat-snap -mx-4 mb-5 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4 pb-1 sm:mx-0 sm:mb-[26px] sm:grid sm:grid-cols-3 sm:gap-[18px] sm:overflow-visible sm:px-0"
          >
            {SUGGESTIONS.map(({ q, title, caption, icon: Glyph }, i) => (
              <li key={q} className="snap-start max-sm:w-[176px] max-sm:shrink-0">
                <button
                  type="button"
                  disabled={chat.busy}
                  onClick={() => chat.send(q, { exact: true })}
                  className="chat-card chat-enter flex aspect-[204/192] w-full flex-col items-start rounded-[22px] p-[20px] text-left disabled:opacity-60 sm:p-[22px]"
                  style={{ animationDelay: `${60 + i * 40}ms` }}
                >
                  <span className="chat-tile grid h-[50px] w-[50px] place-items-center rounded-[14px]">
                    <Glyph size={22} weight="bold" aria-hidden />
                  </span>
                  <span className="chat-balance mt-auto text-[16.5px] leading-[1.3] font-medium tracking-[-0.01em] text-text sm:text-[17.5px]">
                    {title}
                  </span>
                  <span className="mt-2 text-[13px] text-text-3">{caption}</span>
                </button>
              </li>
            ))}
          </ul>
          <HaloComposer
            busy={chat.busy}
            scope={chat.scope}
            onScope={chat.setScope}
            onSend={(q) => chat.send(q)}
            onStop={chat.stop}
            settings={settings}
          />
        </div>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- conversation

function ConversationView({
  chat,
  conv,
  onHistory,
  historyOpen,
}: {
  chat: ReturnType<typeof useChat>;
  conv: Conversation;
  onHistory: () => void;
  historyOpen: boolean;
}) {
  const end = useRef<HTMLDivElement>(null);
  const last = conv.turns[conv.turns.length - 1];
  const progress = `${conv.turns.length}:${last?.phase}:${last?.nodes.length}`;

  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    end.current?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "end" });
  }, [progress]);

  const menu: MenuItem[] = [
    { label: "New conversation", icon: <NotePencil size={15} />, onSelect: () => chat.open(null) },
    { label: "Copy conversation", icon: <Copy size={15} />, onSelect: () => void navigator.clipboard?.writeText(asText(conv)).catch(() => {}) },
    { label: "Delete conversation", icon: <Trash size={15} />, tone: "danger", onSelect: () => chat.remove(conv.id) },
  ];

  const iconBtn = "chat-press grid h-8 w-8 place-items-center rounded-full text-text-2 hover:bg-card-2 hover:text-text";

  return (
    <div className="flex h-full min-h-0 justify-center p-2 sm:p-4 lg:p-6">
      <section aria-label="Conversation" className="chat-sheet chat-enter flex h-full min-h-0 w-full max-w-[780px] flex-col rounded-[24px] sm:rounded-[28px]">
        <header className="flex items-center gap-2 px-4 pt-3.5 pb-2 sm:px-6 sm:pt-4">
          <LogoMark size={22} />
          <h2 className="min-w-0 flex-1 truncate text-[15px] font-semibold text-text" title={titleOf(conv)}>
            {titleOf(conv)}
          </h2>
          <Menu
            label="Conversation actions"
            align="end"
            items={menu}
            trigger={(p) => (
              <button type="button" {...p} aria-label="Conversation actions" className={iconBtn}>
                <DotsThree size={20} weight="bold" aria-hidden />
              </button>
            )}
          />
          <button type="button" onClick={onHistory} aria-expanded={historyOpen} aria-label="Conversation history" className={iconBtn}>
            <ClockCounterClockwise size={17} aria-hidden />
          </button>
          <button type="button" onClick={() => chat.open(null)} aria-label="Close conversation" className={iconBtn}>
            <X size={17} aria-hidden />
          </button>
        </header>

        <div className="chat-scroll chat-fade min-h-0 flex-1 overflow-y-auto px-4 sm:px-6">
          <ol className="grid gap-5 pt-2 pb-6">
            {conv.turns.map((t, i) => {
              const prev = conv.turns[i - 1];
              const gap = !prev || new Date(t.createdAt).getTime() - new Date(prev.createdAt).getTime() > 30 * 60_000;
              return (
                <Fragment key={t.id}>
                  {gap && (
                    <li className="text-center text-[12.5px] text-text-3 tabular-nums">
                      <time dateTime={t.createdAt}>{stamp(t.createdAt)}</time>
                    </li>
                  )}
                  <li className="chat-enter grid gap-5">
                    <UserBubble text={t.question} />
                    <AssistantTurn turn={t} busy={chat.busy} onRetry={() => chat.send(t.question, { exact: true })} />
                  </li>
                </Fragment>
              );
            })}
          </ol>
          <div ref={end} />
        </div>

        <div className="px-4 pt-1 pb-4 sm:px-6 sm:pb-5">
          <ThreadComposer
            key={conv.id}
            busy={chat.busy}
            scope={chat.scope}
            onScope={chat.setScope}
            onSend={(q) => chat.send(q)}
            onStop={chat.stop}
            autoFocus
          />
        </div>
      </section>
    </div>
  );
}

// --------------------------------------------------------------------------- page

export function CopilotPage({ initialQuestion }: { initialQuestion?: string }) {
  const chat = useChat();
  const [historyOpen, setHistoryOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const conv = chat.current;

  // #/copilot?q=... (from "Ask the copilot" on a page): start a fresh conversation with that question,
  // once, then drop q from the address so a reload does not ask it again.
  const pending = useRef<string | null>(initialQuestion?.trim() || null);
  useEffect(() => {
    if (!pending.current) return;
    if (chat.current) {
      chat.open(null);
      return;
    }
    if (chat.busy) return;
    // Deferred a tick: StrictMode's rehearsal unmount would otherwise abort the request it just started.
    const t = window.setTimeout(() => {
      const q = pending.current;
      if (!q) return;
      pending.current = null;
      window.history.replaceState(null, "", "#/copilot");
      void chat.send(q, { exact: true });
    }, 0);
    return () => window.clearTimeout(t);
  }, [chat.current, chat.busy]); // eslint-disable-line react-hooks/exhaustive-deps

  const closeHistory = useCallback(() => {
    setHistoryOpen(false);
    toggle.current?.focus();
  }, []);

  const settings: MenuItem[] = [
    { label: "Conversation history", icon: <ClockCounterClockwise size={15} />, onSelect: () => setHistoryOpen(true) },
    ...(chat.conversations.length
      ? [{ label: "Clear all history", icon: <Trash size={15} />, tone: "danger" as const, onSelect: chat.clear }]
      : []),
  ];

  return (
    <div className="chat h-full min-h-0">
      <div className="chat-frame relative h-full min-h-0 overflow-hidden rounded-[24px] sm:rounded-[32px]">
        {conv ? (
          <ConversationView chat={chat} conv={conv} onHistory={() => setHistoryOpen((o) => !o)} historyOpen={historyOpen} />
        ) : (
          <EmptyState chat={chat} settings={settings} />
        )}

        <button
          ref={toggle}
          type="button"
          onClick={() => setHistoryOpen((o) => !o)}
          aria-expanded={historyOpen}
          aria-label={historyOpen ? "Hide conversation history" : "Show conversation history"}
          className={`${roundGhost} absolute bottom-6 left-6 z-10 max-sm:hidden ${conv ? "max-lg:hidden" : ""}`}
        >
          <SidebarSimple size={18} aria-hidden />
        </button>

        {historyOpen && (
          <>
            <div aria-hidden className="absolute inset-0 z-10 bg-[rgb(16_24_40/0.06)]" onClick={closeHistory} />
            <History
              conversations={chat.conversations}
              openId={conv?.id ?? null}
              sessionId={conv?.sessionId ?? null}
              onOpen={(id) => {
                chat.open(id);
                setHistoryOpen(false);
              }}
              onNew={() => {
                chat.open(null);
                setHistoryOpen(false);
              }}
              onRemove={chat.remove}
              onClose={closeHistory}
            />
          </>
        )}
      </div>
    </div>
  );
}

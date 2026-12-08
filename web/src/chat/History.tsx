import { NotePencil, Trash, X } from "@phosphor-icons/react";
import { useEffect, useRef } from "react";
import { titleOf, type Conversation } from "./useChat";

function group(iso: string): string {
  const d = new Date(iso);
  const today = new Date();
  const start = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((start(today) - start(d)) / 86_400_000);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 7) return "This week";
  return "Earlier";
}

const time = (iso: string) => new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
const date = (iso: string) => new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });

/** Conversation history drawer, inside the frame. Replaces the old requisition pad list. */
export function History({
  conversations,
  openId,
  sessionId,
  onOpen,
  onNew,
  onRemove,
  onClose,
}: {
  conversations: Conversation[];
  openId: string | null;
  sessionId: string | null;
  onOpen: (id: string) => void;
  onNew: () => void;
  onRemove: (id: string) => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    ref.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const groups: [string, Conversation[]][] = [];
  for (const c of conversations) {
    const g = group(c.updatedAt);
    const last = groups[groups.length - 1];
    if (last && last[0] === g) last[1].push(c);
    else groups.push([g, [c]]);
  }

  return (
    <aside
      ref={ref}
      aria-label="Conversation history"
      className="chat-drawer chat-sheet absolute top-3 bottom-3 left-3 z-20 flex w-[min(300px,calc(100%-24px))] flex-col rounded-[24px]"
    >
      <div className="flex items-center justify-between gap-2 px-4 pt-4 pb-2">
        <h2 className="text-[15px] font-semibold text-text">History</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close history"
          className="chat-press grid h-8 w-8 place-items-center rounded-full text-text-2 hover:bg-card-2 hover:text-text"
        >
          <X size={16} aria-hidden />
        </button>
      </div>
      <div className="px-3 pb-2">
        <button
          type="button"
          data-autofocus
          onClick={onNew}
          className="chat-press flex h-10 w-full items-center gap-2.5 rounded-[12px] px-2.5 text-[14px] font-medium text-text hover:bg-card-2"
        >
          <span className="chat-tile grid h-7 w-7 place-items-center rounded-[8px]">
            <NotePencil size={14} aria-hidden />
          </span>
          New conversation
        </button>
      </div>
      <div className="chat-scroll min-h-0 flex-1 overflow-y-auto px-3 pb-3">
        {conversations.length === 0 ? (
          <p className="px-2.5 pt-2 text-[13.5px] leading-5 text-text-3">
            Questions you ask show up here. They are kept in this browser only.
          </p>
        ) : (
          groups.map(([g, items]) => (
            <section key={g} className="pt-3">
              <h3 className="px-2.5 pb-1 text-[12px] font-medium text-text-3">{g}</h3>
              <ul>
                {items.map((c) => {
                  const active = c.id === openId;
                  const pending = c.turns.some((t) => t.phase === "routing");
                  return (
                    <li key={c.id} className="group relative">
                      <button
                        type="button"
                        onClick={() => onOpen(c.id)}
                        aria-current={active ? "true" : undefined}
                        className={`chat-press flex w-full flex-col items-start rounded-[12px] py-2 pr-10 pl-2.5 text-left ${active ? "bg-blue-soft" : "hover:bg-card-2"}`}
                      >
                        <span className="w-full truncate text-[14px] font-medium text-text">{titleOf(c)}</span>
                        <span className="text-[12px] tabular-nums text-text-3">
                          {pending ? "Answering..." : `${c.turns.length} ${c.turns.length === 1 ? "question" : "questions"} · ${g === "Today" || g === "Yesterday" ? time(c.updatedAt) : date(c.updatedAt)}`}
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() => onRemove(c.id)}
                        aria-label={`Delete "${titleOf(c)}"`}
                        className="chat-press absolute top-1/2 right-1.5 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-full text-text-3 opacity-0 hover:bg-card hover:text-red focus-visible:opacity-100 group-hover:opacity-100 max-md:opacity-100"
                      >
                        <Trash size={14} aria-hidden />
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))
        )}
      </div>
      {sessionId && (
        <p className="border-t border-line px-5 py-3 font-mono text-[11px] text-text-3">
          Session <span className="text-text-2">{sessionId}</span>
        </p>
      )}
    </aside>
  );
}

import { storeForQuestion } from "../shell/router";
import { useCallback, useEffect, useReducer, useRef } from "react";
import { streamChat } from "../api";
import type { ChatResult, NodeEvent, Phase } from "../types";

// Conversation history lives in this browser only: a convenience, not a record.
// The real record is the API's session memory and audit log.
const KEY = "kairos.chat.v1";
const LEGACY_KEY = "kairos.pad.v1"; // the old requisition pad; migrated once into one conversation

export interface Turn {
  id: string;
  question: string; // exactly what was sent to the API
  createdAt: string;
  phase: Exclude<Phase, "draft">;
  nodes: NodeEvent[];
  result?: ChatResult;
  error?: string;
}

export interface Conversation {
  id: string;
  sessionId: string; // API session: the copilot remembers earlier turns of this conversation
  createdAt: string;
  updatedAt: string;
  turns: Turn[]; // oldest first
}

interface State {
  conversations: Conversation[]; // most recently used first
  openId: string | null; // null = empty state, the next question starts a conversation
  scope: string | null; // store scope ("S01"), or null for all stores
}

type Action =
  | { type: "open"; id: string | null }
  | { type: "ask"; conversationId: string; sessionId: string; turn: Turn }
  | { type: "node"; conversationId: string; turnId: string; ev: NodeEvent }
  | { type: "done"; conversationId: string; turnId: string; result: ChatResult }
  | { type: "fail"; conversationId: string; turnId: string; error: string }
  | { type: "remove"; id: string }
  | { type: "clear" }
  | { type: "scope"; scope: string | null };

const newSession = () => `chat-${crypto.randomUUID()}`;
const INTERRUPTED = "Interrupted before the answer arrived.";

function interrupt(t: Turn): Turn {
  return t.phase === "routing" ? { ...t, phase: "error", error: INTERRUPTED } : t;
}

function migrateLegacy(): Conversation[] {
  try {
    const raw = localStorage.getItem(LEGACY_KEY);
    if (!raw) return [];
    const pad = JSON.parse(raw) as {
      sessionId: string;
      items: { id: string; question: string; createdAt: string; phase: Turn["phase"] | "draft"; nodes: NodeEvent[]; result?: ChatResult; error?: string }[];
    };
    if (!pad.items?.length) return [];
    const turns = [...pad.items]
      .reverse()
      .filter((r) => r.phase !== "draft")
      .map((r) => interrupt({ ...r, phase: r.phase as Turn["phase"] }));
    if (!turns.length) return [];
    return [
      {
        id: crypto.randomUUID(),
        sessionId: pad.sessionId,
        createdAt: turns[0].createdAt,
        updatedAt: turns[turns.length - 1].createdAt,
        turns,
      },
    ];
  } catch {
    return [];
  }
}

function load(): State {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) {
      const s = JSON.parse(raw) as State;
      // A turn interrupted by a reload never got its answer.
      s.conversations = s.conversations.map((c) => ({ ...c, turns: c.turns.map(interrupt) }));
      return { conversations: s.conversations, openId: s.openId ?? null, scope: s.scope ?? null };
    }
  } catch {
    // storage blocked or corrupt: start fresh
  }
  return { conversations: migrateLegacy(), openId: null, scope: null };
}

function reduce(s: State, a: Action): State {
  const patchTurn = (cid: string, tid: string, f: (t: Turn) => Turn): State => ({
    ...s,
    conversations: s.conversations.map((c) =>
      c.id === cid ? { ...c, turns: c.turns.map((t) => (t.id === tid ? f(t) : t)) } : c,
    ),
  });
  switch (a.type) {
    case "open":
      return { ...s, openId: a.id };
    case "ask": {
      const existing = s.conversations.find((c) => c.id === a.conversationId);
      const conv: Conversation = existing
        ? { ...existing, updatedAt: a.turn.createdAt, turns: [...existing.turns, a.turn] }
        : { id: a.conversationId, sessionId: a.sessionId, createdAt: a.turn.createdAt, updatedAt: a.turn.createdAt, turns: [a.turn] };
      return {
        ...s,
        openId: conv.id,
        conversations: [conv, ...s.conversations.filter((c) => c.id !== conv.id)],
      };
    }
    case "node":
      return patchTurn(a.conversationId, a.turnId, (t) => ({ ...t, nodes: [...t.nodes, a.ev] }));
    case "done":
      return patchTurn(a.conversationId, a.turnId, (t) => ({ ...t, phase: "done", result: a.result }));
    case "fail":
      return patchTurn(a.conversationId, a.turnId, (t) => ({ ...t, phase: "error", error: a.error }));
    case "remove":
      return {
        ...s,
        conversations: s.conversations.filter((c) => c.id !== a.id),
        openId: s.openId === a.id ? null : s.openId,
      };
    case "clear":
      return { ...s, conversations: [], openId: null };
    case "scope":
      return { ...s, scope: a.scope };
  }
}

const HAS_STORE = /\bS\d{2}\b/i;

/** The question as sent: a store scope is added only when the question names no store. */
export function scoped(question: string, scope: string | null, stores: string[] = []): string {
  const q = question.trim();
  const tokens: string[] = q.toUpperCase().match(/[A-Z0-9_-]+/g) ?? [];
  if (!scope || HAS_STORE.test(q) || stores.some((store) => tokens.includes(store.toUpperCase()))) return q;
  return `${q.replace(/[?.!]+$/, "")} at ${storeForQuestion(scope)}${/[?.!]$/.test(q) ? q.slice(-1) : ""}`;
}

export function useChat(privateSession: boolean, stores: string[]) {
  const [state, dispatch] = useReducer(reduce, privateSession, (privateMode) =>
    privateMode ? { conversations: [], openId: null, scope: null } : load(),
  );
  const inflight = useRef<AbortController | null>(null);

  useEffect(() => {
    if (privateSession) return;
    try {
      localStorage.setItem(KEY, JSON.stringify(state));
    } catch {
      // storage full or blocked; history still works for this tab
    }
  }, [state, privateSession]);

  useEffect(() => () => inflight.current?.abort(), []);

  const current = state.conversations.find((c) => c.id === state.openId) ?? null;
  const scope = state.scope && stores.includes(state.scope) ? state.scope : null;
  const busy = state.conversations.some((c) => c.turns.some((t) => t.phase === "routing"));

  const send = useCallback(
    async (question: string, opts?: { exact?: boolean }) => {
      const q = opts?.exact ? question.trim() : scoped(question, scope, stores);
      if (!q || inflight.current) return;
      const conversationId = current?.id ?? crypto.randomUUID();
      const sessionId = current?.sessionId ?? newSession();
      const turn: Turn = { id: crypto.randomUUID(), question: q, createdAt: new Date().toISOString(), phase: "routing", nodes: [] };
      dispatch({ type: "ask", conversationId, sessionId, turn });
      const ctrl = new AbortController();
      inflight.current = ctrl;
      const ids = { conversationId, turnId: turn.id };
      try {
        const result = await streamChat(q, sessionId, (ev) => dispatch({ type: "node", ...ids, ev }), ctrl.signal);
        dispatch({ type: "done", ...ids, result });
      } catch (e) {
        const stopped = (e as Error).name === "AbortError";
        dispatch({ type: "fail", ...ids, error: stopped ? "Stopped before the answer arrived." : (e as Error).message });
      } finally {
        inflight.current = null;
      }
    },
    [current, scope, stores],
  );

  const stop = useCallback(() => inflight.current?.abort(), []);
  const open = useCallback((id: string | null) => dispatch({ type: "open", id }), []);
  const remove = useCallback((id: string) => dispatch({ type: "remove", id }), []);
  const clear = useCallback(() => {
    inflight.current?.abort();
    dispatch({ type: "clear" });
  }, []);
  const setScope = useCallback((scope: string | null) => dispatch({ type: "scope", scope }), []);

  return { conversations: state.conversations, current, scope, busy, send, stop, open, remove, clear, setScope };
}

/** A short title for a conversation: its first question. */
export function titleOf(c: Conversation): string {
  const q = c.turns[0]?.question ?? "New conversation";
  return q.length > 64 ? `${q.slice(0, 61).trimEnd()}...` : q;
}

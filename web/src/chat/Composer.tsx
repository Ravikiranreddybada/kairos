import { ArrowUp, ArrowUpRight, CaretDown, GearSix, MagnifyingGlass, Stop, Storefront } from "@phosphor-icons/react";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { scoped } from "./useChat";
import { Menu, scopeItems, type MenuItem } from "./parts";

interface Props {
  busy: boolean;
  scope: string | null;
  stores: string[];
  onScope: (s: string | null) => void;
  onSend: (q: string) => void;
  onStop: () => void;
  autoFocus?: boolean;
}

const PLACEHOLDER = "Ask about a store, SKU, forecast or reorder...";

function useDraft({ onSend, busy, scope, stores }: Props) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);
  const limit = 2000; // Matches the API message field. Count the final text including store scope.
  const tooLong = Array.from(scoped(text, scope, stores)).length > limit;
  const canSend = !!text.trim() && !busy && !tooLong;
  const submit = () => {
    if (!canSend) return;
    onSend(text);
    setText("");
  };
  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };
  // Grow with the text up to six lines, then scroll.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 6 * 22 + 4)}px`;
  }, [text]);
  return { text, setText, ref, submit, onKeyDown, canSend, tooLong, limit };
}

/** Empty-state composer: dark round settings button, then a long white pill with Send inside. */
export function HaloComposer({ busy, stores, scope, onScope, onSend, onStop, autoFocus, settings }: Props & { settings: MenuItem[] }) {
  const d = useDraft({ busy, stores, scope, onScope, onSend, onStop });
  const hint = useId();
  useEffect(() => {
    if (autoFocus) d.ref.current?.focus();
  }, [autoFocus]);

  return (
    <form
      className="flex flex-wrap items-center gap-2 sm:gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        d.submit();
      }}
    >
      <Menu
        label="Copilot settings"
        title="Conversation"
        side="top"
        items={settings}
        trigger={(p) => (
          <button
            type="button"
            {...p}
            aria-label="Copilot settings"
            className="chat-tile chat-press grid h-11 w-11 sm:h-[50px] sm:w-[50px] shrink-0 place-items-center rounded-full hover:brightness-110"
          >
            <GearSix size={22} aria-hidden />
          </button>
        )}
      />
      <div className="chat-pill flex min-h-[52px] min-w-0 flex-1 items-center gap-2 rounded-full py-[5px] pr-[5px] pl-[5px]">
        <Menu
          label="Store scope"
          title="Ask about"
          side="top"
          items={scopeItems(stores, scope, onScope)}
          trigger={(p) => (
            <button
              type="button"
              {...p}
              aria-label={`Store scope: ${scope ?? "all stores"}`}
              className="chat-press relative grid h-[42px] min-w-[42px] shrink-0 place-items-center rounded-full bg-[var(--chat-bubble)] px-2.5 text-text-2 hover:text-text"
            >
              <span className="flex items-center gap-1.5">
                <Storefront size={18} aria-hidden />
                {scope && <span className="text-[13px] font-semibold tabular-nums text-text">{scope}</span>}
              </span>
            </button>
          )}
        />
        <label className="sr-only" htmlFor={`${hint}-q`}>
          Ask Kairos
        </label>
        <textarea
          id={`${hint}-q`}
          ref={d.ref}
          rows={1}
          value={d.text}
          onChange={(e) => d.setText(e.target.value)}
          onKeyDown={d.onKeyDown}
          placeholder={PLACEHOLDER}
          aria-describedby={d.tooLong ? `${hint} ${hint}-limit` : hint}
          aria-invalid={d.tooLong || undefined}
          className="min-w-0 flex-1 resize-none bg-transparent py-[9px] text-[15px] leading-[22px] text-text placeholder:text-text-3"
        />
        <span id={hint} className="sr-only">
          Enter sends, Shift+Enter adds a line.
        </span>
        {busy ? (
          <button
            type="button"
            onClick={onStop}
            className="chat-press inline-flex h-[42px] shrink-0 items-center gap-1.5 rounded-full bg-text px-4 text-[14.5px] font-semibold text-card hover:opacity-90"
          >
            Stop
            <Stop size={13} weight="fill" aria-hidden />
          </button>
        ) : (
          <button
            type="submit"
            disabled={!d.canSend}
            className="chat-press inline-flex h-[42px] shrink-0 items-center gap-1.5 rounded-full bg-blue-action px-[13px] sm:px-4 text-[14.5px] font-semibold text-white
              shadow-[inset_0_1px_0_rgb(255_255_255/0.2),0_1px_2px_rgb(27_111_196/0.3)] hover:bg-blue-action-hover disabled:cursor-default disabled:hover:bg-blue-action"
          >
            <span className="max-sm:sr-only">Send</span>
            <ArrowUpRight size={15} weight="bold" aria-hidden />
          </button>
        )}
      </div>
      {d.tooLong && <p id={`${hint}-limit`} role="status" className="w-full text-sm text-red">
        Shorten your question to {d.limit.toLocaleString()} characters, including any store added by the scope selector.
      </p>}
    </form>
  );
}

/** Conversation composer: a "Find in" scope pill above an input with a round send arrow. */
export function ThreadComposer({ busy, stores, scope, onScope, onSend, onStop, autoFocus }: Props) {
  const d = useDraft({ busy, stores, scope, onScope, onSend, onStop });
  const hint = useId();
  useEffect(() => {
    if (autoFocus) d.ref.current?.focus();
  }, [autoFocus]);

  return (
    <form
      className="grid gap-2.5"
      onSubmit={(e) => {
        e.preventDefault();
        d.submit();
      }}
    >
      <div className="flex items-center gap-2">
        <Menu
          label="Store scope"
          title="Find in"
          side="top"
          items={scopeItems(stores, scope, onScope)}
          trigger={(p) => (
            <button
              type="button"
              {...p}
              className="chat-press inline-flex h-8 items-center gap-1.5 rounded-full bg-card pr-2.5 pl-3 text-[13px] font-medium text-text shadow-[inset_0_0_0_1px_var(--line-2)] hover:bg-card-2"
            >
              <MagnifyingGlass size={14} aria-hidden className="text-text-2" />
              Find in
              <span className="text-text-3">{scope ? `Store ${scope}` : "All stores"}</span>
              <CaretDown size={11} weight="bold" aria-hidden className="text-text-3" />
            </button>
          )}
        />
      </div>
      <div className="chat-input flex items-end gap-2 rounded-[16px] bg-card py-[7px] pr-[7px] pl-4">
        <label className="sr-only" htmlFor={`${hint}-q`}>
          Ask a follow-up
        </label>
        <textarea
          id={`${hint}-q`}
          ref={d.ref}
          rows={1}
          value={d.text}
          onChange={(e) => d.setText(e.target.value)}
          onKeyDown={d.onKeyDown}
          placeholder="Ask a follow-up..."
          aria-describedby={d.tooLong ? `${hint} ${hint}-limit` : hint}
          aria-invalid={d.tooLong || undefined}
          className="min-w-0 flex-1 resize-none bg-transparent py-[5px] text-[15px] leading-[22px] text-text placeholder:text-text-3"
        />
        <span id={hint} className="sr-only">
          Enter sends, Shift+Enter adds a line.
        </span>
        {busy ? (
          <button
            type="button"
            onClick={onStop}
            aria-label="Stop answering"
            className="chat-press grid h-8 w-8 shrink-0 place-items-center rounded-full bg-text text-card hover:opacity-90"
          >
            <Stop size={12} weight="fill" aria-hidden />
          </button>
        ) : (
          <button
            type="submit"
            disabled={!d.canSend}
            aria-label="Send"
            className="chat-press grid h-8 w-8 shrink-0 place-items-center rounded-full bg-blue-action text-white hover:bg-blue-action-hover disabled:bg-line-2"
          >
            <ArrowUp size={16} weight="bold" aria-hidden />
          </button>
        )}
      </div>
      {d.tooLong && <p id={`${hint}-limit`} role="status" className="w-full text-sm text-red">
        Shorten your question to {d.limit.toLocaleString()} characters, including any store added by the scope selector.
      </p>}
    </form>
  );
}

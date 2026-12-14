import { useCallback, useEffect, useState } from "react";

export interface Load<T> {
  data?: T;
  error?: string;
  loading: boolean;
  reload: () => void;
}

function sameDeps(a: unknown[], b: unknown[]) {
  return a.length === b.length && a.every((value, index) => Object.is(value, b[index]));
}

/** Keep data during refreshes of the same resource. Drop it immediately when its scope changes. */
export function useLoad<T>(fn: (signal: AbortSignal) => Promise<T>, deps: unknown[], enabled = true): Load<T> {
  const [state, setState] = useState<{ deps: unknown[]; data?: T; error?: string; loading: boolean }>({ deps, loading: true });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!enabled) return;
    const ctrl = new AbortController();
    setState((s) => ({ deps, data: sameDeps(s.deps, deps) ? s.data : undefined, loading: true }));
    fn(ctrl.signal)
      .then((data) => { if (!ctrl.signal.aborted) setState({ deps, data, loading: false }); })
      .catch((e: Error) => {
        if (!ctrl.signal.aborted && e.name !== "AbortError") setState({ deps, error: e.message, loading: false });
      });
    return () => ctrl.abort();
  }, [...deps, enabled, tick]); // Resource callers enumerate their own request dependencies.

  if (!enabled) return { loading: false, reload };
  if (!sameDeps(state.deps, deps)) return { loading: true, reload };
  return { ...state, reload };
}

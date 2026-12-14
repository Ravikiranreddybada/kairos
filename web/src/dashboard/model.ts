import { fetchModel } from "../api";

// GET /v1/model returns more than the copilot's ModelCard type declares; the overview reads these fields.
export interface ChampionModel {
  run_id: string;
  currency?: string;
  spec?: { regular?: string; intermittent?: string; horizon_days?: number; alpha?: number };
  metrics?: { wape?: number; bias?: number; mase?: number; coverage_empirical?: number; interval_width?: number };
  gates?: { name: string; passed: boolean; detail: string }[];
  data?: { rows?: number; start?: string; end?: string };
  demand_patterns?: { store_id: string; sku_id: string; pattern: string }[];
}

const MODEL_NAMES: Record<string, string> = { lightgbm: "LightGBM", ets: "ETS", croston: "Croston", tsb: "TSB", chronos: "Chronos" };
export const modelName = (raw?: string) => (raw ? (MODEL_NAMES[raw.toLowerCase()] ?? raw) : "Model");

export const fetchChampion = (signal?: AbortSignal) => fetchModel(signal) as Promise<ChampionModel>;

/** Stores the champion was trained on, sorted. */
export function storesOf(model?: ChampionModel): string[] {
  const set = new Set((model?.demand_patterns ?? []).map((p) => p.store_id));
  return [...set].sort();
}

/** run ids look like 20261128T065203573013Z */
export function runDate(runId: string): Date | null {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})/.exec(runId);
  if (!m) return null;
  const [, y, mo, d, h, mi, s] = m;
  return new Date(Date.UTC(+y, +mo - 1, +d, +h, +mi, +s));
}

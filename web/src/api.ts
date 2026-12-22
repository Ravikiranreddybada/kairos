import { accountSignedIn, accountSignOut, accountToken } from "./auth";
import type { ChatResult, Explain, Health, ModelCard, Network, NodeEvent, Policy, Stress, ToolCall, WhatIf } from "./types";

// The browser talks to /v1 on its own origin with a caller credential.

export interface Session {
  subject: string;
  tenant: string;
  scopes: string[];
  workspace?: { name: string | null } | null;
  demo?: boolean;
  sample_available?: boolean;
  account?: { signup?: string; reset?: string; manage?: string };
}

// Set only while signed in: a pasted key, or a short-lived account token that is renewed on demand.
let authorization: (() => Promise<string>) | undefined;
let usingAccount = false;
let viewingDemo = false;

async function withSession(init?: RequestInit): Promise<RequestInit> {
  const headers = new Headers(init?.headers);
  if (authorization && !headers.has("Authorization")) {
    if (viewingDemo) headers.set("X-Kairos-Workspace", "demo");
    headers.set("Authorization", await authorization());
  }
  return { ...init, headers };
}

async function readSession(credential: string, demo = false) {
  const init: RequestInit = { headers: demo ? { Authorization: credential, "X-Kairos-Workspace": "demo" } : { Authorization: credential }, cache: "no-store" };
  try {
    return await getJson<Session>("/v1/session", init);
  } catch (error) {
    // Render may finish waking after the first gateway timeout. Session reads are safe to retry.
    if (!(error instanceof ApiError) || ![502, 503, 504].includes(error.status)) throw error;
    return getJson<Session>("/v1/session", init);
  }
}

export async function switchSample(demo: boolean, signal?: AbortSignal): Promise<Session> {
  const current = authorization;
  if (!current) throw new Error("Sign in to access the sample workspace.");
  const session = await readSession(await current(), demo);
  if (current !== authorization || signal?.aborted) throw new Error("Workspace selection was interrupted.");
  viewingDemo = demo;
  return session;
}

export async function createWorkspace(name: string, key: string): Promise<Session> {
  await getJson<{ name: string }>("/v1/workspace", {
    ...post({ name }),
    headers: { "content-type": "application/json", "Idempotency-Key": key },
  });
  return getJson<Session>("/v1/session", { cache: "no-store" });
}

export async function signIn(secret: string, oidc: boolean): Promise<Session> {
  const credential = `${oidc ? "Bearer" : "KairosKey"} ${secret.trim()}`;
  const session = await readSession(credential);
  viewingDemo = false;
  authorization = async () => credential;
  usingAccount = false;
  return session;
}

/** Use the Neon Auth account signed in on this browser, if any. Read-only accounts are allowed. */
export async function signInFromAccount(): Promise<Session | undefined> {
  if (!(await accountSignedIn())) return undefined;
  let token = "";
  let renewAt = 0;
  const bearer = async () => {
    if (Date.now() >= renewAt) {
      token = await accountToken();
      renewAt = Date.now() + 10 * 60_000; // tokens live 15 minutes
    }
    return `Bearer ${token}`;
  };
  const session = await readSession(await bearer());
  viewingDemo = false;
  authorization = bearer;
  usingAccount = true;
  return session;
}

export async function signOut() {
  if (usingAccount) await accountSignOut();
  viewingDemo = false;
  authorization = undefined;
  usingAccount = false;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function readError(res: Response): Promise<ApiError> {
  const gateway = res.status >= 502 && res.status <= 504;
  let detail = gateway ? "Kairos is temporarily unreachable. Try again in a moment." : res.statusText || "request failed";
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") detail = body.detail;
  } catch {
    // body was not JSON; keep the status text
  }
  if (res.status === 429) {
    const retry = res.headers.get("Retry-After");
    detail = `Rate limit reached. Try again in ${retry ?? "a few"} ${retry === "1" ? "second" : "seconds"}.`;
  }
  if (res.status === 401) detail = "The API rejected these credentials. Sign in again or check the workspace key.";
  return new ApiError(detail, res.status);
}

function expireSession(current: typeof authorization, status: number) {
  if (status !== 401 || !current || current !== authorization) return;
  viewingDemo = false;
  authorization = undefined;
  usingAccount = false;
  window.dispatchEvent(new Event("kairos:session-expired"));
}

async function getJson<T>(path: string, init?: RequestInit, signal?: AbortSignal): Promise<T> {
  const current = new Headers(init?.headers).has("Authorization") ? undefined : authorization;
  let res: Response;
  try {
    res = await fetch(path, { ...(await withSession(init)), signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("Kairos is temporarily unreachable. Check your connection and try again.", 0);
  }
  if (!res.ok) {
    expireSession(current, res.status);
    throw await readError(res);
  }
  return (await res.json()) as T;
}

const post = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify(body),
});

export const fetchModel = (signal?: AbortSignal) => getJson<ModelCard>("/v1/model", undefined, signal);

/** Stream one copilot turn. Calls onNode for each graph step, resolves with the final result. */
export async function streamChat(
  message: string,
  sessionId: string,
  onNode: (ev: NodeEvent) => void,
  signal?: AbortSignal,
): Promise<ChatResult> {
  const current = authorization;
  let res: Response;
  try {
    res = await fetch("/v1/agent/chat/stream", { ...(await withSession(post({ message, session_id: sessionId }))), signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("Kairos is temporarily unreachable. Check your connection and try again.", 0);
  }
  if (!res.ok || !res.body) {
    expireSession(current, res.status);
    throw await readError(res);
  }

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let result: ChatResult | undefined;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const data = frame
        .split("\n")
        .filter((l) => l.startsWith("data:"))
        .map((l) => l.slice(5).trimStart())
        .join("\n");
      if (!data) continue;
      const ev = JSON.parse(data);
      if (ev.event === "node") onNode(ev as NodeEvent);
      else if (ev.event === "result") {
        const { event: _event, ...rest } = ev;
        result = rest as ChatResult;
      }
    }
  }
  if (!result) throw new ApiError("The stream ended before the answer arrived.", 0);
  return result;
}

// ------------------------------------------------------------ evidence
// Each read-only tool has a REST twin. The evidence copy re-reads it with the same inputs.

type In = Record<string, unknown>;
const str = (v: unknown) => (v == null ? undefined : String(v));
function qs(params: Record<string, unknown>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}

export interface EvidenceSource {
  endpoint: string;
  load: (signal?: AbortSignal) => Promise<unknown>;
}

export function evidenceFor(call: ToolCall): EvidenceSource | null {
  const a: In = call.input ?? {};
  const store = str(a.store_id);
  const sku = str(a.sku_id);
  switch (call.name) {
    case "get_forecast": {
      const path = `/v1/forecast/${store}/${sku}${qs({ horizon_days: a.horizon_days })}`;
      return { endpoint: `GET ${path}`, load: (s) => getJson(path, undefined, s) };
    }
    case "explain_forecast": {
      const path = `/v1/forecast/${store}/${sku}/explain${qs({ horizon_days: a.horizon_days })}`;
      return { endpoint: `GET ${path}`, load: (s) => getJson(path, undefined, s) };
    }
    case "sales_totals": {
      const path = `/v1/sales/totals${qs(a)}`;
      return { endpoint: `GET ${path}`, load: (signal) => getJson(path, undefined, signal) };
    }
    case "inventory_status": {
      const path = `/v1/inventory/status/${encodeURIComponent(store ?? "")}/${encodeURIComponent(sku ?? "")}${qs({ include_cover: a.include_cover })}`;
      return { endpoint: `GET ${path}`, load: (signal) => getJson(path, undefined, signal) };
    }
    case "inventory_policy": {
      const body = { store_id: store, sku_id: sku, service_level: a.service_level ?? undefined,
        lead_time_override_days: a.lead_time_override_days ?? undefined };
      return { endpoint: "POST /v1/inventory/policy", load: (s) => getJson("/v1/inventory/policy", post(body), s) };
    }
    case "reorder_worklist": {
      const path = `/v1/inventory/worklist/${store}${qs({ service_level: a.service_level, top_k: a.top_k })}`;
      return { endpoint: `GET ${path}`, load: (s) => getJson(path, undefined, s) };
    }
    case "simulate_supply_risk": {
      const body = { store_id: store, sku_id: sku, service_level: a.service_level ?? undefined,
        lead_time_delay_days: a.lead_time_delay_days ?? 0, demand_shock_pct: a.demand_shock_pct ?? 0 };
      return { endpoint: "POST /v1/inventory/stress-test",
        load: (s) => getJson("/v1/inventory/stress-test", post(body), s) };
    }
    case "network_pooling": {
      const path = `/v1/inventory/network/${sku}${qs({ service_level: a.service_level, dc_to_store_days: a.dc_to_store_days })}`;
      return { endpoint: `GET ${path}`, load: (s) => getJson(path, undefined, s) };
    }
    case "what_if_promo": {
      const body = { store_id: store, sku_id: sku, start_date: a.start_date ?? undefined, days: a.days ?? 7 };
      return { endpoint: "POST /v1/whatif/promo", load: (s) => getJson("/v1/whatif/promo", post(body), s) };
    }
    case "model_health": {
      const path = `/v1/model/health${qs({ top_k: a.top_k })}`;
      return { endpoint: `GET ${path}`, load: (s) => getJson(path, undefined, s) };
    }
    case "detect_anomalies": {
      const path = `/v1/anomalies${qs({ store_id: store, sku_id: sku, limit: a.top_k ?? 5 })}`;
      return { endpoint: `GET ${path}`, load: (s) => getJson(path, undefined, s) };
    }
    case "decision_history": {
      const path = `/v1/decisions/proposals${qs({ store_id: store, sku_id: sku, status: a.status, limit: a.limit })}`;
      return { endpoint: `GET ${path}`, load: (s) => getJson(path, undefined, s) };
    }
    default:
      return null; // run_sql, search_docs, browse_docs: shown from their inputs and the answer's citations
  }
}

// ------------------------------------------------------------ dashboard
// Read-only GETs behind the Overview page. Shapes mirror the FastAPI responses.

export interface WorklistItem {
  sku_id: string;
  category: string;
  stockout_probability: number;
  should_order: boolean;
  order_qty: number;
  inventory_position: number;
  reorder_point: number;
  days_of_cover: number | null;
  service_level: number;
  abc_xyz: string;
  order_value: number;
}

export interface Worklist {
  store_id: string;
  skus_checked: number;
  to_order: number;
  budget_used: number | null;
  total_to_order: number;
  total_at_risk: number;
  mean_days_of_cover: number | null;
  matched: number;
  categories: string[];
  items: WorklistItem[];
}

export interface Forecast {
  store_id: string;
  sku_id: string;
  horizon_days: number;
  total_units: number;
  interval: string;
  model: string;
  daily: { date: string; yhat: number; lo: number; hi: number }[];
}

export interface Anomaly {
  date: string;
  store_id: string;
  sku_id: string;
  units_sold: number;
  baseline: number;
  score: number;
  kind: string;
  explained_by: string;
  explanation: string;
}

export interface ModelHealth {
  status: string;
  series_checked: number;
  series_drifting: number;
  champion_age_days: number;
  backtest_wape: number;
  backtest_coverage: number;
}

export interface Proposal {
  id: string;
  store_id: string;
  sku_id: string;
  status: "pending" | "approved" | "rejected" | string;
  created_at: number; // epoch seconds
  recommended_qty: number | null;
  final_qty?: number | null;
  decided_at?: number | null;
  proposed_by?: string | null;
  decided_by?: string | null;
  reason?: string | null;
  run_id?: string | null;
  actual_demand?: number | null;
  ordered_at?: number | null;
  received_at?: number | null;
  outcome_window_days?: number | null;
}

export const fetchWorklist = (store: string, signal?: AbortSignal, serviceLevel?: number, filters?: { offset: number; view: string; category?: string }) =>
  getJson<Worklist>(
    `/v1/inventory/worklist/${encodeURIComponent(store)}${qs({ top_k: 50, service_level: serviceLevel, ...filters })}`,
    undefined,
    signal,
  );

export const fetchForecast = (store: string, sku: string, horizon: number, signal?: AbortSignal) =>
  getJson<Forecast>(
    `/v1/forecast/${encodeURIComponent(store)}/${encodeURIComponent(sku)}${qs({ horizon_days: horizon })}`,
    undefined,
    signal,
  );

export const fetchStoreForecasts = (store: string, skus: string[], signal?: AbortSignal) =>
  getJson<Forecast[]>(`/v1/forecasts/${encodeURIComponent(store)}?${new URLSearchParams(skus.map((sku) => ["sku_id", sku]))}`, undefined, signal);

export const fetchAnomalies = (store: string, limit: number, signal?: AbortSignal) =>
  getJson<{ count: number; anomalies: Anomaly[] }>(`/v1/anomalies${qs({ store_id: store, limit })}`, undefined, signal);

export const fetchModelHealth = (signal?: AbortSignal, topK = 5) =>
  getJson<ModelHealth & Partial<Health>>(`/v1/model/health${qs({ top_k: topK })}`, undefined, signal);

export const fetchProposals = (store: string | undefined, limit: number, signal?: AbortSignal, extra?: { sku?: string; status?: string }) =>
  getJson<{ count: number; items: Proposal[] }>(
    `/v1/decisions/proposals${qs({ store_id: store, sku_id: extra?.sku, status: extra?.status, limit })}`,
    undefined,
    signal,
  );

// ------------------------------------------------------------ detail pages

export interface SalesDay {
  date: string;
  units_sold: number;
  price: number;
  on_promo: boolean;
  stockout: boolean;
}
export interface Sales {
  store_id: string;
  sku_id: string;
  days: number;
  daily: SalesDay[];
}

export interface CatalogSku {
  sku_id: string;
  category: string;
  supplier_id: string;
  supplier: string | null;
  base_price: number;
  unit_cost: number;
  is_intermittent: boolean;
  lead_time_mean_days: number | null;
  lead_time_std_days: number | null;
  moq_units: number | null;
  on_time_rate: number | null;
}
export interface Catalog {
  skus: CatalogSku[];
  stores: { store_id: string; region: string; size_factor: number }[];
}

export interface Lesson {
  store_id: string;
  sku_id: string;
  decisions: number;
  overrides: number;
  mean_override_pct: number;
  override_direction: string | null;
  outcomes: number;
  override_value_add_pct: number | null;
  confidence: string;
  observation: string;
}

export interface AuditCheck {
  ok: boolean;
  entries: number;
  head?: string;
  broken_at_seq?: number;
}

export const fetchSales = (store: string, sku: string, days: number, signal?: AbortSignal) =>
  getJson<Sales>(`/v1/sales/${encodeURIComponent(store)}/${encodeURIComponent(sku)}${qs({ days })}`, undefined, signal);

export const fetchCatalog = (signal?: AbortSignal) => getJson<Catalog>("/v1/catalog", undefined, signal);

export const fetchExplain = (store: string, sku: string, signal?: AbortSignal) =>
  getJson<Explain>(`/v1/forecast/${encodeURIComponent(store)}/${encodeURIComponent(sku)}/explain`, undefined, signal);

export const fetchPolicy = (store: string, sku: string, serviceLevel: number | undefined, signal?: AbortSignal) =>
  getJson<Policy>("/v1/inventory/policy", post({ store_id: store, sku_id: sku, service_level: serviceLevel }), signal);

export const fetchStress = (
  store: string,
  sku: string,
  scenario: { lead_time_delay_days: number; demand_shock_pct: number },
  signal?: AbortSignal,
) => getJson<Stress>("/v1/inventory/stress-test", post({ store_id: store, sku_id: sku, ...scenario }), signal);

export const fetchWhatIf = (store: string, sku: string, days: number, signal?: AbortSignal) =>
  getJson<WhatIf>("/v1/whatif/promo", post({ store_id: store, sku_id: sku, days }), signal);

export const fetchNetwork = (sku: string, signal?: AbortSignal, serviceLevel?: number) =>
  getJson<Network & { lead_time_days?: number }>(`/v1/inventory/network/${encodeURIComponent(sku)}${qs({ service_level: serviceLevel })}`, undefined, signal);

export const fetchSkuAnomalies = (store: string, sku: string, signal?: AbortSignal) =>
  getJson<{ count: number; anomalies: Anomaly[] }>(`/v1/anomalies${qs({ store_id: store, sku_id: sku, limit: 20 })}`, undefined, signal);

export const fetchLessons = (signal?: AbortSignal) => getJson<{ lessons: Lesson[] }>("/v1/decisions/lessons", undefined, signal);

export const fetchFva = (signal?: AbortSignal) => getJson<{ fva: Record<string, unknown>[] }>("/v1/decisions/fva", undefined, signal);

export const fetchAudit = (signal?: AbortSignal) => getJson<AuditCheck>("/v1/decisions/audit/verify", undefined, signal);

export const fetchAccuracy = (signal?: AbortSignal) => getJson<Record<string, unknown>[]>("/v1/forecast/accuracy", undefined, signal);

/** A planner proposes the recommended order; a different person approves it through the API. */
export function proposeOrder(store: string, sku: string): Promise<Proposal> {
  return getJson<Proposal>("/v1/decisions/proposals", {
    ...post({ store_id: store, sku_id: sku }),
    headers: { "content-type": "application/json", "Idempotency-Key": crypto.randomUUID() },
  });
}

export function decideOrder(
  id: string,
  action: "approve" | "reject" | "outcome" | "ordered" | "received",
  body: Record<string, string | number>,
  key: string,
): Promise<Proposal> {
  return getJson<Proposal>(`/v1/decisions/proposals/${encodeURIComponent(id)}/${action}`, {
    ...post(body),
    headers: { "content-type": "application/json", "Idempotency-Key": key },
  });
}

export interface UploadReport {
  files: { source: string; status: string; rows_loaded: number; rows_quarantined: number; reasons: Record<string, number>; detail: string }[];
  quality: DataQuality;
}

export interface DataQuality {
  ready_to_train: boolean;
  train_blockers?: string[];
  quarantine_rows?: number;
  coverage: { rows: number; stores: number; skus: number };
}

interface TrainingJob {
  id: string;
  status: string;
  error?: string;
}

export interface WorkspaceStatus {
  forecast_ready: boolean;
  quality: DataQuality;
  job: TrainingJob | null;
  templates?: Record<string, string[]>;
}

export const fetchWorkspaceStatus = (signal?: AbortSignal) =>
  getJson<WorkspaceStatus>("/v1/workspace/status", { cache: "no-store" }, signal);

export function uploadCsv(body: string, key: string) {
  return getJson<UploadReport>("/v1/admin/ingest/csv", {
    method: "POST",
    headers: { "content-type": "application/json", "Idempotency-Key": key },
    body,
  });
}

export function startTraining(key: string) {
  return getJson<{ job_id?: string; detail: string }>("/v1/admin/train", {
    method: "POST",
    headers: { "Idempotency-Key": key },
  });
}

export type PlanningSettings = Record<"lead_time_days" | "minimum_order" | "pack_size" | "capacity_units" | "service_level" | "expiring_units", number | null> & { expiry_date: string | null };
const planningSettingsPath = (store: string, sku: string) =>
  `/v1/inventory/settings/${encodeURIComponent(store)}/${encodeURIComponent(sku)}`;

export const fetchPlanningSettings = (store: string, sku: string, signal?: AbortSignal) =>
  getJson<PlanningSettings>(planningSettingsPath(store, sku), undefined, signal);

export function savePlanningSettings(store: string, sku: string, settings: PlanningSettings) {
  return getJson<PlanningSettings>(planningSettingsPath(store, sku), {
    ...post(settings),
    method: "PUT",
    headers: { "content-type": "application/json", "Idempotency-Key": crypto.randomUUID() },
  });
}

export interface CostComparison {
  expected_cost_difference: number;
  horizon_days: number;
  paths: number;
  currency: string;
  baseline_rule: string;
  baseline: { total: number; fill_rate: number };
  kairos: { total: number; fill_rate: number };
}

export const fetchCostComparison = (store: string, sku: string, signal?: AbortSignal) =>
  getJson<CostComparison>(`/v1/inventory/cost-comparison/${encodeURIComponent(store)}/${encodeURIComponent(sku)}`, undefined, signal);

export const fetchTrainingJob = (id: string, signal?: AbortSignal) =>
  getJson<TrainingJob>(`/v1/admin/jobs/${encodeURIComponent(id)}`, undefined, signal);

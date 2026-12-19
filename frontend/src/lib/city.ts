import { API_BASE, ApiError } from "./api";
import { authHeaders, onUnauthorized } from "./auth";

export const REFRESH_MS = 10_000;          // dashboard refresh interval (wall clock); the backend reports the same value
export const STALE_AFTER_MS = 2.5 * REFRESH_MS;

export async function call<T>(path: string, init?: RequestInit, signal?: AbortSignal, timeoutMs = 8000): Promise<T> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  signal?.addEventListener("abort", () => ctl.abort());
  try {
    const r = await fetch(API_BASE + path, { ...init, signal: ctl.signal, headers: { "content-type": "application/json", ...authHeaders() } });
    const body = await r.json().catch(() => null);
    if (r.status === 401) onUnauthorized();
    if (!r.ok) throw new ApiError(r.status, body?.error?.code ?? "http_error", body?.error?.message ?? `HTTP ${r.status}`);
    return body as T;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if ((e as Error).name === "AbortError") throw new ApiError(0, "timeout", `Request to ${path} timed out or was cancelled`);
    throw new ApiError(0, "network", `Backend unreachable at ${API_BASE}`);
  } finally {
    clearTimeout(timer);
  }
}

export type Units = { pressure: "m"; flow: "L/s" };
export type CNode = { id: string; kind: "junction" | "reservoir" | "tank"; zone: string; x: number; y: number; elevation_m: number;
  base_demand_cmh: number | null; pressure_sensor: string | null };
export type CLink = { id: string; kind: "pipe" | "pump"; role: string; zone: string; from: string; to: string; length_m: number | null;
  diameter_mm: number | null; flow_sensor: string | null };
export type CNetwork = { model_id: string; contract_version: string; summary: { counts: Record<string, number>; zones: Record<string, number>;
  independent_loops: number }; units: Units; nodes: CNode[]; links: CLink[] };
export type CSensor = { id: string; type: "pressure" | "flow"; node: string | null; link: string | null; role: string | null; zone: string;
  x: number; y: number; unit: "m" | "L/s" };
export type Reading = CSensor & { value: number | null; expected: number | null; status: "ok" | "no_data" | "stale";
  last_updated_sim_s: number; last_updated_utc: string };
export type Frame = {
  session_id: string; scenario_id: string; tick: number; cursor: number; finished: boolean; simulated_time_s: number;
  simulated_label: string; server_time_utc: string; refresh_interval_s: number; sample_interval_s: number; steps_per_tick: number;
  sensors: Reading[];
  series: { since: number; time_s: number[]; pressure: Record<string, (number | null)[]>; flow: Record<string, (number | null)[]>;
    expected_pressure: Record<string, number[]>; expected_flow: Record<string, number[]> };
  summary: { pressure_status: string; pressure_min_m: number | null; pressure_mean_m: number | null; flow_status: string;
    supply_total_L_s: number | null; active_sensors: number; total_sensors: number; active_alerts: number };
  alert: { active: boolean; statistic: number; threshold: number; first_alert_time_s: number | null };
  diagnosis_available: boolean; diagnosis_available_from_sample: number;
};
export type Evidence = { kind: string; text: string; source: string; sensor?: string; value?: number; unit?: string };
export type CDiagnosis = {
  status: string; family: string; subtype: string; scenario_id: string;
  confidence: { percent: number; method: string; family_probabilities: Record<string, number> };
  uncertainty: { state: string; reasons: string[]; sensor_coverage: number; experts_agree: boolean };
  location: null | { kind: string; candidates: { id: string; score: number }[]; top_probability?: number; neighbouring_candidates_within_2_hops?: string[] };
  alternatives: { family: string; probability: number }[];
  models: { id: string; family: string; family_confidence: number; subtype: string; provenance: { status: string; version?: string } | null }[];
  evidence: Evidence[]; diagnosis_time: { sample: number; hours: number }; latency_ms: number;
  recommendation: { action: string; reason: string; next_step?: string; operator_confirmation_required: boolean };
};
export type Catalog = { families: Record<string, { event_class: string; locations: string[] }[]>; mismatch_levels: number[] };

export const city = {
  health: (s?: AbortSignal) => call<{ status: string; model_id: string; neural_model: string; network: Record<string, number> }>("/api/city/health", undefined, s),
  network: (s?: AbortSignal) => call<CNetwork>("/api/city/network", undefined, s),
  sensors: () => call<{ sensors: CSensor[] }>("/api/city/sensors"),
  catalog: () => call<Catalog>("/api/city/fault-catalog"),
  createScenario: (spec: Record<string, unknown>) => call<{ scenario_id: string }>("/api/city/scenarios", { method: "POST", body: JSON.stringify(spec) }, undefined, 30000),
  /** start_sample 96 (hour 24, default) .. 216 (hour 54: diagnosis is available from the first frame); the stream still advances every 10 s */
  startSession: (scenario_id: string, confirm_replace: boolean, start_sample?: number) =>
    call<{ session_id: string }>("/api/city/live/sessions", { method: "POST", body: JSON.stringify({ scenario_id, confirm_replace, ...(start_sample === undefined ? {} : { start_sample }) }) }),
  frame: (sid: string, since: number | undefined, s?: AbortSignal) =>
    call<Frame>(`/api/city/live/sessions/${sid}/frame${since === undefined ? "" : `?since=${since}`}`, undefined, s),
  diagnose: (sid: string) => call<CDiagnosis>(`/api/city/live/sessions/${sid}/diagnose`, { method: "POST", body: "{}" }, undefined, 60000),
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- the evaluation report is a generated, schema-free JSON document
  evaluation: (split: "test" | "val") => call<Record<string, any>>(`/api/city/evaluation?split=${split}`),
};

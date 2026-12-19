import { call } from "./city";

export type Alert = { id: string; scenario_id: string | null; data_source: string; family: string; subtype: string | null; location_kind: string | null;
  location_id: string | null; latest_location_id: string | null; severity: "high" | "medium" | "low"; action: string | null; confidence_pct: number | null;
  status: "NEW" | "ACKNOWLEDGED" | "RESOLVED"; occurrences: number; diagnosis_at: string; created_at: string; persist_latency_ms: number | null;
  last_seen_at: string; acknowledged_by: string | null; resolved_by: string | null; summary: string | null };
export type WO = { id: string; alert_id: string; status: string; priority: string; location_id: string | null; description: string; crew: string | null; crew_id: number | null;
  created_by: string; created_at: string; started_at: string | null; repair_completed_at: string | null; repair_notes: string | null; verified_by: string | null; closed_at: string | null;
  events?: { ts: string; actor: string; from_status: string | null; to_status: string; note: string | null }[] };
export type Stat = { definition: string; count: number; mean_hours: number | null; median_hours: number | null };
export type Report = { period: { start: string; end_exclusive: string; time_zone: string }; generated_at: string; total_faults: number; fault_categories: Record<string, number>;
  affected_elements: string[]; alerts_raised: number; work_orders_created: number; work_orders_repair_completed: number; work_orders_closed: number;
  repair_time: Stat; incident_resolution_time: Stat; outstanding_work_orders: { id: string }[] };
export type Crew = { id: number; name: string; active: boolean };
export type AuditEvent = { id: number; ts: string; request_id: string | null; actor: string | null; role: string | null; action: string; target: string | null; result: string };
export type User = { id: number; username: string; role: string; active: boolean; last_login_at: string | null };
const post = <T,>(p: string, b: unknown = {}) => call<T>(p, { method: "POST", body: JSON.stringify(b) });

export const ops = {
  login: (username: string, password: string) => call<{ access_token: string; user: { username: string; role: string } }>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: () => post<{ ok: boolean }>("/api/auth/logout"),
  me: () => call<{ authenticated: boolean; auth_enabled: boolean; username?: string; role?: "operator" | "engineer" | "admin"; permissions?: string[] }>("/api/auth/me"),
  alerts: (status?: string) => call<{ alerts: Alert[] }>(`/api/ops/alerts${status ? `?status=${status}` : ""}`),
  ack: (id: string) => post<Alert>(`/api/ops/alerts/${id}/acknowledge`),
  resolve: (id: string, note: string) => post<Alert>(`/api/ops/alerts/${id}/resolve`, { note }),
  createWo: (alertId: string, description?: string) => post<WO>(`/api/ops/alerts/${alertId}/work-orders`, description ? { description } : {}),
  workOrders: (status?: string) => call<{ work_orders: WO[] }>(`/api/ops/work-orders${status ? `?status=${status}` : ""}`),
  workOrder: (id: string) => call<WO>(`/api/ops/work-orders/${id}`),
  assign: (id: string, crew_id: number) => post<WO>(`/api/ops/work-orders/${id}/assign`, { crew_id }),
  start: (id: string) => post<WO>(`/api/ops/work-orders/${id}/start`),
  complete: (id: string, repair_notes: string) => post<WO>(`/api/ops/work-orders/${id}/complete`, { repair_notes }),
  verify: (id: string, passed: boolean, note: string) => post<WO>(`/api/ops/work-orders/${id}/verify`, { passed, note }),
  close: (id: string) => post<WO>(`/api/ops/work-orders/${id}/close`),
  cancel: (id: string, note: string) => post<WO>(`/api/ops/work-orders/${id}/cancel`, { note }),
  crews: () => call<{ crews: Crew[] }>("/api/ops/crews"),
  addCrew: (name: string) => post<Crew>("/api/ops/crews", { name }),
  history: (el: string) => call<{ element_id: string; incidents: number; diagnosis_events: number; alerts: Alert[]; work_orders: WO[]; repairs: { work_order_id: string; repair_seconds: number | null }[] }>(`/api/ops/history/${encodeURIComponent(el)}`),
  monthly: (year: number, month: number, tz = "UTC") => call<Report>(`/api/ops/reports/monthly?year=${year}&month=${month}&tz=${encodeURIComponent(tz)}`),
  users: () => call<{ users: User[] }>("/api/admin/users"),
  addUser: (username: string, password: string, role: string) => post<User>("/api/admin/users", { username, password, role }),
  setUserActive: (id: number, on: boolean) => post<{ ok: boolean }>(`/api/admin/users/${id}/${on ? "enable" : "disable"}`),
  audit: () => call<{ events: AuditEvent[] }>("/api/admin/audit?limit=100"),
};

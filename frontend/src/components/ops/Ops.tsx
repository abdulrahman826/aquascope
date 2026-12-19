"use client";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { ops, type Alert, type AuditEvent, type Crew, type User, type WO } from "@/lib/ops";
import { useSession } from "@/lib/useSession";
import { useI18n } from "@/lib/i18n";
import { Chip, Empty, ErrorBox, Panel } from "@/components/ui";

const when = (t?: string | null) => (t ? t.replace("T", " ").replace(/\.\d+Z$/, "Z") : "—");
const msg = (e: unknown) => (e instanceof ApiError ? e.message : String(e));
const SEV = { high: "bad", medium: "warn", low: "dim" } as const;
const Btn = ({ children, onClick, disabled }: { children: ReactNode; onClick: () => void; disabled?: boolean }) =>
  <button onClick={onClick} disabled={disabled} className="rounded border border-line px-2 py-1 text-xs text-accent hover:border-accent/60 disabled:opacity-40">{children}</button>;
const Th = ({ c }: { c: string[] }) => <thead><tr className="text-left text-[11px] uppercase tracking-wide text-dim">{c.map((x) => <th key={x} className="py-1 pr-3 font-normal">{x}</th>)}</tr></thead>;

function useLoad<T>(fn: () => Promise<T>, every = 10000) {
  const [d, setD] = useState<T | null>(null); const [err, setErr] = useState<string | null>(null);
  const load = useCallback(() => fn().then((x) => { setD(x); setErr(null); }).catch((e) => setErr(msg(e))), [fn]);
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { load(); const t = setInterval(load, every); return () => clearInterval(t); }, [load, every]);
  return { d, err, reload: load };
}

export function AlertsView() {
  const { t } = useI18n(); const { can } = useSession(); const [flt, setFlt] = useState(""); const [e, setE] = useState<string | null>(null);
  const fn = useCallback(() => ops.alerts(flt || undefined), [flt]); const { d, err, reload } = useLoad(fn);
  const act = async (f: () => Promise<unknown>) => { try { await f(); setE(null); reload(); } catch (x) { setE(msg(x)); } };
  return (
    <div className="space-y-3 p-3">
      <ErrorBox error={err ?? e} />
      <Panel title={t("ops.alerts.title")} right={<select aria-label={t("ops.alerts.filter")} value={flt} onChange={(x) => setFlt(x.target.value)} className="rounded border border-line bg-bg px-1 py-0.5 text-xs"><option value="">{t("ops.alerts.all")}</option>{["NEW", "ACKNOWLEDGED", "RESOLVED"].map((k) => <option key={k} value={k}>{t(`ops.alertStatus.${k}`)}</option>)}</select>}>
        <p className="mb-2 text-[11px] text-dim">{t("ops.alerts.intro")}</p>
        {!d ? <Empty>{t("common.loading")}</Empty> : d.alerts.length === 0 ? <Empty>{t("ops.alerts.empty")}</Empty> : (
          <div className="overflow-x-auto"><table className="w-full text-sm"><Th c={(["alert", "severity", "fault", "where", "conf", "seen", "status", "created"] as const).map((k) => t(`ops.alerts.c.${k}`)).concat([""])} />
            <tbody>{d.alerts.map((a: Alert) => (
              <tr key={a.id} className="border-t border-line align-top">
                <td className="py-1.5 pr-3 font-mono text-xs">{a.id}<div className="text-[10px] text-dim">{a.data_source}</div></td>
                <td className="pr-3"><Chip tone={SEV[a.severity]}>{t(`ops.sev.${a.severity}`)}</Chip></td>
                <td className="pr-3">{t(`diag.${a.family}`)}{a.subtype ? ` / ${a.subtype}` : ""}<div className="text-[10px] text-dim">{a.action ? t(`diag.${a.action.replace("-", "_")}`) : ""}</div></td>
                <td className="pr-3 font-mono">{a.location_id ?? "—"}{a.latest_location_id && a.latest_location_id !== a.location_id ? <div className="text-[10px] text-warn">{t("ops.alerts.now", { id: a.latest_location_id })}</div> : null}</td>
                <td className="pr-3 font-mono">{a.confidence_pct ?? "—"}%</td><td className="pr-3 font-mono">×{a.occurrences}</td>
                <td className="pr-3"><Chip tone={a.status === "NEW" ? "bad" : a.status === "ACKNOWLEDGED" ? "warn" : "ok"}>{t(`ops.alertStatus.${a.status}`)}</Chip></td>
                <td className="pr-3 text-xs">{when(a.created_at)}<div className="text-[10px] text-dim">{t("ops.alerts.persisted", { ms: a.persist_latency_ms ?? "—" })}</div></td>
                <td className="space-x-1 whitespace-nowrap">
                  {a.status === "NEW" && can("alert:acknowledge") && <Btn onClick={() => act(() => ops.ack(a.id))}>{t("ops.alerts.ack")}</Btn>}
                  {a.status !== "RESOLVED" && can("workorder:create") && <Btn onClick={() => act(() => ops.createWo(a.id))}>{t("ops.alerts.createWo")}</Btn>}
                  {a.status !== "RESOLVED" && can("alert:resolve") && <Btn onClick={() => { const n = window.prompt(t("ops.alerts.resolvePrompt")); if (n) act(() => ops.resolve(a.id, n)); }}>{t("ops.alerts.resolve")}</Btn>}
                </td></tr>))}</tbody></table></div>)}
      </Panel>
    </div>);
}

const NEXT: Record<string, string> = { OPEN: "ops.wo.assign", ASSIGNED: "ops.wo.start", IN_PROGRESS: "ops.wo.complete", REPAIR_COMPLETED: "ops.wo.verifyOk", VERIFIED: "ops.wo.close" };
export function WorkOrdersView() {
  const { t } = useI18n(); const { can } = useSession(); const [e, setE] = useState<string | null>(null); const [sel, setSel] = useState<string | null>(null);
  const fn = useCallback(() => ops.workOrders(), []); const { d, err, reload } = useLoad(fn);
  const cf = useCallback(() => ops.crews(), []); const crews = useLoad(cf, 30000);
  const df = useCallback(() => (sel ? ops.workOrder(sel) : Promise.resolve(null)), [sel]); const detail = useLoad(df);
  const [crewName, setCrewName] = useState("");
  const act = async (f: () => Promise<unknown>) => { try { await f(); setE(null); reload(); detail.reload(); crews.reload(); } catch (x) { setE(msg(x)); } };
  const step = (w: WO) => {
    if (w.status === "OPEN" && can("workorder:assign")) return <select aria-label={t("ops.wo.assign").replace("…", "")} defaultValue="" onChange={(x) => x.target.value && act(() => ops.assign(w.id, Number(x.target.value)))} className="rounded border border-line bg-bg px-1 py-0.5 text-xs"><option value="">{t("ops.wo.assign")}</option>{crews.d?.crews.map((c: Crew) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>;
    if (w.status === "ASSIGNED" && can("workorder:work")) return <Btn onClick={() => act(() => ops.start(w.id))}>{t("ops.wo.start")}</Btn>;
    if (w.status === "IN_PROGRESS" && can("workorder:work")) return <Btn onClick={() => { const n = window.prompt(t("ops.wo.completePrompt")); if (n) act(() => ops.complete(w.id, n)); }}>{t("ops.wo.complete")}</Btn>;
    if (w.status === "REPAIR_COMPLETED" && can("workorder:verify")) return <><Btn onClick={() => { const n = window.prompt(t("ops.wo.verifyPrompt")); if (n) act(() => ops.verify(w.id, true, n)); }}>{t("ops.wo.verifyOk")}</Btn> <Btn onClick={() => { const n = window.prompt(t("ops.wo.failPrompt")); if (n) act(() => ops.verify(w.id, false, n)); }}>{t("ops.wo.verifyFail")}</Btn></>;
    if (w.status === "VERIFIED" && can("workorder:close")) return <Btn onClick={() => act(() => ops.close(w.id))}>{t("ops.wo.close")}</Btn>;
    return <span className="text-[11px] text-dim">{NEXT[w.status] && can("workorder:verify") ? "" : NEXT[w.status] ? t("ops.wo.waiting", { step: t(NEXT[w.status]) }) : ""}</span>;
  };
  return (
    <div className="grid gap-3 p-3 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-3"><ErrorBox error={err ?? e} />
        <Panel title={t("ops.wo.title")}>
          <p className="mb-2 text-[11px] text-dim">{t("ops.wo.intro")}</p>
          {!d ? <Empty>{t("common.loading")}</Empty> : d.work_orders.length === 0 ? <Empty>{t("ops.wo.empty")}</Empty> : (
            <div className="overflow-x-auto"><table className="w-full text-sm"><Th c={(["wo", "status", "prio", "where", "crew", "created", "next"] as const).map((k) => t(`ops.wo.c.${k}`))} />
              <tbody>{d.work_orders.map((w) => (
                <tr key={w.id} className={`border-t border-line ${sel === w.id ? "bg-accent/10" : ""}`}>
                  <td className="py-1.5 pr-3"><button onClick={() => setSel(w.id)} className="font-mono text-xs text-accent underline">{w.id}</button></td>
                  <td className="pr-3"><Chip tone={w.status === "CLOSED" ? "ok" : w.status === "CANCELLED" ? "dim" : "info"}>{t(`ops.woStatus.${w.status}`)}</Chip></td><td className="pr-3">{w.priority}</td>
                  <td className="pr-3 font-mono">{w.location_id ?? "—"}</td><td className="pr-3">{w.crew ?? "—"}</td><td className="pr-3 text-xs">{when(w.created_at)}</td><td>{step(w)}</td></tr>))}</tbody></table></div>)}
        </Panel></div>
      <aside className="space-y-3">
        {can("crew:manage") && <Panel title={t("ops.wo.crews")}><div className="flex gap-2"><input aria-label={t("ops.wo.crewName")} value={crewName} onChange={(x) => setCrewName(x.target.value)} placeholder={t("ops.wo.crewName")} className="min-w-0 flex-1 rounded border border-line bg-bg px-2 py-1 text-sm" /><Btn disabled={!crewName.trim()} onClick={() => act(async () => { await ops.addCrew(crewName); setCrewName(""); })}>{t("ops.wo.add")}</Btn></div>
          <ul className="mt-2 text-xs text-dim">{crews.d?.crews.map((c) => <li key={c.id}>{c.name}</li>)}</ul></Panel>}
        <Panel title={sel ? t("ops.wo.historyOf", { id: sel }) : t("ops.wo.history")}>{!sel ? <Empty>{t("ops.wo.select")}</Empty> : !detail.d ? <Empty>{t("common.loading")}</Empty> : (
          <ol className="space-y-2 text-xs">{detail.d.events?.map((ev, i) => <li key={i}><span className="font-mono text-dim">{when(ev.ts)}</span> <b>{t(`ops.woStatus.${ev.to_status}`)}</b> {t("ops.wo.by")} {ev.actor}{ev.note ? <div className="text-dim">{ev.note}</div> : null}</li>)}</ol>)}</Panel>
      </aside></div>);
}

export function ReportsView() {
  const { t } = useI18n(); const now = new Date(); const [y, setY] = useState(now.getUTCFullYear()); const [m, setM] = useState(now.getUTCMonth() + 1); const [el, setEl] = useState("");
  const rf = useCallback(() => ops.monthly(y, m), [y, m]); const rep = useLoad(rf, 60000);
  const hf = useCallback(() => (el ? ops.history(el) : Promise.resolve(null)), [el]); const hist = useLoad(hf, 30000);
  const r = rep.d; const h = (v: number | null) => (v == null ? "—" : `${v} h`);
  return (
    <div className="grid gap-3 p-3 lg:grid-cols-2">
      <Panel title={t("ops.rep.monthly")} right={<span className="flex gap-1 text-xs"><input aria-label={t("ops.rep.year")} type="number" value={y} onChange={(x) => setY(Number(x.target.value))} className="w-20 rounded border border-line bg-bg px-1" /><input aria-label={t("ops.rep.month")} type="number" min={1} max={12} value={m} onChange={(x) => setM(Number(x.target.value))} className="w-14 rounded border border-line bg-bg px-1" /></span>}>
        <ErrorBox error={rep.err} />
        {!r ? <Empty>{t("common.loading")}</Empty> : <div className="space-y-2 text-sm">
          <div className="text-[11px] text-dim">{t("ops.rep.period")} {r.period.start.slice(0, 10)} → {r.period.end_exclusive.slice(0, 10)} ({r.period.time_zone}) · {t("ops.rep.generated")} {when(r.generated_at)}</div>
          <div className="grid grid-cols-2 gap-2"><div>{t("ops.rep.total")}<div className="font-mono text-xl">{r.total_faults}</div></div><div>{t("ops.rep.raised")}<div className="font-mono text-xl">{r.alerts_raised}</div></div>
            <div>{t("ops.rep.created")}<div className="font-mono text-xl">{r.work_orders_created}</div></div><div>{t("ops.rep.done")}<div className="font-mono text-xl">{r.work_orders_repair_completed} / {r.work_orders_closed}</div></div></div>
          <div>{t("ops.rep.categories")}: {Object.entries(r.fault_categories).map(([k, v]) => `${k} ${v}`).join(", ") || "—"}</div>
          <div>{t("ops.rep.affected")}: <span className="font-mono">{r.affected_elements.join(", ") || "—"}</span></div>
          <div>{t("ops.rep.repairTime")} ({r.repair_time.definition}): {t("ops.rep.mean")} {h(r.repair_time.mean_hours)}, {t("ops.rep.median")} {h(r.repair_time.median_hours)} (n={r.repair_time.count})</div>
          <div>{t("ops.rep.resolution")} ({r.incident_resolution_time.definition}): {t("ops.rep.mean")} {h(r.incident_resolution_time.mean_hours)}, {t("ops.rep.median")} {h(r.incident_resolution_time.median_hours)} (n={r.incident_resolution_time.count})</div>
          <div>{t("ops.rep.outstanding")}: {r.outstanding_work_orders.length}</div></div>}
      </Panel>
      <Panel title={t("ops.rep.history")}>
        <input aria-label={t("ops.rep.history")} value={el} onChange={(x) => setEl(x.target.value.trim())} placeholder={t("ops.rep.idHint")} className="mb-2 w-full rounded border border-line bg-bg px-2 py-1 text-sm" />
        {!el ? <Empty>{t("ops.rep.enterId")}</Empty> : !hist.d ? <Empty>{t("common.loading")}</Empty> : <div className="space-y-2 text-sm">
          <div>{t("ops.rep.summary", { i: hist.d.incidents, d: hist.d.diagnosis_events, w: hist.d.work_orders.length })}</div>
          <ul className="text-xs">{hist.d.alerts.map((a: Alert) => <li key={a.id} className="border-t border-line py-1"><span className="font-mono">{a.id}</span> {t(`diag.${a.family}`)} · {t(`ops.alertStatus.${a.status}`)} · {when(a.created_at)}</li>)}</ul>
          <ul className="text-xs">{hist.d.repairs.map((x) => <li key={x.work_order_id}>{t("ops.rep.repair")} {x.work_order_id}: {x.repair_seconds == null ? "—" : `${(x.repair_seconds / 3600).toFixed(2)} h`}</li>)}</ul></div>}
      </Panel></div>);
}

export function AdminView() {
  const { t } = useI18n(); const [e, setE] = useState<string | null>(null); const [f, setF] = useState({ username: "", password: "", role: "operator" });
  const uf = useCallback(() => ops.users(), []); const users = useLoad(uf, 30000);
  const af = useCallback(() => ops.audit(), []); const audit = useLoad(af, 15000);
  const act = async (fn: () => Promise<unknown>) => { try { await fn(); setE(null); users.reload(); audit.reload(); } catch (x) { setE(msg(x)); } };
  return (
    <div className="grid gap-3 p-3 lg:grid-cols-[360px_minmax(0,1fr)]">
      <div className="space-y-3"><ErrorBox error={e ?? users.err}/>
        <Panel title={t("ops.admin.users")}><ul className="space-y-1 text-sm">{users.d?.users.map((u: User) => <li key={u.id} className="flex items-center gap-2"><span className="font-mono">{u.username}</span><Chip tone="info">{t(`role.${u.role}`)}</Chip>{!u.active && <Chip tone="bad">{t("ops.admin.disabled")}</Chip>}<span className="ml-auto"><Btn onClick={() => act(() => ops.setUserActive(u.id, !u.active))}>{u.active ? t("ops.admin.disable") : t("ops.admin.enable")}</Btn></span></li>)}</ul></Panel>
        <Panel title={t("ops.admin.createUser")}><form className="space-y-2" onSubmit={(ev) => { ev.preventDefault(); act(async () => { await ops.addUser(f.username, f.password, f.role); setF({ username: "", password: "", role: "operator" }); }); }}>
          <input aria-label={t("ops.admin.username")} value={f.username} onChange={(x) => setF({ ...f, username: x.target.value })} placeholder={t("ops.admin.username")} required className="w-full rounded border border-line bg-bg px-2 py-1 text-sm" />
          <input aria-label={t("login.password")} type="password" autoComplete="new-password" value={f.password} onChange={(x) => setF({ ...f, password: x.target.value })} placeholder={t("ops.admin.password")} required className="w-full rounded border border-line bg-bg px-2 py-1 text-sm" />
          <select aria-label="Role" value={f.role} onChange={(x) => setF({ ...f, role: x.target.value })} className="w-full rounded border border-line bg-bg px-2 py-1 text-sm">{["operator", "engineer", "admin"].map((k) => <option key={k} value={k}>{t(`role.${k}`)}</option>)}</select>
          <Btn onClick={() => {}}>{t("ops.admin.create")}</Btn><button type="submit" className="sr-only">{t("ops.admin.createUser")}</button></form></Panel></div>
      <Panel title={t("ops.admin.audit")}>{!audit.d ? <Empty>{t("common.loading")}</Empty> : <div className="overflow-x-auto"><table className="w-full text-xs"><Th c={(["time", "user", "action", "target", "result", "request"] as const).map((k) => t(`ops.admin.c.${k}`))} />
        <tbody>{audit.d.events.map((a: AuditEvent) => <tr key={a.id} className="border-t border-line"><td className="py-1 pr-3 font-mono">{when(a.ts)}</td><td className="pr-3">{a.actor ?? "—"}{a.role ? ` (${a.role})` : ""}</td><td className="pr-3">{a.action}</td><td className="pr-3 font-mono">{a.target ?? "—"}</td><td className="pr-3"><Chip tone={a.result === "ok" ? "ok" : "warn"}>{a.result}</Chip></td><td className="font-mono text-dim">{a.request_id?.slice(0, 8)}</td></tr>)}</tbody></table></div>}</Panel></div>);
}

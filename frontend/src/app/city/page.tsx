"use client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError } from "@/lib/api";
import { city, type CDiagnosis, type CNetwork, type CSensor } from "@/lib/city";
import { useLive, type LiveStatus } from "@/lib/useLive";
import { Chip, Panel, Stat, type Tone } from "@/components/ui";
import CityMap, { type Selection } from "@/components/city/CityMap";
import SensorChart from "@/components/city/SensorChart";
import DiagnosisPanel from "@/components/city/DiagnosisPanel";
import ScenarioPanel from "@/components/city/ScenarioPanel";

const STATUS: Record<LiveStatus, { tone: Tone; label: string }> = {
  idle: { tone: "dim", label: "No scenario" }, connecting: { tone: "info", label: "Connecting" }, live: { tone: "ok", label: "Live" },
  stale: { tone: "warn", label: "Stale data" }, disconnected: { tone: "bad", label: "Disconnected" }, finished: { tone: "dim", label: "Record complete" },
};
const clock = (ms: number | null) => (ms ? new Date(ms).toLocaleTimeString([], { hour12: false }) : "—");
const SID_KEY = "aquascope.city.session";

export default function CityPage() {
  const [net, setNet] = useState<CNetwork | null>(null);
  const [cfg, setCfg] = useState<CSensor[]>([]);
  const [boot, setBoot] = useState<string | null>("Connecting to Core…");
  const [sid, setSidRaw] = useState<string | null>(null);
  const [sel, setSel] = useState<Selection>(null);
  const [diag, setDiag] = useState<CDiagnosis | null>(null);
  const [drawer, setDrawer] = useState(false);
  const setSid = useCallback((s: string | null) => { setSidRaw(s); setDiag(null); try { if (s) sessionStorage.setItem(SID_KEY, s); else sessionStorage.removeItem(SID_KEY); } catch { /* ignore */ } }, []);
  const live = useLive(sid);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- restoring a browser-only value after hydration
    try { setSidRaw(sessionStorage.getItem(SID_KEY)); } catch { /* storage unavailable */ }
    let alive = true, t: ReturnType<typeof setTimeout>;
    const load = async () => {
      try { const [n, s] = await Promise.all([city.network(), city.sensors()]); if (alive) { setNet(n); setCfg(s.sensors); setBoot(null); } }
      catch (e) { if (alive) { setBoot(`${e instanceof ApiError ? e.message : e} (retrying)`); t = setTimeout(load, 3000); } }
    };
    load();
    return () => { alive = false; clearTimeout(t); };
  }, []);
  // a session the server no longer knows (restart, replaced) is dropped instead of retried forever
  useEffect(() => { if (live.status === "disconnected" && /not found/.test(live.error ?? "")) setSid(null); }, [live.status, live.error, setSid]);   // eslint-disable-line react-hooks/set-state-in-effect

  const f = live.frame;
  const readings = f?.sensors ?? [];
  const chosen = sel?.kind === "sensor" ? readings.find((r) => r.id === sel.id) : undefined;
  const node = sel?.kind === "node" ? net?.nodes.find((n) => n.id === sel.id) : undefined;
  const link = sel?.kind === "link" ? net?.links.find((l) => l.id === sel.id) : undefined;
  const candidates = useMemo(() => (diag?.location?.kind === "pipe" ? diag.location.candidates.slice(0, 3).map((c) => c.id) : []), [diag]);
  const st = STATUS[live.status];
  const alerts = f?.summary.active_alerts ?? 0;

  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh lg:min-h-[640px]">
      <header className="flex h-12 shrink-0 items-center gap-2 sm:gap-3 border-b border-line bg-panel px-4 text-sm">
        <span className="font-semibold tracking-wide text-accent">AquaScope</span>
        <span className="hidden text-dim sm:inline">City network</span>
        {net && <span className="hidden md:inline"><Chip tone="info">{net.model_id} · {net.summary.counts.junctions} junctions</Chip></span>}
        <Chip tone={st.tone}>{st.label}</Chip>
        <span className="ml-auto hidden text-xs text-dim md:inline">
          {f ? <>Last update <span className="font-mono text-fg">{clock(live.lastOk)}</span> · simulated <span className="font-mono text-fg">{f.simulated_label}</span> · refresh {f.refresh_interval_s} s</> : "No data yet"}
        </span>
        <span className="hidden sm:inline"><Chip>Operator</Chip></span>
        <button type="button" onClick={() => setDrawer((d) => !d)} aria-expanded={drawer} className="rounded-md border border-line px-2.5 py-1 text-xs hover:border-accent/60">Scenario</button>
        <Link href="/city/benchmark" className="rounded-md border border-line px-2.5 py-1 text-xs hover:border-accent/60">Benchmark</Link>
      </header>
      {(live.status === "stale" || live.status === "disconnected") && (
        <div role="alert" className={`shrink-0 px-4 py-1.5 text-xs ${live.status === "stale" ? "bg-warn/10 text-warn" : "bg-bad/10 text-bad"}`}>
          {live.status === "stale" ? `No update for more than ${Math.round((live.now - (live.lastOk ?? live.now)) / 1000)} s. Showing the last readings received.`
            : `Backend not reachable (${live.error}). Showing the last readings received; nothing is estimated while it is down.`}
        </div>)}
      {boot && <div role="status" className="shrink-0 bg-bad/10 px-4 py-1.5 text-xs text-bad">{boot}</div>}
      <main className="grid flex-1 gap-3 p-3 lg:min-h-0 lg:grid-cols-[minmax(0,1fr)_390px]">
        <section aria-label="Network" className="relative h-[60vh] min-h-[340px] overflow-hidden lg:h-auto rounded-lg border border-line bg-panel p-2">
          {net ? <CityMap net={net} readings={readings} configured={cfg} selection={sel} onSelect={setSel} candidatePipes={candidates} />
            : <div className="grid h-full place-items-center text-sm text-dim">Loading network…</div>}
          {!sid && net && <div className="pointer-events-none absolute inset-x-0 top-4 mx-auto w-fit rounded-md border border-line bg-panel/95 px-4 py-2 text-sm text-dim">
            No live scenario. Open <b className="text-fg">Scenario</b> to start one.</div>}
        </section>
        <aside className="flex flex-col gap-3 lg:min-h-0 lg:overflow-y-auto lg:pr-0.5">
          {drawer && <ScenarioPanel active={!!sid} onStarted={(s) => { setSid(s); setDrawer(false); setSel(null); }} />}
          <div className="grid grid-cols-2 gap-2">
            <Stat label="Pressure" value={f?.summary.pressure_min_m != null ? `${f.summary.pressure_min_m.toFixed(1)} m` : "—"}
              sub={f ? <>min · {f.summary.pressure_status}</> : "min"} tone={f?.summary.pressure_status === "deviating" ? "warn" : "text"} />
            <Stat label="Supply" value={f?.summary.supply_total_L_s != null ? `${f.summary.supply_total_L_s.toFixed(0)} L/s` : "—"}
              sub={f ? <>pumps + tanks · {f.summary.flow_status}</> : "pumps + tanks"} tone={f?.summary.flow_status === "deviating" ? "warn" : "text"} />
            <Stat label="Sensors" value={f ? `${f.summary.active_sensors}/${f.summary.total_sensors}` : "—"} sub="reporting" tone={f && f.summary.active_sensors < f.summary.total_sensors ? "warn" : "text"} />
            <Stat label="Alerts" value={f ? alerts : "—"} sub={f?.alert.active ? "anomaly detected" : "none active"} tone={alerts ? "bad" : "ok"} />
          </div>
          <Panel title={chosen ? `Sensor ${chosen.id}` : node ? `${node.kind} ${node.id}` : link ? `${link.kind} ${link.id}` : "Inspector"}>
            {chosen ? (
              <div className="space-y-2 text-sm">
                <div className="flex items-baseline justify-between"><span className="font-mono text-xl">{chosen.value === null ? "no data" : `${chosen.value.toFixed(chosen.type === "pressure" ? 1 : 2)} ${chosen.unit}`}</span>
                  <Chip tone={chosen.status === "ok" ? "ok" : "bad"}>{chosen.status.replace("_", " ")}</Chip></div>
                <div className="text-xs text-dim">{chosen.type} sensor at {chosen.node ? `node ${chosen.node}` : `link ${chosen.link}`} · zone {chosen.zone}
                  {chosen.expected !== null && <> · model expects {chosen.expected.toFixed(chosen.type === "pressure" ? 1 : 2)} {chosen.unit}</>}</div>
                <SensorChart points={live.series[chosen.id] ?? []} unit={chosen.unit} label={chosen.id} />
                <div className="text-[11px] text-dim">Updated {new Date(chosen.last_updated_utc).toLocaleTimeString([], { hour12: false })} · simulated {Math.floor(chosen.last_updated_sim_s / 3600)} h</div>
              </div>
            ) : node ? (
              <dl className="grid grid-cols-2 gap-1 text-xs"><dt className="text-dim">Zone</dt><dd>{node.zone}</dd><dt className="text-dim">Elevation</dt><dd>{node.elevation_m.toFixed(1)} m</dd>
                {node.base_demand_cmh != null && <><dt className="text-dim">Base demand</dt><dd>{node.base_demand_cmh.toFixed(1)} m³/h</dd></>}
                {node.pressure_sensor && <><dt className="text-dim">Sensor</dt><dd>{node.pressure_sensor}</dd></>}</dl>
            ) : link ? (
              <dl className="grid grid-cols-2 gap-1 text-xs"><dt className="text-dim">Connects</dt><dd className="font-mono">{link.from} → {link.to}</dd><dt className="text-dim">Role</dt><dd>{link.role}</dd>
                {link.length_m != null && <><dt className="text-dim">Length</dt><dd>{link.length_m.toFixed(0)} m</dd></>}
                {link.diameter_mm != null && <><dt className="text-dim">Diameter</dt><dd>{link.diameter_mm} mm</dd></>}
                {link.flow_sensor && <><dt className="text-dim">Sensor</dt><dd>{link.flow_sensor}</dd></>}</dl>
            ) : <p className="text-sm text-dim">Select a sensor on the map to see its readings.</p>}
          </Panel>
          <DiagnosisPanel key={sid ?? "none"} sessionId={sid} available={!!f?.diagnosis_available} hours={f ? f.simulated_time_s / 3600 : 0} onResult={setDiag} />
        </aside>
      </main>
    </div>
  );
}

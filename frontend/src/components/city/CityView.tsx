"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError } from "@/lib/api";
import { city, type CDiagnosis, type CNetwork, type CSensor } from "@/lib/city";
import { useLive, type LiveStatus } from "@/lib/useLive";
import { Chip, Panel, Stat, type Tone } from "@/components/ui";
import { useI18n } from "@/lib/i18n";
import CityMap, { type Selection } from "@/components/city/CityMap";
import SensorChart from "@/components/city/SensorChart";
import DiagnosisPanel from "@/components/city/DiagnosisPanel";
import ScenarioPanel from "@/components/city/ScenarioPanel";

const STATUS_TONE: Record<LiveStatus, Tone> = {
  idle: "dim", connecting: "info", live: "ok", stale: "warn", disconnected: "bad", finished: "dim",
};
const clock = (ms: number | null) =>
  ms ? new Date(ms).toLocaleTimeString([], { hour12: false }) : "—";
const SID_KEY = "aquascope.city.session";

/** City network view — rendered inside the main dashboard shell. */
export default function CityView() {
  const { t } = useI18n();
  const [net, setNet]     = useState<CNetwork | null>(null);
  const [cfg, setCfg]     = useState<CSensor[]>([]);
  const [boot, setBoot]   = useState<string | null>(null);
  const [sid, setSidRaw]  = useState<string | null>(null);
  const [sel, setSel]     = useState<Selection>(null);
  const [diag, setDiag]   = useState<CDiagnosis | null>(null);
  const [drawer, setDrawer] = useState(false);

  const setSid = useCallback((s: string | null) => {
    setSidRaw(s);
    setDiag(null);
    try { if (s) sessionStorage.setItem(SID_KEY, s); else sessionStorage.removeItem(SID_KEY); }
    catch { /* ignore */ }
  }, []);

  const live = useLive(sid);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    try { setSidRaw(sessionStorage.getItem(SID_KEY)); } catch { /* storage unavailable */ }
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const [n, s] = await Promise.all([city.network(), city.sensors()]);
        if (alive) { setNet(n); setCfg(s.sensors); setBoot(null); }
      } catch (e) {
        if (alive) {
          setBoot(`${e instanceof ApiError ? e.message : e} (retrying)`);
          timer = setTimeout(load, 3000);
        }
      }
    };
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, []);

  // Drop sessions the server no longer knows
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (live.status === "disconnected" && /not found/.test(live.error ?? "")) setSid(null);
  }, [live.status, live.error, setSid]);

  const f = live.frame;
  const readings  = f?.sensors ?? [];
  const chosen    = sel?.kind === "sensor" ? readings.find((r) => r.id === sel.id) : undefined;
  const node      = sel?.kind === "node"   ? net?.nodes.find((n) => n.id === sel.id) : undefined;
  const link      = sel?.kind === "link"   ? net?.links.find((l) => l.id === sel.id) : undefined;
  const candidates = useMemo(() =>
    diag?.location?.kind === "pipe" ? diag.location.candidates.slice(0, 3).map((c) => c.id) : [],
  [diag]);

  const stTone = STATUS_TONE[live.status];
  const stLabel = t(`status.${live.status}`);
  const alerts = f?.summary.active_alerts ?? 0;

  return (
    <div className="flex h-full flex-col">

      {/* ── Compact status bar ──────────────────────────────────────────────── */}
      <div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-line bg-panel/60 px-4 py-2 text-xs">
        {net && (
          <Chip tone="info">{net.model_id} · {net.summary.counts.junctions} {t("city.junctions")}</Chip>
        )}
        <Chip tone={stTone}>{stLabel}</Chip>
        <span className="hidden text-dim md:inline">
          {f ? (
            <>
              {t("city.lastUpdate")}{" "}
              <span className="font-mono text-fg">{clock(live.lastOk)}</span>
              {" · "}{t("city.simulated")}{" "}
              <span className="font-mono text-fg">{f.simulated_label}</span>
              {" · "}{t("city.refresh")} {f.refresh_interval_s} s
            </>
          ) : t("city.noData")}
        </span>
        <div className="ml-auto flex items-center gap-2">
          <button
            type="button"
            onClick={() => setDrawer((d) => !d)}
            aria-expanded={drawer}
            className={`rounded border px-2.5 py-1 text-xs transition-colors ${
              drawer
                ? "border-accent bg-accent/10 text-accent"
                : "border-line text-dim hover:border-accent/60 hover:text-fg"
            }`}
          >
            {drawer ? t("city.hideScenario") : t("city.scenario")}
          </button>
        </div>
      </div>

      {/* ── Alerts ──────────────────────────────────────────────────────────── */}
      {(live.status === "stale" || live.status === "disconnected") && (
        <div
          role="alert"
          className={`shrink-0 px-4 py-1.5 text-xs ${
            live.status === "stale" ? "bg-warn/10 text-warn" : "bg-bad/10 text-bad"
          }`}
        >
          {live.status === "stale"
            ? t("city.staleWarning", { n: String(Math.round((live.now - (live.lastOk ?? live.now)) / 1000)) })
            : t("city.disconnectedWarning", { error: live.error ?? "" })}
        </div>
      )}
      {boot && (
        <div role="status" className="shrink-0 bg-bad/10 px-4 py-1.5 text-xs text-bad">{boot}</div>
      )}

      {/* ── Main 2-column grid ──────────────────────────────────────────────── */}
      <div className="grid flex-1 gap-3 overflow-hidden p-3 lg:grid-cols-[minmax(0,1fr)_390px]">

        {/* Map */}
        <section
          aria-label="City network map"
          className="relative overflow-hidden rounded-lg border border-line bg-panel"
          style={{ minHeight: 340 }}
        >
          {net
            ? <CityMap net={net} readings={readings} configured={cfg} selection={sel} onSelect={setSel} candidatePipes={candidates} />
            : <div className="grid h-full place-items-center text-sm text-dim">{t("city.loadingNetwork")}</div>}
          {!sid && net && (
            <div className="pointer-events-none absolute inset-x-0 top-4 mx-auto w-fit rounded-md border border-line bg-panel/95 px-4 py-2 text-sm text-dim">
              {t("city.noScenario")}
            </div>
          )}
        </section>

        {/* Right sidebar */}
        <aside className="flex flex-col gap-3 overflow-y-auto">
          {drawer && (
            <ScenarioPanel
              active={!!sid}
              onStarted={(s) => { setSid(s); setDrawer(false); setSel(null); }}
            />
          )}

          {/* KPI stats */}
          <div className="grid grid-cols-2 gap-2">
            <Stat
              label={t("city.pressure")}
              value={f?.summary.pressure_min_m != null ? `${f.summary.pressure_min_m.toFixed(1)} m` : "—"}
              sub={f ? <>{t("city.min")} · {f.summary.pressure_status}</> : t("city.min")}
              tone={f?.summary.pressure_status === "deviating" ? "warn" : "text"}
            />
            <Stat
              label={t("city.supply")}
              value={f?.summary.supply_total_L_s != null ? `${f.summary.supply_total_L_s.toFixed(0)} L/s` : "—"}
              sub={f ? <>{t("city.pumps_tanks")} · {f.summary.flow_status}</> : t("city.pumps_tanks")}
              tone={f?.summary.flow_status === "deviating" ? "warn" : "text"}
            />
            <Stat
              label={t("city.sensors")}
              value={f ? `${f.summary.active_sensors}/${f.summary.total_sensors}` : "—"}
              sub={t("city.reporting")}
              tone={f && f.summary.active_sensors < f.summary.total_sensors ? "warn" : "text"}
            />
            <Stat
              label={t("city.alerts")}
              value={f ? alerts : "—"}
              sub={f?.alert.active ? t("city.anomaly") : t("city.noneActive")}
              tone={alerts ? "bad" : "ok"}
            />
          </div>

          {/* Inspector panel */}
          <Panel
            title={
              chosen ? `${t("city.sensorLabel")} ${chosen.id}`
              : node   ? `${node.kind} ${node.id}`
              : link   ? `${link.kind} ${link.id}`
              : t("city.inspector")
            }
          >
            {chosen ? (
              <div className="space-y-2 text-sm">
                <div className="flex items-baseline justify-between">
                  <span className="font-mono text-xl">
                    {chosen.value === null
                      ? t("common.noData")
                      : `${chosen.value.toFixed(chosen.type === "pressure" ? 1 : 2)} ${chosen.unit}`}
                  </span>
                  <Chip tone={chosen.status === "ok" ? "ok" : "bad"}>
                    {chosen.status.replace("_", " ")}
                  </Chip>
                </div>
                <div className="text-xs text-dim">
                  {chosen.type} {chosen.node ? t("city.pressureSensorAt") : t("city.flowSensorAt")} {chosen.node ? `${t("city.nodeLabel")} ${chosen.node}` : `${t("city.linkLabel")} ${chosen.link}`}
                  {" · "}{t("city.zone").toLowerCase()} {chosen.zone}
                  {chosen.expected !== null && (
                    <> · {t("city.modelExpects")} {chosen.expected.toFixed(chosen.type === "pressure" ? 1 : 2)} {chosen.unit}</>
                  )}
                </div>
                <SensorChart points={live.series[chosen.id] ?? []} unit={chosen.unit} label={chosen.id} />
                <div className="text-[11px] text-dim">
                  {t("city.updated")} {new Date(chosen.last_updated_utc).toLocaleTimeString([], { hour12: false })}
                  {" · "}{t("city.simulated")} {Math.floor(chosen.last_updated_sim_s / 3600)} h
                </div>
              </div>
            ) : node ? (
              <dl className="grid grid-cols-2 gap-1 text-xs">
                <dt className="text-dim">{t("city.zone")}</dt><dd>{node.zone}</dd>
                <dt className="text-dim">{t("city.elevation")}</dt><dd>{node.elevation_m.toFixed(1)} m</dd>
                {node.base_demand_cmh != null && (
                  <><dt className="text-dim">{t("city.baseDemand")}</dt><dd>{node.base_demand_cmh.toFixed(1)} m³/h</dd></>
                )}
                {node.pressure_sensor && (
                  <><dt className="text-dim">{t("city.sensorLabel")}</dt><dd>{node.pressure_sensor}</dd></>
                )}
              </dl>
            ) : link ? (
              <dl className="grid grid-cols-2 gap-1 text-xs">
                <dt className="text-dim">{t("city.connects")}</dt><dd className="font-mono">{link.from} → {link.to}</dd>
                <dt className="text-dim">{t("city.role")}</dt><dd>{link.role}</dd>
                {link.length_m != null && (
                  <><dt className="text-dim">{t("city.length")}</dt><dd>{link.length_m.toFixed(0)} m</dd></>
                )}
                {link.diameter_mm != null && (
                  <><dt className="text-dim">{t("city.diameter")}</dt><dd>{link.diameter_mm} mm</dd></>
                )}
                {link.flow_sensor && (
                  <><dt className="text-dim">{t("city.sensorLabel")}</dt><dd>{link.flow_sensor}</dd></>
                )}
              </dl>
            ) : (
              <p className="text-sm text-dim">{t("city.selectItem")}</p>
            )}
          </Panel>

          <DiagnosisPanel
            key={sid ?? "none"}
            sessionId={sid}
            available={!!f?.diagnosis_available}
            hours={f ? f.simulated_time_s / 3600 : 0}
            onResult={setDiag}
          />
        </aside>
      </div>
    </div>
  );
}

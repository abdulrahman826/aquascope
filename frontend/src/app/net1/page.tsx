"use client";
import { Component, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api, ApiError, type Diagnosis, type GroundTruth, type Health, type Investigation,
  type Measurement, type Network, type Options, type ScenarioSummary, type Spec, type Telemetry,
} from "@/lib/api";
import type { MapHighlights } from "@/components/NetworkMap";
import { Chip, ErrorBox, STATUS } from "@/components/ui";
import { useI18n } from "@/lib/i18n";
import { useVoiceAlert } from "@/hooks/useVoiceAlert";
import Overview from "@/components/Overview";
import Net1Explorer from "@/components/Net1Explorer";
import Link from "next/link";
import { useRouter } from "next/navigation";
import TelemetryView from "@/components/TelemetryView";
import DiagnosisView from "@/components/DiagnosisView";
import InvestigationView from "@/components/InvestigationView";
import Experiments from "@/components/Experiments";
import RemediationView from "@/components/RemediationView";
import EvidenceTimeline from "@/components/EvidenceTimeline";
import BenchmarkView from "@/components/BenchmarkView";
import SettingsView from "@/components/SettingsView";
import { city, type CDiagnosis, type CNetwork, type CSensor, type Frame } from "@/lib/city";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { MobileNav } from "@/components/MobileNav";
import Onboarding, { useOnboarding } from "@/components/Onboarding";

// ── types ──────────────────────────────────────────────────────────────────────
export type AppState = ReturnType<typeof useAquaScope>;
export type CityState = ReturnType<typeof useCityState>;
const msg = (e: unknown) => (e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));

type Page =
  | "overview" | "telemetry" | "network" | "diagnosis" | "investigation"
  | "simulation" | "intervention" | "benchmark" | "reports" | "settings"
  | "city";

// ── view error boundary ────────────────────────────────────────────────────────
class ViewBoundary extends Component<{ children: ReactNode; label?: string }, { error: string | null }> {
  state = { error: null as string | null };
  static getDerivedStateFromError(e: unknown) { return { error: e instanceof Error ? e.message : String(e) }; }
  render() {
    if (this.state.error) return (
      <div role="alert" className="rounded-md border border-bad/40 bg-bad/10 px-3 py-2 text-sm text-bad">
        {this.props.label ?? "This view hit an error"}: {this.state.error}{" "}
        <button className="underline" onClick={() => this.setState({ error: null })}>Try again</button>
      </div>
    );
    return this.props.children;
  }
}

// ── city state ─────────────────────────────────────────────────────────────────
const SID_KEY = "aquascope.city.session";

function useCityState() {
  const [net, setNet]   = useState<CNetwork | null>(null);
  const [cfg, setCfg]   = useState<CSensor[]>([]);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [diag, setDiag] = useState<CDiagnosis | null>(null);

  useEffect(() => {
    city.network().then(setNet).catch(() => {});
    city.sensors().then((r) => setCfg(r.sensors)).catch(() => {});
    const poll = () => {
      try {
        const sid = sessionStorage.getItem(SID_KEY);
        if (sid) city.frame(sid, undefined).then(setFrame).catch(() => {});
      } catch { /* storage unavailable */ }
    };
    poll();
    const t = setInterval(poll, 10_000);
    return () => clearInterval(t);
  }, []);

  const readings = frame?.sensors ?? [];
  const loc = diag?.location;
  const candidatePipes   = loc?.kind === "pipe"   ? loc.candidates.slice(0, 3).map((c) => c.id) : [];
  const candidateNodes   = loc?.kind === "node"   ? loc.candidates.slice(0, 3).map((c) => c.id) : [];
  const suspectSensors   = (diag?.family === "sensor" && loc) ? loc.candidates.slice(0, 3).map((c) => c.id) : [];

  return { net, cfg, readings, frame, diag, setDiag, candidatePipes, candidateNodes, suspectSensors };
}

// ── data layer ─────────────────────────────────────────────────────────────────
function useAquaScope() {
  const [health, setHealth] = useState<Health | null>(null);
  const [net, setNet] = useState<Network | null>(null);
  const [opts, setOpts] = useState<Options | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [sid, setSid] = useState<string | null>(null);
  const [tel, setTel] = useState<Telemetry | null>(null);
  const [diag, setDiag] = useState<Diagnosis | null>(null);
  const [inv, setInv] = useState<Investigation | null>(null);
  const [meas, setMeas] = useState<Measurement | null>(null);
  const [gt, setGt] = useState<GroundTruth | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);

  const refreshList = useCallback(async () => setScenarios((await api.scenarios()).scenarios), []);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const boot = async () => {
      try {
        const [h, n, o] = await Promise.all([api.health(), api.network(), api.options()]);
        if (!alive) return;
        setHealth(h); setNet(n); setOpts(o);
        await refreshList();
        if (alive) setBootError(null);
      } catch (e) {
        if (!alive) return;
        setBootError(`${msg(e)} (retrying)`);
        timer = setTimeout(boot, 2000);
      }
    };
    boot();
    return () => { alive = false; clearTimeout(timer); };
  }, [refreshList]);

  useEffect(() => {
    const t = setInterval(async () => {
      try { setHealth(await api.health()); } catch { /* silent */ }
    }, 30000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (!sid) return;
    const t = setInterval(async () => {
      try { setTel(await api.telemetry(sid)); } catch { /* silent */ }
    }, 10000);
    return () => clearInterval(t);
  }, [sid]);

  const guard = useCallback(async (label: string, fn: () => Promise<void>) => {
    setBusy(label); setError(null);
    try { await fn(); } catch (e) { setError(msg(e)); } finally { setBusy(null); }
  }, []);

  const load = useCallback((id: string) => guard("Loading scenario and running diagnosis…", async () => {
    setSid(id); setInv(null); setMeas(null); setGt(null); setDiag(null); setTel(null);
    const [t, d] = await Promise.all([api.telemetry(id), api.diagnose(id)]);
    setTel(t); setDiag(d);
  }), [guard]);

  const run = useCallback((spec: Spec) => guard("Running EPANET simulation…", async () => {
    const s = await api.run(spec);
    await refreshList();
    setSid(s.scenario_id); setInv(null); setMeas(null); setGt(null);
    const [t, d] = await Promise.all([api.telemetry(s.scenario_id), api.diagnose(s.scenario_id)]);
    setTel(t); setDiag(d);
  }), [guard, refreshList]);

  const rediagnose = useCallback((approach: string) => sid && guard(`Diagnosing with ${approach}…`, async () => {
    setDiag(await api.diagnose(sid, approach)); setInv(null); setMeas(null);
  }), [guard, sid]);

  const investigate = useCallback(() => sid && guard("Simulating competing hypotheses…", async () => {
    setMeas(null); setInv(await api.investigate(sid, diag?.approach));
  }), [guard, sid, diag?.approach]);

  const measure = useCallback((node: string) => sid && guard(`Taking virtual reading at junction ${node}…`, async () => {
    setMeas(await api.measure(sid, node));
  }), [guard, sid]);

  const reveal = useCallback(() => sid && guard("Revealing ground truth…", async () => {
    setGt(await api.groundTruth(sid));
  }), [guard, sid]);

  return { health, net, opts, scenarios, sid, tel, diag, inv, meas, gt, busy, error, bootError, load, run, rediagnose, investigate, measure, reveal };
}

// ── map highlight derivation ───────────────────────────────────────────────────
export function highlightsFor(s: AppState): MapHighlights {
  const h: MapHighlights = {};
  const d = s.diag;
  if (d) {
    const lead = d.hypotheses.slice(0, d.status === "CONFIDENT" ? 1 : 2);
    for (const hy of lead) {
      if (hy.family === "leak" || hy.event_class === "valve_disturbance") h.candidatePipes ??= hy.candidate_locations;
      else if (hy.event_class === "demand_anomaly") h.candidateNodes ??= hy.candidate_locations;
      else if (hy.family === "sensor") h.suspectSensors = [...(h.suspectSensors ?? []), hy.candidate_locations[0]];
    }
    const sp = Number(d.physics.indicators.pressure_sigma_m);
    h.sensorTone = Object.fromEntries((s.net?.sensors.pressure ?? []).map((id) => {
      const f = d.features;
      const z = Math.abs(f[`shift_${id}`]) / sp;
      const bad = f[`stuck_${id}`] > 0.3 || f[`noise_ratio_${id}`] > 0.6;
      return [id, bad || z > 4 ? "bad" : z > 2 ? "warn" : "ok"];
    }));
  }
  h.recommended = s.inv?.recommended_node ?? null;
  h.measured = s.meas?.node ?? null;
  if (s.gt) {
    if (s.gt.family === "leak" || s.gt.event_class === "valve_disturbance") h.truePipe = s.gt.location;
    else h.trueNode = s.gt.location;
  }
  return h;
}

// ── icons ──────────────────────────────────────────────────────────────────────
function Icon({ d, className }: { d: string | string[]; className?: string }) {
  const paths = Array.isArray(d) ? d : [d];
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"
      aria-hidden className={className}>
      {paths.map((p, i) => <path key={i} d={p} />)}
    </svg>
  );
}

// ── nav config ─────────────────────────────────────────────────────────────────
type NavItem = { id: Page; labelKey: string; icon: ReactNode; group: string };

const NAV: NavItem[] = [
  { id: "overview",      labelKey: "nav.overview",      group: "MONITORING",    icon: <Icon d={["M3 3h8v8H3V3z","M13 3h8v8h-8V3z","M3 13h8v8H3v-8z","M13 13h8v8h-8v-8z"]} /> },
  { id: "telemetry",     labelKey: "nav.telemetry",     group: "MONITORING",    icon: <Icon d="M22 12h-4l-3 9L9 3l-3 9H2" /> },
  { id: "network",       labelKey: "nav.explorer",      group: "MONITORING",    icon: <Icon d={["M12 2a2 2 0 1 0 0 4 2 2 0 0 0 0-4z","M4 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z","M20 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z","M12 18a2 2 0 1 0 0 4 2 2 0 0 0 0-4z","M12 6v4M5.5 13.5l5 3.5M18.5 13.5l-5 3.5"]} /> },
  { id: "diagnosis",     labelKey: "nav.diagnosis",     group: "OPERATIONS",    icon: <Icon d={["M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z","M12 9v4","M12 17h.01"]} /> },
  { id: "investigation", labelKey: "nav.investigation", group: "OPERATIONS",    icon: <Icon d={["M21 21l-5-5","M17 11a6 6 0 1 1-12 0 6 6 0 0 1 12 0z"]} /> },
  { id: "simulation",    labelKey: "nav.scenario",      group: "OPERATIONS",    icon: <Icon d="M5 3l14 9-14 9V3z" /> },
  { id: "intervention",  labelKey: "nav.intervention",  group: "OPERATIONS",    icon: <Icon d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" /> },
  { id: "benchmark",     labelKey: "nav.benchmark",     group: "ANALYTICS",     icon: <Icon d="M18 20V10M12 20V4M6 20v-6" /> },
  { id: "reports",       labelKey: "nav.history",       group: "ANALYTICS",     icon: <Icon d={["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6z","M14 2v6h6","M16 13H8","M16 17H8","M10 9H8"]} /> },
  { id: "settings",      labelKey: "nav.settings",      group: "ANALYTICS",     icon: <Icon d={["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z","M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"]} /> },
  { id: "city",          labelKey: "nav.city",          group: "CITY NETWORK",  icon: <Icon d={["M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z","M9 22V12h6v10"]} /> },
];

const LEGACY_PAGE: Record<string, Page> = {
  Overview: "overview", Network: "network", Telemetry: "telemetry",
  Diagnosis: "diagnosis", Investigation: "investigation", Experiments: "simulation",
};

// ── status dot ─────────────────────────────────────────────────────────────────
function StatusDot({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className={`h-1.5 w-1.5 flex-shrink-0 rounded-full ${ok ? "bg-ok" : "bg-warn animate-pulse"}`} />
      <span className={ok ? "text-fg" : "text-warn"}>{label}</span>
    </span>
  );
}

// ── app shell ──────────────────────────────────────────────────────────────────
export default function Home() {
  const s  = useAquaScope();
  const cs = useCityState();
  const router = useRouter();
  const { t, lang, voiceEnabled } = useI18n();
  const { speak } = useVoiceAlert(lang, voiceEnabled);
  const [page, setPage] = useState<Page>("overview");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const hl = useMemo(() => highlightsFor(s), [s]);
  const st = s.diag ? STATUS[s.diag.status] : null;

  // ── Onboarding ──────────────────────────────────────────────────────────────
  const { show: showOnboard, replay: replayOnboard, dismiss: dismissOnboard } = useOnboarding();

  // ── Voice alerts ────────────────────────────────────────────────────────────
  const prevCityAlerts = useRef(0);
  const prevDiagStatus = useRef<string | null>(null);

  useEffect(() => {
    const cityAlerts = cs.frame?.summary.active_alerts ?? 0;
    if (cityAlerts > 0 && prevCityAlerts.current === 0) {
      speak(t("voice.networkAnomaly"));
    }
    prevCityAlerts.current = cityAlerts;
  }, [cs.frame?.summary.active_alerts, speak, t]);

  useEffect(() => {
    if (!s.diag) return;
    const { diag } = s;
    const lead = diag.hypotheses[0];
    const wasNew = prevDiagStatus.current !== diag.status;
    prevDiagStatus.current = diag.status;
    if (!wasNew || !lead || diag.status !== "CONFIDENT") return;

    const fam = lead.family;
    if (fam === "leak")        speak(t("voice.leakDetected"));
    else if (fam === "pump")   speak(t("voice.pumpFault"));
    else if (fam === "sensor") speak(t("voice.sensorFault"));
    else if (fam === "demand") speak(t("voice.demandChange"));
    else                       speak(t("voice.diagnosisReady"));
  }, [s.diag?.status, speak, t]); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Counts ─────────────────────────────────────────────────────────────────
  const goLegacy = useCallback((tab: string) => {
    setPage(LEGACY_PAGE[tab] ?? "overview");
  }, []);

  const alertCount = useMemo(() => {
    if (!s.diag) return 0;
    let n = s.diag.detection.alarm ? 1 : 0;
    if (s.diag.status !== "CONFIDENT") n++;
    for (const tone of Object.values(hl.sensorTone ?? {})) if (tone !== "ok") n++;
    return n;
  }, [s.diag, hl.sensorTone]);

  // Nav items with group change flags
  const navWithGroups = NAV.reduce<Array<NavItem & { showGroup: boolean }>>((acc, item, i) => {
    const prev = NAV[i - 1];
    acc.push({ ...item, showGroup: !prev || prev.group !== item.group });
    return acc;
  }, []);

  // Expose replayOnboard to SettingsView via a flag on the global (simple approach)
  const onReplayOnboarding = useCallback(() => replayOnboard(), [replayOnboard]);

  return (
    <div className="flex h-full overflow-hidden bg-ink text-fg">

      {/* ── Onboarding modal ─────────────────────────────────────────────── */}
      {showOnboard && <Onboarding onDone={dismissOnboard} />}

      {/* ── Sidebar (desktop) ────────────────────────────────────────────── */}
      <nav
        aria-label={t("nav.overview")}
        className={`hidden sm:flex flex-shrink-0 flex-col border-r border-line bg-panel/90 transition-[width] duration-200 ${sidebarOpen ? "w-52" : "w-12"} overflow-hidden`}
      >
        {/* Logo */}
        <div className={`flex h-11 flex-shrink-0 items-center gap-3 border-b border-line ${sidebarOpen ? "px-4" : "justify-center"}`}>
          <svg width="20" height="20" viewBox="0 0 26 26" aria-hidden className="flex-shrink-0 text-accent">
            <path d="M13 2C13 2 4 12 4 17a9 9 0 0 0 18 0C22 12 13 2 13 2Z" fill="none" stroke="currentColor" strokeWidth="1.75" />
            <path d="M8 17h3l2-4 2 7 2-3h2" fill="none" stroke="currentColor" strokeWidth="1.5" />
          </svg>
          {sidebarOpen && (
            <div className="min-w-0">
              <div className="whitespace-nowrap font-mono text-[13px] font-semibold tracking-[0.04em] text-fg">AquaScope</div>
              <div className="whitespace-nowrap font-mono text-[8px] uppercase tracking-[0.2em] text-dim/60">{t("header.waterNetworkIntelligence")}</div>
            </div>
          )}
        </div>

        {/* Nav items */}
        <div className="flex-1 overflow-y-auto py-1">
          {navWithGroups.map((item) => (
            <div key={item.id}>
              {item.showGroup && sidebarOpen && (
                <div className="mb-0.5 mt-3 px-4 font-mono text-[8px] uppercase tracking-[0.22em] text-dim/40">
                  {t(`nav.groups.${item.group}`)}
                </div>
              )}
              {item.showGroup && !sidebarOpen && (
                <div className="mx-2 mt-2 border-t border-line/40" />
              )}
              <button
                onClick={() => (item.id === "city" ? router.push("/network") : setPage(item.id))}
                title={!sidebarOpen ? t(item.labelKey) : undefined}
                aria-label={t(item.labelKey)}
                aria-current={page === item.id ? "page" : undefined}
                className={`relative flex w-full items-center gap-2.5 ${sidebarOpen ? "px-4 py-2" : "justify-center py-2.5"} text-left transition-colors ${
                  page === item.id ? "text-accent" : "text-dim hover:text-fg"
                }`}
              >
                {page === item.id && <span className="absolute left-0 top-0 h-full w-0.5 bg-accent" />}
                {page === item.id && <span className="absolute inset-0 bg-accent/[0.07]" />}
                <span className="relative flex-shrink-0">{item.icon}</span>
                {sidebarOpen && (
                  <span className="relative truncate font-mono text-[11px] tracking-[0.02em]">{t(item.labelKey)}</span>
                )}
                {sidebarOpen && item.id === "diagnosis" && alertCount > 0 && (
                  <span className="relative ml-auto flex h-4 min-w-4 items-center justify-center bg-bad px-1 font-mono text-[8px] font-bold text-ink">
                    {alertCount}
                  </span>
                )}
              </button>
            </div>
          ))}
        </div>

        {/* System status */}
        {sidebarOpen && (
          <div className="border-t border-line px-4 py-2.5">
            <div className="flex items-center gap-1.5 font-mono text-[9px] uppercase tracking-[0.14em]">
              <span className={`h-1.5 w-1.5 flex-shrink-0 ${s.health?.status === "ok" ? "bg-ok" : "bg-warn status-blink"}`} />
              <span className="text-dim/70">
                {s.health?.status === "ok" ? t("header.nominal") : s.health ? `${t("header.backend")} ${s.health.status}` : t("header.connecting")}
              </span>
            </div>
            {s.health?.selected_approach && (
              <div className="mt-0.5 font-mono text-[9px] text-dim/40">model: {s.health.selected_approach}</div>
            )}
          </div>
        )}

        {/* Collapse toggle */}
        <button
          onClick={() => setSidebarOpen((v) => !v)}
          aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
          className={`flex h-8 flex-shrink-0 items-center border-t border-line text-dim/40 transition-colors hover:text-dim ${sidebarOpen ? "justify-end gap-1.5 px-3" : "justify-center"}`}
        >
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d={sidebarOpen ? "M15 18l-6-6 6-6" : "M9 18l6-6-6-6"} />
          </svg>
        </button>
      </nav>

      {/* ── Main area ─────────────────────────────────────────────────────── */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">

        {/* Top header */}
        <header className="flex h-11 flex-shrink-0 items-center gap-0 border-b border-line bg-panel/90">
          <Link href="/" className="mx-3 rounded-md border border-line px-2.5 py-1 text-xs text-accent hover:border-accent/60 hidden sm:block" data-testid="back-to-dashboard">← AquaScope</Link>

          {/* Mobile: AquaScope branding */}
          <div className="flex h-full items-center gap-2 border-r border-line px-3 sm:hidden">
            <svg width="18" height="18" viewBox="0 0 26 26" aria-hidden className="flex-shrink-0 text-accent">
              <path d="M13 2C13 2 4 12 4 17a9 9 0 0 0 18 0C22 12 13 2 13 2Z" fill="none" stroke="currentColor" strokeWidth="1.75" />
              <path d="M8 17h3l2-4 2 7 2-3h2" fill="none" stroke="currentColor" strokeWidth="1.5" />
            </svg>
            <span className="font-mono text-[12px] font-semibold text-fg">AquaScope</span>
          </div>

          {/* Desktop: Network identity */}
          <div className="hidden sm:flex h-full items-center gap-3 border-r border-line px-4">
            <span className="font-mono text-[11px] font-semibold tracking-[0.06em] text-fg">
              {s.net?.network_id ?? "—"}
            </span>
            <span className="hidden font-mono text-[9px] uppercase tracking-[0.14em] text-dim/50 sm:block">
              EPANET · NET1
            </span>
          </div>

          {/* Network counts */}
          {s.net && (
            <div className="hidden items-center gap-4 border-r border-line px-4 xl:flex">
              {[
                { n: s.net.nodes.filter(n => n.type === "junction").length, u: t("header.junctions") },
                { n: s.net.links.filter(l => l.type === "pipe").length, u: t("header.pipes") },
                { n: s.net.sensors.pressure.length, u: t("header.sensors") },
              ].map(({ n, u }) => (
                <span key={u} className="font-mono text-[10px]">
                  <span className="text-fg">{n}</span>
                  <span className="ml-1 text-dim/50">{u}</span>
                </span>
              ))}
            </div>
          )}

          {/* Scenario + busy */}
          <div className="flex flex-1 items-center gap-4 overflow-hidden px-3 font-mono text-[10px]">
            {s.sid ? (
              <span className="truncate text-dim/70">
                <span className="hidden sm:inline">{t("header.scen")} </span>
                <span className="text-fg">{s.sid}</span>
              </span>
            ) : (
              <span className="text-dim/40 hidden sm:inline">{t("header.noScenario")}</span>
            )}
            {s.busy && (
              <span className="hidden sm:inline animate-pulse truncate text-dim/60">{s.busy}</span>
            )}
          </div>

          {/* Diagnosis status */}
          {st && <div className="hidden sm:block px-3"><Chip tone={st.tone}>{s.diag!.status.replace(/_/g, " ")}</Chip></div>}

          {/* Language switcher + voice */}
          <div className="flex h-full items-center border-l border-line px-2">
            <LanguageSwitcher />
          </div>

          {/* Backend status */}
          <div className="hidden sm:flex h-full items-center border-l border-line px-3">
            <StatusDot ok={s.health?.status === "ok"} label={s.health ? s.health.status : "—"} />
          </div>

          {/* Operator avatar */}
          <div className="flex h-full items-center gap-2 border-l border-line px-3">
            <span
              aria-label={t("header.operator")}
              className="flex h-6 w-6 flex-shrink-0 items-center justify-center bg-accent/15 font-mono text-[9px] font-bold text-accent"
            >
              OP
            </span>
            <span className="hidden font-mono text-[10px] text-dim/60 sm:block">{t("header.operator")}</span>
          </div>
        </header>

        {/* City alert banner */}
        {(cs.frame?.summary.active_alerts ?? 0) > 0 && (
          <div
            role="alert"
            aria-live="assertive"
            className="flex flex-shrink-0 items-center gap-2 bg-bad/10 px-4 py-1.5 text-xs text-bad"
          >
            <span className="text-base" aria-hidden>⚠️</span>
            <span className="font-semibold">{cs.frame!.summary.active_alerts} {t("city.alerts")}</span>
            <span className="text-bad/70">· {t("city.anomaly")}</span>
          </div>
        )}

        {/* Page content */}
        <main
          className={`flex-1 ${page === "city" ? "overflow-hidden" : "overflow-y-auto"} pb-14 sm:pb-0`}
          id="main-content"
        >
          {page === "city" ? (
            <div className="p-4 text-sm text-dim">The City network lives in the main dashboard: <Link href="/network" className="text-accent underline">open City Network</Link>.</div>
          ) : (
            <div className="p-3 sm:p-4 pb-10 view-enter">
              <ErrorBox error={
                s.bootError
                  ? t("errors.backendUnreachable", { error: s.bootError })
                  : null
              } />
              <ErrorBox error={s.error} />

              <ViewBoundary key={page}>
                {page === "overview" && (
                  <Overview s={s} hl={hl} cs={cs} go={goLegacy as Parameters<typeof Overview>[0]["go"]} onCityNetwork={() => router.push("/network")} />
                )}
                {page === "telemetry" && <TelemetryView s={s} />}
                {page === "network" && <Net1Explorer s={s} hl={hl} />}
                {page === "diagnosis" && (
                  <DiagnosisView s={s} go={goLegacy as Parameters<typeof DiagnosisView>[0]["go"]} />
                )}
                {page === "investigation" && <InvestigationView s={s} hl={hl} cs={cs} />}
                {page === "simulation" && (
                  <Experiments s={s} go={goLegacy as Parameters<typeof Experiments>[0]["go"]} />
                )}
                {page === "intervention" && <RemediationView key={s.sid ?? "none"} s={s} />}
                {page === "benchmark" && <BenchmarkView />}
                {page === "reports" && <EvidenceTimeline s={s} />}
                {page === "settings" && <SettingsView s={s} onReplayOnboarding={onReplayOnboarding} />}
              </ViewBoundary>
            </div>
          )}
        </main>

        {/* Footer (desktop only) */}
        <footer className="hidden sm:flex flex-shrink-0 border-t border-line px-4 py-1 font-mono text-[9px] uppercase tracking-[0.12em] text-dim/40">
          {t("footer")}
        </footer>
      </div>

      {/* ── Mobile bottom nav ─────────────────────────────────────────────── */}
      <MobileNav page={page} setPage={setPage} alertCount={alertCount} />
    </div>
  );
}

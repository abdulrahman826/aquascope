"use client";
import { useSession } from "@/lib/useSession";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError } from "./api";
import { city, type CDiagnosis, type CNetwork, type CSensor } from "./city";
import { useLive, type LiveStatus } from "./useLive";
import { useI18n } from "@/lib/i18n";
import type { Selection } from "@/components/city/CityMap";
import type { Tone } from "@/components/ui";

export const STATUS: Record<LiveStatus, { tone: Tone; label: string }> = {
  idle: { tone: "dim", label: "No scenario" }, connecting: { tone: "info", label: "Connecting" }, live: { tone: "ok", label: "Live" },
  stale: { tone: "warn", label: "Stale data" }, disconnected: { tone: "bad", label: "Disconnected" }, finished: { tone: "dim", label: "Record complete" },
};
export const clock = (ms: number | null) => (ms ? new Date(ms).toLocaleTimeString([], { hour12: false }) : "—");
const SID_KEY = "aquascope.city.session";
const INJ_KEY = "aquascope.city.injected";

type Live = ReturnType<typeof useLive>;
type Ctx = {
  net: CNetwork | null; cfg: CSensor[]; boot: string | null;
  sid: string | null; setSid: (s: string | null) => void;
  live: Live; diag: CDiagnosis | null; setDiag: (d: CDiagnosis | null) => void;
  sel: Selection; setSel: (s: Selection) => void; suspects: Suspects;
  injected: Suspects; setInjected: (i: { family: string; location: string } | null) => void; showInjected: boolean; setShowInjected: (b: boolean) => void;
};
const C = createContext<Ctx | null>(null);
export const useCity = () => {
  const c = useContext(C);
  if (!c) throw new Error("useCity outside CityProvider");
  return c;
};

/** One copy of the network, the configured sensors, the live session and the latest diagnosis for the whole dashboard:
 * moving between sections never restarts the stream or loses the scenario. */
export type Suspects = { links: string[]; top: string | null; sensors: string[]; nodes: string[]; zone: string | null; label: string };

export function CityProvider({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const [net, setNet] = useState<CNetwork | null>(null);
  const [cfg, setCfg] = useState<CSensor[]>([]);
  const [boot, setBoot] = useState<string | null>("Connecting to Core…");
  const [sid, setSidRaw] = useState<string | null>(null);
  const [sel, setSel] = useState<Selection>(null);
  const [diag, setDiag] = useState<CDiagnosis | null>(null);
  const [inj, setInjectedRaw] = useState<{ family: string; location: string } | null>(null);
  // Blinded by default: the facilitator's injected fault is shown only if an engineer/admin ticks the box (operators never see it).
  const { can } = useSession();
  const [wantInjected, setShowInjected] = useState(false);
  const showInjected = wantInjected && can("scenario:create");
  const setInjected = useCallback((i: { family: string; location: string } | null) => {
    setInjectedRaw(i);
    try { if (i) sessionStorage.setItem(INJ_KEY, JSON.stringify(i)); else sessionStorage.removeItem(INJ_KEY); } catch { /* storage unavailable */ }
  }, []);
  const setSid = useCallback((s: string | null) => {
    setSidRaw(s); setDiag(null); setSel(null); if (!s) setInjectedRaw(null);
    try { if (s) sessionStorage.setItem(SID_KEY, s); else sessionStorage.removeItem(SID_KEY); } catch { /* storage unavailable */ }
  }, []);
  const live = useLive(sid);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- restoring a browser-only value after hydration
    try { setSidRaw(sessionStorage.getItem(SID_KEY)); const j = sessionStorage.getItem(INJ_KEY); if (j) setInjectedRaw(JSON.parse(j)); } catch { /* storage unavailable */ }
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

  // The map shows Core's DIAGNOSIS (what it suspects), never the injected fault, which stays hidden from the operator view.
  const suspects = useMemo<Suspects>(() => {
    const loc = diag?.location, ids = loc?.candidates.map((c) => c.id) ?? [];
    const none: Suspects = { links: [], top: null, sensors: [], nodes: [], zone: null, label: "" };
    if (!loc || !ids.length || diag.family === "normal") return none;
    if (loc.kind === "pipe") return { ...none, links: ids.slice(0, 5), top: ids[0],
      label: t("pg.sus.leak", { a: ids[0], p: (100 * (loc.top_probability ?? 0)).toFixed(0), rest: ids.slice(1, 5).join(", ") }) };
    if (loc.kind === "pump") return { ...none, links: [ids[0]], top: ids[0], label: t("pg.sus.pump", { a: ids[0] }) };
    if (loc.kind === "sensor") return { ...none, sensors: [ids[0]], label: t("pg.sus.sensor", { a: ids[0] }) };
    if (loc.kind === "zone") return { ...none, zone: ids[0], label: t("pg.sus.zone", { a: ids[0] }) };
    return { ...none, nodes: [ids[0]], label: t("pg.sus.node", { a: ids[0] }) };
  }, [diag, t]);

  // Keep the diagnosis current without a click: once Core says a diagnosis is possible, ask again every ~2 simulated hours
  // (about 20 s on screen). One request at a time; a result for a replaced session is dropped.
  const due = !!live.frame?.diagnosis_available && (live.frame?.simulated_time_s ?? 0) >= (diag ? diag.diagnosis_time.hours * 3600 : -Infinity) + 7200;
  useEffect(() => {
    if (!sid || !due) return;
    let alive = true;      // a result for a replaced session (effect cleanup) is dropped
    city.diagnose(sid).then((r) => { if (alive) setDiag(r); }).catch(() => { /* the Diagnosis button shows errors */ });
    return () => { alive = false; };
  }, [sid, due]);
  // The facilitator's own input from the Scenario lab (what was injected). Drawn in red and labelled; never comes from Core's operator API.
  const injected = useMemo<Suspects>(() => {
    const none: Suspects = { links: [], top: null, sensors: [], nodes: [], zone: null, label: "" };
    if (!inj || !showInjected) return none;
    const { family: f, location: l } = inj, label = t("pg.sus.inj", { f: t(`diag.${f}`).toLowerCase(), l });
    if (f === "leak" || f === "pump") return { ...none, links: [l], top: l, label };
    if (f === "sensor") return { ...none, sensors: [l], label };
    return /^[ABC]$/.test(l) ? { ...none, zone: l, label } : { ...none, nodes: [l], label };
  }, [inj, showInjected, t]);
  const v = useMemo(() => ({ net, cfg, boot, sid, setSid, live, diag, setDiag, sel, setSel, suspects, injected, setInjected, showInjected, setShowInjected }),
    [net, cfg, boot, sid, setSid, live, diag, sel, suspects, injected, setInjected, showInjected]);
  return <C.Provider value={v}>{children}</C.Provider>;
}

"use client";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { city, type Catalog } from "@/lib/city";
import { Button, Panel } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

const FAMILY_KEYS: [string, string][] = [["leak", "scenario.leak"], ["sensor", "scenario.sensor"], ["pump", "scenario.pump"], ["demand", "scenario.demand"], ["normal", "scenario.noFault"]];

/** Facilitator controls. The chosen fault is injected into the EPANET simulation; the operator view never shows it. */
export default function ScenarioPanel({ active, onStarted }: { active: boolean; onStarted: (sessionId: string, injected: { family: string; location: string } | null) => void }) {
  const { t } = useI18n();
  const [cat, setCat] = useState<Catalog | null>(null);
  const [fam, setFam] = useState("leak");
  const [subPick, setSub] = useState("abrupt_leak");
  const [locPick, setLoc] = useState("");
  const [sev, setSev] = useState(0.6);
  const [mm, setMm] = useState(0.05);
  const [seed, setSeed] = useState(1000);   // randomised after mount (Math.random() is not allowed during prerender)
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(true);   // hour 54: the fault is diagnosable and drawn at once; unticked, the stream needs ~5 min
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setSeed(1000 + Math.floor(Math.random() * 90000)); }, []);   // eslint-disable-line react-hooks/set-state-in-effect
  useEffect(() => { city.catalog().then(setCat).catch((e) => setErr(String(e.message ?? e))); }, []);

  const subs = fam === "normal" ? [] : cat?.families[fam] ?? [];
  const sub = fam === "normal" ? "normal" : subs.some((s) => s.event_class === subPick) ? subPick : subs[0]?.event_class ?? "";   // follows the family
  const locs = subs.find((s) => s.event_class === sub)?.locations ?? [];
  const loc = locs.includes(locPick) ? locPick : "";

  const start = async () => {
    if (active && !confirm) { setConfirm(true); return; }
    setBusy(true); setErr(null);
    try {
      const where = fam === "normal" ? "" : loc || (locs.length ? locs[seed % locs.length] : "");   // 'Random' is resolved here so the lab knows what it injected
      const sc = await city.createScenario({ event_class: sub, seed, severity: sev, mismatch: mm, location: where || null });
      const s = await city.startSession(sc.scenario_id, true, ready ? 216 : undefined);
      setConfirm(false); onStarted(s.session_id, where ? { family: fam, location: where } : null); setSeed((x) => x + 1);
    } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  const field = "w-full rounded-md border border-line bg-ink px-2 py-1.5 text-sm text-fg";
  return (
    <Panel title={t("scenario.title")}>
      <div className="space-y-3 text-sm">
        <div role="radiogroup" aria-label={t("scenario.faultFamily")} className="flex flex-wrap gap-1.5">
          {FAMILY_KEYS.map(([k, labelKey]) => (
            <button key={k} type="button" role="radio" aria-checked={fam === k} onClick={() => setFam(k)}
              className={`rounded-md border px-2.5 py-1 text-xs ${fam === k ? "border-accent bg-accent/10 text-accent" : "border-line text-dim hover:text-fg"}`}>{t(labelKey)}</button>))}
        </div>
        {subs.length > 0 && <>
          <label className="block"><span className="text-[11px] text-dim">{t("scenario.subtype")}</span>
            <select className={field} value={sub} onChange={(e) => { setSub(e.target.value); setLoc(""); }}>
              {subs.map((s) => <option key={s.event_class} value={s.event_class}>{s.event_class.replace(/_/g, " ")}</option>)}</select></label>
          <label className="block"><span className="text-[11px] text-dim">{t("scenario.location")}</span>
            <select className={field} value={loc} onChange={(e) => setLoc(e.target.value)}>
              <option value="">{t("scenario.randomLocation")}</option>{locs.map((l) => <option key={l} value={l}>{l}</option>)}</select></label>
          <label className="block"><span className="text-[11px] text-dim">{t("scenario.severity")} {sev.toFixed(2)}</span>
            <input type="range" min={0} max={1} step={0.05} value={sev} onChange={(e) => setSev(+e.target.value)} className="w-full accent-cyan-400" /></label>
        </>}
        <div className="grid grid-cols-2 gap-2">
          <label className="block"><span className="text-[11px] text-dim">{t("scenario.modelMismatch")}</span>
            <select className={field} value={mm} onChange={(e) => setMm(+e.target.value)}>{(cat?.mismatch_levels ?? [0, 0.05, 0.1]).map((m) => <option key={m} value={m}>{(m * 100).toFixed(0)} %</option>)}</select></label>
          <label className="block"><span className="text-[11px] text-dim">{t("scenario.seed")}</span>
            <input type="number" className={field} value={seed} min={0} onChange={(e) => setSeed(Math.max(0, +e.target.value | 0))} /></label>
        </div>
        <label className="flex items-center gap-2 text-xs text-dim">
          <input type="checkbox" checked={ready} onChange={(e) => setReady(e.target.checked)} className="accent-cyan-400" />
          Start at simulated hour 54 (diagnosis available immediately; the stream still updates every 10 s)
        </label>
        {confirm && <p role="alert" className="rounded-md border border-warn/40 bg-warn/10 px-3 py-2 text-xs text-warn">
          {t("scenario.confirmWarning")}</p>}
        <div className="flex gap-2">
          <Button onClick={start} disabled={busy || !cat}>{busy ? t("scenario.simulating") : confirm ? t("scenario.confirmReplace") : t("scenario.startScenario")}</Button>
          {confirm && <Button variant="ghost" onClick={() => setConfirm(false)}>{t("scenario.cancel")}</Button>}
        </div>
        {err && <p role="alert" className="text-xs text-bad">{err}</p>}
        <p className="text-[11px] text-dim">{t("scenario.info")}</p>
      </div>
    </Panel>
  );
}

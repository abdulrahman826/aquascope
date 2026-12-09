"use client";
import { useEffect, useState } from "react";
import { api, ApiError, type SewerFinding, type SewerHealth, type SewerInspection, type SewerQuality } from "@/lib/api";
import { Button, Chip, Empty, ErrorBox, Panel, type Tone } from "./ui";

const input = "w-full rounded-md border border-line bg-ink px-2 py-1.5 text-sm";
const STATUS_TONE: Record<string, Tone> = { DEFECT_CLASSES_PRESENT: "warn", NO_DEFECT_FOUND: "ok", AMBIGUOUS: "warn", ABSTAIN_QUALITY: "bad" };
const m = (e: unknown) => (e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
const blank = (inspection_id: string): SewerFinding => ({ inspection_id, asset_id: "", chainage_m: null, frame_index: null, observation: "",
  defect_code: null, image_quality: null, operator_id: null });

function readFile(f: File): Promise<string> {
  return new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(String(r.result)); r.onerror = () => rej(r.error); r.readAsDataURL(f); });
}

/** Domain B: manual sewer inspection review. Separate from drinking water; never unlocks anything. */
export default function SewerWorkspace() {
  const [health, setHealth] = useState<SewerHealth | null>(null);
  const [off, setOff] = useState<string | null>(null);
  const [f, setF] = useState<SewerFinding>(blank("INS-001"));
  const [q, setQ] = useState<SewerQuality | null>(null);
  const [inspState, setInsp] = useState<{ of: string; data: SewerInspection | null } | null>(null);
  const [tick, setTick] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (p: Partial<SewerFinding>) => setF((x) => ({ ...x, ...p }));

  useEffect(() => {
    api.sewerHealth().then(setHealth, (e) => setOff(e instanceof ApiError && e.status === 404
      ? "The sewer workspace is switched off in this backend. Start the backend with AQUASCOPE_SEWER=1 to enable it."
      : m(e)));
  }, []);

  const id = f.inspection_id.trim();
  useEffect(() => {
    if (!health || !id) return;
    let alive = true;
    const t = setTimeout(() => api.sewerInspection(id).then((d) => { if (alive) setInsp({ of: id, data: d }); }, (e) => {
      if (!alive) return;
      if (e instanceof ApiError && e.status === 404) setInsp({ of: id, data: null }); else setErr(m(e));
    }), 300);   // debounce typing in the inspection field
    return () => { alive = false; clearTimeout(t); };
  }, [health, id, tick]);
  const insp = inspState?.of === id ? inspState.data : null;

  const check = async (file: File | undefined) => {
    setQ(null); set({ image_quality: null });
    if (!file) return;
    setBusy(true); setErr(null);
    try { const r = await api.sewerQuality(await readFile(file)); setQ(r); set({ image_quality: r.image_quality }); }
    catch (e) { setErr(m(e)); } finally { setBusy(false); }
  };
  const submit = async () => {
    setBusy(true); setErr(null);
    try {
      await api.sewerAddFinding({ ...f, observation: f.observation.trim(), asset_id: f.asset_id.trim(), operator_id: f.operator_id?.trim() || null });
      setTick((t) => t + 1);
      setF((x) => ({ ...blank(x.inspection_id), asset_id: x.asset_id, chainage_m: x.chainage_m, frame_index: x.frame_index == null ? null : x.frame_index + 1 }));
      setQ(null);
    } catch (e) { setErr(m(e)); } finally { setBusy(false); }
  };

  if (off) return (
    <Panel title="Sewer inspection workspace"><div className="flex flex-col gap-2 text-sm"><Chip tone="dim">unavailable</Chip><p className="text-dim">{off}</p></div></Panel>);
  if (!health) return <Empty>Checking the sewer workspace…</Empty>;
  const ready = id && f.asset_id.trim() && f.observation.trim() && !busy;
  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-md border border-warn/40 bg-warn/10 px-3 py-2 text-xs text-warn">
        Separate domain. {health.scope} Mode: {health.mode}. Automatic classifier: {health.classifier}.
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_1.1fr]">
        <Panel title="Record a manual finding" right={<Chip tone="ok">manual-only</Chip>}>
          <ErrorBox error={err} />
          <form className="grid grid-cols-2 gap-3 text-sm" onSubmit={(e) => { e.preventDefault(); if (ready) submit(); }}>
            <label className="flex flex-col gap-1"><span className="text-xs text-dim">Inspection ID</span>
              <input className={input} value={f.inspection_id} maxLength={100} onChange={(e) => set({ inspection_id: e.target.value })} /></label>
            <label className="flex flex-col gap-1"><span className="text-xs text-dim">Asset (pipe) ID</span>
              <input className={input} value={f.asset_id} maxLength={100} onChange={(e) => set({ asset_id: e.target.value })} placeholder="e.g. SW-7" /></label>
            <label className="flex flex-col gap-1"><span className="text-xs text-dim">Chainage (m)</span>
              <input type="number" min={0} step={0.1} className={input} value={f.chainage_m ?? ""}
                onChange={(e) => set({ chainage_m: e.target.value === "" ? null : Math.max(0, Number(e.target.value)) })} /></label>
            <label className="flex flex-col gap-1"><span className="text-xs text-dim">Frame index</span>
              <input type="number" min={0} step={1} className={input} value={f.frame_index ?? ""}
                onChange={(e) => set({ frame_index: e.target.value === "" ? null : Math.max(0, Math.floor(Number(e.target.value))) })} /></label>
            <label className="col-span-2 flex flex-col gap-1"><span className="text-xs text-dim">Visible defect</span>
              <select className={input} value={f.defect_code ?? ""} onChange={(e) => set({ defect_code: e.target.value || null })}>
                <option value="">not classified</option>
                {health.defect_codes.map((c) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
              </select></label>
            <label className="col-span-2 flex flex-col gap-1"><span className="text-xs text-dim">Observation</span>
              <textarea className={input} rows={2} maxLength={2000} value={f.observation} onChange={(e) => set({ observation: e.target.value })}
                placeholder="What is visible (no personal data)" /></label>
            <label className="col-span-2 flex flex-col gap-1"><span className="text-xs text-dim">Image (optional): quality check only, the image is not stored</span>
              <input type="file" accept="image/png,image/jpeg" className="text-xs" onChange={(e) => check(e.target.files?.[0])} /></label>
            {q && <div className="col-span-2 text-xs">
              <Chip tone={q.status === "OK" ? "ok" : "bad"}>{q.status}</Chip>{" "}
              {q.reasons.length ? q.reasons.join(", ") : "passed every check"} · brightness {q.metrics.brightness}, contrast {q.metrics.contrast}, sharpness {q.metrics.sharpness}
              <div className="mt-1 text-[11px] text-dim">{q.note}{q.status !== "OK" && " This finding will be excluded from the inspection summary."}</div>
            </div>}
            <label className="flex flex-col gap-1"><span className="text-xs text-dim">Inspector ID (stored as pseudonym)</span>
              <input className={input} value={f.operator_id ?? ""} maxLength={100} onChange={(e) => set({ operator_id: e.target.value || null })} /></label>
            <div className="flex items-end"><Button type="submit" disabled={!ready}>{busy ? "Working…" : "Save finding"}</Button></div>
          </form>
        </Panel>
        <Panel title={`Inspection summary · ${f.inspection_id || "—"}`}>
          {!insp ? <Empty>No findings recorded for this inspection yet.</Empty> : (
            <div className="flex flex-col gap-3 text-sm">
              <div className="flex flex-wrap items-center gap-2"><Chip tone={STATUS_TONE[insp.status] ?? "dim"}>{insp.status.replace(/_/g, " ")}</Chip><span className="text-xs">{insp.reason}</span></div>
              <table className="w-full text-xs">
                <thead className="text-left text-[10px] uppercase tracking-wider text-dim"><tr><th className="py-1">Asset</th><th>Defect</th><th>Chainage</th><th>Findings merged</th><th>Note</th></tr></thead>
                <tbody>{insp.observations.map((o, i) => (
                  <tr key={i} className="border-t border-line"><td className="py-1 font-mono">{o.asset_id}</td><td>{o.defect_code ?? "not classified"}</td>
                    <td className="font-mono">{o.start_m == null ? "—" : o.start_m === o.end_m ? `${o.start_m} m` : `${o.start_m}–${o.end_m} m`}</td>
                    <td className="font-mono">{o.n_findings}</td><td className="text-dim">{o.observation}</td></tr>))}</tbody>
              </table>
              <p className="text-[11px] text-dim">{insp.n_findings} finding(s) recorded, {insp.n_quality_abstained} excluded by the quality gate. Consecutive findings of the same
                defect within 1 m (or adjacent frames) count as one observation.</p>
              <div className="flex flex-wrap gap-2">{insp.labels.map((l) => <Chip key={l} tone="dim">{l}</Chip>)}</div>
            </div>)}
        </Panel>
      </div>
    </div>
  );
}

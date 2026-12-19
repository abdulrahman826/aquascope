"use client";
import { useState } from "react";
import { ApiError } from "@/lib/api";
import { city, type CDiagnosis } from "@/lib/city";
import { Button, Chip, Panel, ProbBar, Spinner, type Tone } from "@/components/ui";

const ACTION: Record<string, { tone: Tone; label: string }> = {
  "ACT-NOW": { tone: "bad", label: "ACT NOW" }, INVESTIGATE: { tone: "warn", label: "INVESTIGATE" },
  ABSTAIN: { tone: "dim", label: "ABSTAIN" }, NO_ACTION: { tone: "ok", label: "NO ACTION" },
};
const STATE: Record<string, string> = { confident: "Experts agree", models_disagree: "Models disagree", low_confidence: "Low confidence", insufficient_data: "Insufficient data" };
const FAMILY: Record<string, string> = { leak: "Leak", sensor: "Sensor fault", pump: "Pump problem", demand: "Demand change", normal: "Normal operation" };

export default function DiagnosisPanel({ sessionId, available, hours, onResult, initial = null }: {
  sessionId: string | null; available: boolean; hours: number; onResult: (d: CDiagnosis | null) => void; initial?: CDiagnosis | null;
}) {
  const d = initial;                 // the latest diagnosis lives in the dashboard context (auto-refreshed or from the button)
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

  const run = async () => {
    if (!sessionId) return;
    setBusy(true); setErr(null);
    try { const r = await city.diagnose(sessionId); onResult(r); }
    catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); }
    finally { setBusy(false); }
  };
  const act = d ? ACTION[d.recommendation.action] ?? ACTION.ABSTAIN : null;
  const top = d?.location?.candidates[0];

  return (
    <Panel title="Diagnosis" right={<Button onClick={run} disabled={!sessionId || busy}>{busy ? "Diagnosing…" : d ? "Diagnose again" : "Diagnose now"}</Button>}>
      {!sessionId && <p className="text-sm text-dim">Start a scenario to monitor the network.</p>}
      {sessionId && !d && !busy && !err && (
        <p className="text-sm text-dim">
          {available
            ? "Enough data has arrived. Run a diagnosis on the readings so far."
            : `Running early diagnosis (hour ${Math.floor(hours)} of ${54}). Results improve as more data arrives — run again later for higher confidence.`}
        </p>)}
      {busy && <Spinner label="Fusing physics, Random Forest and GNN+GRU…" />}
      {err && <p role="alert" className="text-sm text-bad">{err}</p>}
      {d && act && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-lg font-semibold">{FAMILY[d.family] ?? d.family}{d.family !== "normal" && <span className="ml-2 text-xs font-normal text-dim">{d.subtype.replace(/_/g, " ")}</span>}</div>
              {top && <div className="text-xs text-dim">Suspected {d.location!.kind}: <span className="font-mono text-fg">{top.id}</span>
                {d.location!.candidates[1] && <> · next <span className="font-mono">{d.location!.candidates.slice(1, 5).map((c) => c.id).join(", ")}</span></>}
                {d.location!.kind === "pipe" && d.location!.top_probability != null && <span className="block text-warn">Top pipe probability {(100 * d.location!.top_probability).toFixed(0)} %: treat the pipes as a search area, not a single answer.</span>}</div>}
            </div>
            <div className="flex flex-col items-end gap-1"><Chip tone={act.tone}>{act.label}</Chip>
              <Chip tone={d.uncertainty.state === "confident" ? "ok" : d.uncertainty.state === "insufficient_data" ? "bad" : "warn"}>{STATE[d.uncertainty.state] ?? d.uncertainty.state}</Chip></div>
          </div>
          <div>
            <div className="mb-1 flex justify-between text-xs"><span className="text-dim">Fused family confidence</span><span className="font-mono">{d.confidence.percent.toFixed(1)} %</span></div>
            <ProbBar value={d.confidence.percent / 100} tone={d.uncertainty.state === "confident" ? "ok" : "warn"} />
            <div className="mt-1 text-[11px] text-dim">{d.uncertainty.state === "confident" ? "Experts agree; calibrated on validation scenarios."
              : "The percentage alone is not enough here: see the uncertainty state above and each model's answer under details."}</div>
          </div>
          <p className="text-sm">{d.recommendation.reason}{d.recommendation.next_step ? ` ${d.recommendation.next_step}` : ""}
            <span className="block text-[11px] text-dim">Operator confirmation is required before any action.</span></p>
          <div>
            <h3 className="mb-1 text-[10px] uppercase tracking-[0.12em] text-dim">Evidence</h3>
            <ul className="space-y-1.5 text-[13px]">
              {d.evidence.slice(0, 4).map((e, i) => <li key={i} className="flex gap-2"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" /><span>{e.text}</span></li>)}
            </ul>
          </div>
          <button type="button" className="text-xs text-accent underline-offset-2 hover:underline" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            {open ? "Hide details" : "Show details: models, alternatives, all evidence"}</button>
          {open && (
            <div className="space-y-3 border-t border-line pt-3 text-xs">
              <table className="w-full"><thead><tr className="text-left text-dim"><th className="py-1 font-normal">Model</th><th className="font-normal">Says</th><th className="text-right font-normal">Conf.</th></tr></thead>
                <tbody>{d.models.map((m) => <tr key={m.id} className="border-t border-line/60"><td className="py-1 font-mono">{m.id}</td>
                  <td>{FAMILY[m.family] ?? m.family}</td><td className="text-right font-mono">{(100 * m.family_confidence).toFixed(0)} %</td></tr>)}</tbody></table>
              {d.alternatives.length > 0 && <div><span className="text-dim">Alternatives: </span>{d.alternatives.map((a) => `${FAMILY[a.family] ?? a.family} ${(100 * a.probability).toFixed(0)} %`).join(", ")}</div>}
              {d.evidence.slice(4).map((e, i) => <div key={i} className="text-dim">{e.text}</div>)}
              <div className="text-dim">Diagnosed at simulated hour {d.diagnosis_time.hours.toFixed(0)} · {d.latency_ms.toFixed(0)} ms · {d.confidence.method}</div>
            </div>)}
        </div>)}
    </Panel>
  );
}

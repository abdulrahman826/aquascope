"use client";
import { useState } from "react";
import { ApiError } from "@/lib/api";
import { city, type CDiagnosis } from "@/lib/city";
import { Button, Chip, Panel, ProbBar, Spinner, type Tone } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

const ACTION_TONE: Record<string, Tone> = {
  "ACT-NOW": "bad", INVESTIGATE: "warn", ABSTAIN: "dim", NO_ACTION: "ok",
};

export default function DiagnosisPanel({ sessionId, available, hours, onResult, initial = null }: {
  sessionId: string | null; available: boolean; hours: number; onResult: (d: CDiagnosis | null) => void; initial?: CDiagnosis | null;
}) {
  const { t } = useI18n();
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

  const actTone = d ? ACTION_TONE[d.recommendation.action] ?? ACTION_TONE.ABSTAIN : null;
  // Map action key → i18n: "ACT-NOW" → diag.ACT_NOW etc.
  const actLabel = d ? t(`diag.${d.recommendation.action.replace(/-/g, "_")}`) : null;
  const famLabel = (k: string) => t(`diag.${k}`) || k;
  const stateLabel = (k: string) => t(`status.${k}`) || k;
  const top = d?.location?.candidates[0];

  return (
    <Panel title={t("diag.title")} right={<Button onClick={run} disabled={!sessionId || busy}>{busy ? t("diag.diagnosing") : d ? t("diag.diagnoseAgain") : t("diag.diagnoseNow")}</Button>}>
      {!sessionId && <p className="text-sm text-dim">{t("diag.startFirst")}</p>}
      {sessionId && !d && !busy && !err && (
        <p className="text-sm text-dim">
          {available
            ? t("diag.enoughData")
            : t("diag.earlyDiag", { h: String(Math.floor(hours)), max: "54" })}
        </p>)}
      {busy && <Spinner label={t("diag.fusing")} />}
      {err && <p role="alert" className="text-sm text-bad">{err}</p>}
      {d && actTone && actLabel && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-lg font-semibold">{famLabel(d.family)}{d.family !== "normal" && <span className="ml-2 text-xs font-normal text-dim">{d.subtype.replace(/_/g, " ")}</span>}</div>
              {top && <div className="text-xs text-dim">{t("diag.suspected")} {d.location!.kind}: <span className="font-mono text-fg">{top.id}</span>
                {d.location!.candidates[1] && <> · {t("diag.next")} <span className="font-mono">{d.location!.candidates.slice(1, 5).map((c) => c.id).join(", ")}</span></>}
                {d.location!.kind === "pipe" && d.location!.top_probability != null && <span className="block text-warn">Top pipe probability {(100 * d.location!.top_probability).toFixed(0)} %: treat the pipes as a search area, not a single answer.</span>}</div>}
            </div>
            <div className="flex flex-col items-end gap-1"><Chip tone={actTone}>{actLabel}</Chip>
              <Chip tone={d.uncertainty.state === "confident" ? "ok" : d.uncertainty.state === "insufficient_data" ? "bad" : "warn"}>{stateLabel(d.uncertainty.state)}</Chip></div>
          </div>
          <div>
            <div className="mb-1 flex justify-between text-xs"><span className="text-dim">{t("diag.fusedConf")}</span><span className="font-mono">{d.confidence.percent.toFixed(1)} %</span></div>
            <ProbBar value={d.confidence.percent / 100} tone={d.uncertainty.state === "confident" ? "ok" : "warn"} />
            <div className="mt-1 text-[11px] text-dim">{d.uncertainty.state === "confident" ? t("diag.experts_agree") : t("diag.uncertain")}</div>
          </div>
          <p className="text-sm">{d.recommendation.reason}{d.recommendation.next_step ? ` ${d.recommendation.next_step}` : ""}
            <span className="block text-[11px] text-dim">{t("diag.operatorConfirm")}</span></p>
          <div>
            <h3 className="mb-1 text-[10px] uppercase tracking-[0.12em] text-dim">{t("diag.evidence")}</h3>
            <ul className="space-y-1.5 text-[13px]">
              {d.evidence.slice(0, 4).map((e, i) => <li key={i} className="flex gap-2"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" /><span>{e.text}</span></li>)}
            </ul>
          </div>
          <button type="button" className="text-xs text-accent underline-offset-2 hover:underline" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            {open ? t("diag.hideDetails") : t("diag.showDetails")}</button>
          {open && (
            <div className="space-y-3 border-t border-line pt-3 text-xs">
              <table className="w-full"><thead><tr className="text-left text-dim"><th className="py-1 font-normal">{t("diag.model")}</th><th className="font-normal">{t("diag.says")}</th><th className="text-right font-normal">{t("diag.conf")}</th></tr></thead>
                <tbody>{d.models.map((m) => <tr key={m.id} className="border-t border-line/60"><td className="py-1 font-mono">{m.id}</td>
                  <td>{famLabel(m.family)}</td><td className="text-right font-mono">{(100 * m.family_confidence).toFixed(0)} %</td></tr>)}</tbody></table>
              {d.alternatives.length > 0 && <div><span className="text-dim">{t("diag.alternatives")}: </span>{d.alternatives.map((a) => `${famLabel(a.family)} ${(100 * a.probability).toFixed(0)} %`).join(", ")}</div>}
              {d.evidence.slice(4).map((e, i) => <div key={i} className="text-dim">{e.text}</div>)}
              <div className="text-dim">{t("diag.diagAt")} {d.diagnosis_time.hours.toFixed(0)} · {d.latency_ms.toFixed(0)} {t("diag.latency")} · {d.confidence.method}</div>
            </div>)}
        </div>)}
    </Panel>
  );
}

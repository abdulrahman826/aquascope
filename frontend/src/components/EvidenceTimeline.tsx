"use client";
import { useEffect, useState } from "react";
import type { AppState } from "@/app/net1/page";
import { api, ApiError, type EvidenceRec, type Timeline, NET1_PRESSURE_UNIT as PU } from "@/lib/api";
import { Button, Chip, Empty, ErrorBox, Panel, type Tone } from "./ui";

const ORIGIN: Record<EvidenceRec["origin"], { tone: Tone; label: string }> = {
  simulated: { tone: "info", label: "simulated" },
  model_generated: { tone: "warn", label: "model-generated" },
  manual: { tone: "ok", label: "manual" },
  measured: { tone: "text", label: "measured" },
};
const KIND: Record<string, string> = {
  scenario_run: "Scenario simulated", diagnosis: "Diagnosis", investigation_recommendation: "Measurement recommendation",
  gauge_reading: "Gauge reading", confirmation: "Confirmation decision", remediation_plan: "Remediation plan",
  verification: "Verification on the true network", manual_finding: "Manual finding",
};

function summary(r: EvidenceRec): string {
  const p = r.payload as Record<string, unknown>;
  const v = (k: string) => (p[k] == null ? "—" : String(p[k]));
  switch (r.kind) {
    case "scenario_run": return `${v("event_class")} · location ${v("location")} · mismatch ${Number(p.mismatch ?? 0) * 100}%`;
    case "diagnosis": return `${v("status")} · top: ${v("top_event_class")} (${Number(p.top_probability ?? 0).toFixed(2)}) · ${v("approach")}`;
    case "investigation_recommendation": return `${String(p.route ?? "").endsWith("/v2") ? "v2 (experimental)" : "v1"} · recommended J-${v("recommended_node")}`;
    case "gauge_reading": return `J-${v("node")}: ${v("reading_m")} ${PU} → ${v("resolved_event_class")} ${v("resolved_location")}`;
    case "confirmation": return `${v("status")} · ${v("event_class")} ${v("location")} · actions unlocked: ${v("hydraulic_interventions_unlocked")}`;
    case "remediation_plan": return `${v("recommendation_kind")} ${v("recommendation_target")}`;
    case "verification": return `matched truth: ${v("diagnosis_matched_truth")} · leak stopped: ${v("leak_stopped")}`;
    default: return Object.entries(p).filter(([k]) => k !== "route" && k !== "response_sha256").map(([k, x]) => `${k}=${x}`).join(" · ");
  }
}

export default function EvidenceTimeline({ s }: { s: AppState }) {
  const [tl, setTl] = useState<{ of: string; data: Timeline } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const sid = s.sid;
  // re-read whenever the scenario's state moves on (diagnosis, investigation, reading) or on demand
  const key = `${sid}|${s.diag?.approach}|${s.inv?.recommended_node}|${s.meas?.node}|${tick}`;
  useEffect(() => {
    if (!sid) return;
    let alive = true;
    api.audit(sid).then((d) => { if (alive) { setTl({ of: sid, data: d }); setErr(null); } },
      (e) => { if (alive) setErr(e instanceof ApiError ? e.message : String(e)); });
    return () => { alive = false; };
  }, [key, sid]);

  if (!sid) return <Empty>Run or open a scenario first; its evidence trail appears here.</Empty>;
  const data = tl?.of === sid ? tl.data : null;
  return (
    <Panel title={`Evidence timeline · ${sid}`} right={<Button variant="ghost" onClick={() => setTick((t) => t + 1)}>Refresh</Button>}>
      <ErrorBox error={err} />
      {!data ? <p className="text-sm text-dim">Loading…</p> : data.records.length === 0 ? (
        <Empty>No evidence recorded for this scenario yet. Records are written for scenarios run in this backend session.</Empty>
      ) : (
        <ol className="flex flex-col gap-2">
          {data.records.map((r, i) => (
            <li key={r.evidence_id} className="rounded-md border border-line p-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-dim">{i + 1}.</span>
                <span className="text-sm">{KIND[r.kind] ?? r.kind}</span>
                <Chip tone={ORIGIN[r.origin].tone}>{ORIGIN[r.origin].label}</Chip>
                {r.operator_ref && <Chip tone="dim">operator {r.operator_ref}</Chip>}
                <span className="ml-auto font-mono text-[10px] text-dim">{new Date(r.created_at).toLocaleTimeString()}</span>
              </div>
              <div className="mt-1 font-mono">{summary(r)}</div>
              <div className="mt-1 text-[11px] text-dim">{r.limitations.join(" ")}</div>
            </li>))}
        </ol>)}
      {data && <p className="mt-3 text-[11px] text-dim">Append-only log. Origin says where each item came from; nothing here is a real field measurement.
        {data.corrupt_lines > 0 && ` ${data.corrupt_lines} unreadable log line(s) skipped.`} Retention: {data.retention_policy}</p>}
    </Panel>
  );
}

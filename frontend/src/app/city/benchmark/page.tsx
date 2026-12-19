"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { city } from "@/lib/city";
import { Chip, Empty, ErrorBox, Panel, Spinner, Stat, type Tone } from "@/components/ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Ev = Record<string, any>;
const pct = (x: number | null | undefined, d = 1) => (x == null ? "—" : `${(100 * x).toFixed(d)}%`);
const NAMES: Record<string, string> = { physics: "Physics (digital-twin fit)", random_forest: "Random Forest", hybrid: "Hybrid stacker", gnn_gru: "GNN + GRU", gnn_only: "GNN only", gru_only: "GRU only", fused: "Fused diagnosis", fused_physics_x_gnn_gru: "Physics × GNN+GRU (tested, not used)" };

function Ratio({ r }: { r?: { numerator: number; denominator: number; rate: number } }) {
  return r ? <span>{pct(r.rate)} <span className="text-dim">({r.numerator}/{r.denominator})</span></span> : <>—</>;
}

function Confusion({ m, labels }: { m: number[][]; labels: string[] }) {
  const max = Math.max(...m.flat(), 1);
  return (
    <div className="overflow-x-auto">
      <table className="text-[11px] border-collapse">
        <thead><tr><th className="p-1 text-dim text-left">true ↓ / predicted →</th>{labels.map((l) => <th key={l} className="p-1 text-dim font-normal [writing-mode:vertical-rl] rotate-180">{l}</th>)}</tr></thead>
        <tbody>{m.map((row, i) => (
          <tr key={i}><td className="p-1 pr-2 text-dim whitespace-nowrap">{labels[i]}</td>
            {row.map((v, j) => (
              <td key={j} title={`true ${labels[i]} → predicted ${labels[j]}: ${v}`} className="w-8 h-6 text-center border border-line"
                style={{ background: v ? `rgba(34,211,238,${(0.12 + 0.7 * v / max).toFixed(2)})` : "transparent", color: i === j ? "var(--fg)" : v ? "var(--bad)" : "var(--dim)" }}>{v || ""}</td>))}
          </tr>))}</tbody>
      </table>
    </div>
  );
}

export default function Benchmark() {
  const [split, setSplit] = useState<"test" | "val">("test");
  const [res, setRes] = useState<{ split: string; ev: Ev | null; err: string | null; missing: boolean } | null>(null);

  useEffect(() => {
    let live = true;
    city.evaluation(split).then((ev) => live && setRes({ split, ev, err: null, missing: false })).catch((e) => {
      if (live) setRes({ split, ev: null, err: e instanceof ApiError && e.status === 404 ? null : e instanceof Error ? e.message : String(e), missing: e instanceof ApiError && e.status === 404 });
    });
    return () => { live = false; };
  }, [split]);
  const cur = res?.split === split ? res : null;          // a result for the other split is never shown
  const ev = cur?.ev ?? null, err = cur?.err ?? null, missing = !!cur?.missing;

  const fused = ev?.approaches?.fused;
  const fam = fused?.family_4_faults_only, loc = ev?.leak_localisation?.methods;
  const locBest = loc ? loc[ev.leak_localisation.used_in_diagnosis ?? "physics"] : null;   // the ranking the diagnosis actually uses
  const ok = (v: boolean | undefined): Tone => (v === undefined ? "dim" : v ? "ok" : "bad");

  return (
    <div className="min-h-screen bg-ink text-fg">
      <header className="h-11 px-4 flex items-center gap-3 border-b border-line bg-panel">
        <Link href="/city" className="text-accent text-sm">← Operations</Link>
        <span className="text-sm font-medium">Benchmark · AquaScope City</span>
        <div className="ml-auto flex gap-1">
          {(["test", "val"] as const).map((s) => (
            <button key={s} onClick={() => setSplit(s)} className={`px-2 py-1 text-xs rounded border ${split === s ? "border-accent text-accent" : "border-line text-dim"}`}>
              {s === "test" ? "Held-out test" : "Validation (development)"}</button>))}
        </div>
      </header>
      <main className="p-4 space-y-4 max-w-6xl mx-auto">
        <div className="rounded border border-line bg-panel p-3 text-xs text-dim">
          <b className="text-fg">What this is.</b> A <Chip tone="info">synthetic benchmark</Chip> on held-out simulated scenarios (EPANET / EPyT-Flow) of the AquaScope City network, with
          held-out leak, sensor and demand locations. It is <b className="text-fg">not</b> a real field validation: no utility data was used and no field accuracy is claimed.
          Net1 is evaluated separately and is not mixed into these numbers.
        </div>
        {err && <ErrorBox error={err} />}
        {!ev && !err && !missing && <Spinner label="Loading evaluation…" />}
        {missing && <Empty>The {split === "test" ? "held-out test" : "validation"} evaluation has not been run. Run <code>python -m aquascope.city.evaluate --split {split}</code>.</Empty>}
        {ev && (<>
          <div className="text-xs text-dim">Evaluated {ev.evaluated_utc} · split <b className="text-fg">{ev.split}</b>{ev.split === "val" && " — used while developing; thresholds were fitted here, so it is optimistic"}</div>

          <Panel title="Acceptance criteria (this split)">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <Stat label="Fault-type accuracy (4 families)" tone={ok(fam && fam.accuracy >= 0.85)} value={pct(fam?.accuracy)} sub={`${fam?.correct}/${fam?.n} faults · target ≥ 85%`} />
              <Stat label="Leak within two nodes" tone={ok(locBest && locBest.within_2_hops.rate >= 0.7)} value={<Ratio r={locBest?.within_2_hops} />} sub={`target ≥ 70% · ranking: ${ev.leak_localisation.used_in_diagnosis ?? "physics"} · random ≈ ${pct(ev.leak_localisation.random_within_2 ?? null, 0)}`} />
              <Stat label="Held-out scenarios" tone={ok(ev.counts.evaluated_n >= 50)} value={ev.counts.evaluated_n} sub="target ≥ 50 independent" />
              <Stat label="12-class subtype accuracy" value={pct(fused?.subtype_12class?.accuracy)} sub={`macro-F1 ${fused?.subtype_12class?.macro_f1?.toFixed(3)}`} />
            </div>
          </Panel>

          <Panel title="Scenario counts">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
              <Stat label="Train / val / test" value={`${ev.counts.train} / ${ev.counts.validation} / ${ev.counts.test}`} sub={`${ev.counts.scenarios_total} total`} />
              <Stat label="Evaluated per family" value={Object.entries(ev.counts.evaluated_per_family).map(([k, v]) => `${k} ${v}`).join(" · ")} />
              <Stat label="Unique leak / sensor locations" value={`${ev.counts.unique_leak_locations[ev.split]} / ${ev.counts.unique_sensor_fault_locations[ev.split]}`} sub="in this split" />
              <Stat label="Pump / demand scenarios" value={`${ev.counts.pump_scenarios[ev.split]} / ${ev.counts.demand_scenarios[ev.split]}`} sub="in this split" />
            </div>
            <div className="text-[11px] text-dim mt-2">
              Leak pipes shared between test and train: {ev.counts.leak_test_pipes_in_train.length} · scenario seeds shared train↔test: {ev.counts.seed_overlap_between_splits}.
            </div>
          </Panel>

          <Panel title="Model comparison (12-class and 4-family fault accuracy)">
            <div className="overflow-x-auto"><table className="w-full text-xs">
              <thead className="text-dim text-left"><tr><th className="py-1">Approach</th><th>12-class acc.</th><th>macro-F1</th><th>ECE</th><th>4-family acc.</th><th>Abstention</th><th>Wrong when confident</th><th>Detection AUROC</th></tr></thead>
              <tbody>{Object.entries(ev.approaches).map(([k, a]: [string, any]) => (
                <tr key={k} className="border-t border-line"><td className="py-1">{NAMES[k] ?? k}</td>
                  <td>{pct(a.subtype_12class.accuracy)}</td><td>{a.subtype_12class.macro_f1.toFixed(3)}</td><td>{a.subtype_12class.ece.toFixed(3)}</td>
                  <td>{pct(a.family_4_faults_only.accuracy)}</td><td>{pct(a.subtype_12class.abstention_rate)}</td>
                  <td>{pct(a.subtype_12class.wrong_when_confident)}</td><td>{ev.detection?.[k]?.auroc?.toFixed(3) ?? "—"}</td></tr>))}</tbody>
            </table></div>
            {ev.approaches && Object.keys(ev.approaches).some((k) => ev.approaches[k]?.error) && <div className="text-xs text-bad mt-2">Some approaches failed to evaluate; see the raw JSON.</div>}
          </Panel>

          <Panel title="Leak localisation (denominator = leak scenarios only)">
            <div className="text-[11px] text-dim mb-2">{ev.leak_localisation.tolerance_definition} Random top-1 chance: {pct(ev.leak_localisation.random_top1)}.</div>
            <div className="overflow-x-auto"><table className="w-full text-xs">
              <thead className="text-dim text-left"><tr><th className="py-1">Method</th><th>Top-1 exact</th><th>Top-3 exact</th><th>≤1 hop</th><th>≤2 hops</th><th>Mean hops</th></tr></thead>
              <tbody>{Object.entries(loc ?? {}).map(([k, m]: [string, any]) => (
                <tr key={k} className="border-t border-line"><td className="py-1">{NAMES[k] ?? k.replaceAll("_", " ")}</td>
                  <td><Ratio r={m.top1} /></td><td><Ratio r={m.top3} /></td><td><Ratio r={m.within_1_hop} /></td><td><Ratio r={m.within_2_hops} /></td><td>{m.mean_hop_distance.toFixed(2)}</td></tr>))}</tbody>
            </table></div>
          </Panel>

          <Panel title="Fused diagnosis · 12-class confusion matrix">
            <Confusion m={fused.subtype_12class.confusion_matrix} labels={fused.subtype_12class.labels} />
          </Panel>

          <Panel title="Fused diagnosis · per-class precision / recall / F1">
            <div className="overflow-x-auto"><table className="w-full text-xs">
              <thead className="text-dim text-left"><tr><th className="py-1">Class</th><th>n</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead>
              <tbody>{Object.entries(fused.subtype_12class.per_class).map(([k, v]: [string, any]) => (
                <tr key={k} className="border-t border-line"><td className="py-1">{k}</td><td>{v.n}</td><td>{pct(v.precision)}</td><td>{pct(v.recall)}</td><td>{v.f1.toFixed(3)}</td></tr>))}</tbody>
            </table></div>
          </Panel>

          <Panel title="Runtime (CPU)">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <Stat label="Full diagnosis p50 / p95" value={`${ev.latency.full_diagnosis_with_gnn_gru_and_explanation.p50_ms.toFixed(0)} / ${ev.latency.full_diagnosis_with_gnn_gru_and_explanation.p95_ms.toFixed(0)} ms`} sub="incl. neural net + evidence" />
              <Stat label="Classical-only p50" value={`${ev.latency.classical_only.p50_ms.toFixed(0)} ms`} />
              <Stat label="Process memory" value={typeof ev.latency.process_rss_mb === "number" ? `${ev.latency.process_rss_mb.toFixed(0)} MB` : String(ev.latency.process_rss_mb)} />
              <Stat label="Hardware" value={ev.latency.hardware} />
            </div>
          </Panel>

          {ev.robustness_missing_sensors && (
            <Panel title="Robustness · family accuracy with randomly missing sensors">
              <div className="overflow-x-auto"><table className="w-full text-xs">
                <thead className="text-dim text-left"><tr><th className="py-1">Sensors removed</th>{Object.keys(Object.values(ev.robustness_missing_sensors)[0] as object).filter((k) => k !== "n").map((k) => <th key={k}>{NAMES[k] ?? k}</th>)}<th>n</th></tr></thead>
                <tbody>{Object.entries(ev.robustness_missing_sensors).map(([k, v]: [string, any]) => (
                  <tr key={k} className="border-t border-line"><td className="py-1">{k}</td>{Object.entries(v).filter(([a]) => a !== "n").map(([a, x]) => <td key={a}>{pct(x as number)}</td>)}<td>{v.n}</td></tr>))}</tbody>
              </table></div>
            </Panel>)}
        </>)}
      </main>
    </div>
  );
}

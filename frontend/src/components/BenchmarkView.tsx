"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fx, pct, type EvalResults } from "@/lib/api";
import { Button, Chip, Empty, ErrorBox, Panel, Spinner } from "./ui";
import V2Results from "./V2Results";

const AP = ["physics", "random_forest", "hybrid"] as const;
const AL: Record<string, string> = { physics: "A · Physics", random_forest: "B · Random Forest", hybrid: "C · Hybrid" };

// R2 acceptance targets from spec
const R2_TARGETS = [
  { label: "Fault classification accuracy", key: "accuracy", target: 0.85, fmt: (v: number) => pct(v) },
  { label: "Leak localisation top-3 (≈ within-two-nodes proxy)", key: "loc_top3_all", target: 0.70, fmt: (v: number) => pct(v) },
  { label: "Evaluation scenarios (held-out)", key: "n_test", target: 50, fmt: (v: number) => String(v) },
];

export default function BenchmarkView() {
  const [ev, setEv] = useState<EvalResults | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const poll = useCallback(async () => {
    try { setEv(await api.evalResults()); setErr(null); } catch (e) { setErr(String((e as Error).message)); }
  }, []);

  useEffect(() => { poll(); }, [poll]); // eslint-disable-line react-hooks/set-state-in-effect -- initial fetch

  useEffect(() => {
    if (!ev?.running) return;
    const t = setInterval(poll, 3000);
    return () => clearInterval(t);
  }, [ev?.running, poll]);

  const r = ev?.results;

  return (
    <div className="flex flex-col gap-4">
      {/* R2 acceptance targets — always shown first */}
      <Panel title="R2 acceptance targets">
        {!r ? (
          <Empty>No evaluation results. Run evaluation to populate this table.</Empty>
        ) : (
          <R2Targets r={r} />
        )}
      </Panel>

      <Panel
        title="Held-out evaluation"
        right={
          <div className="flex items-center gap-2">
            {ev?.running ? (
              <Spinner label={`running since ${ev.started}`} />
            ) : r ? (
              <span className="text-[11px] text-dim">generated {r.generated_at}</span>
            ) : null}
            <Button
              variant="ghost"
              disabled={!!ev?.running}
              onClick={async () => {
                try { await api.evalRun(); await poll(); } catch (e) { setErr((e as Error).message); }
              }}
            >
              Re-run evaluation
            </Button>
          </div>
        }
      >
        <ErrorBox error={err ?? ev?.error ?? null} />
        {!r ? (
          <Empty>No evaluation results yet. Click &ldquo;Re-run evaluation&rdquo; to start.</Empty>
        ) : (
          <EvalResults r={r} />
        )}
      </Panel>

      <V2Results />
    </div>
  );
}

function R2Targets({ r }: { r: any }) {
  const sel = r.selection?.selected;
  const acc = r.approaches?.[sel]?.overall?.accuracy ?? null;
  const locTop3 = r.localization?.by_mismatch?.all?.top3 ?? null;
  const nTest = r.dataset?.test ?? null;

  const rows = [
    { label: "Fault classification accuracy", target: 0.85, actual: acc, fmt: pct, unit: "", denominator: nTest },
    { label: "Leak localisation top-3 (within-two-nodes proxy for Net1)", target: 0.70, actual: locTop3, fmt: pct, unit: "", denominator: r.localization?.by_mismatch?.all?.n ?? null },
    { label: "Evaluation scenarios (held-out test set)", target: 50, actual: nTest, fmt: (v: number) => String(v), unit: "scenarios", denominator: null },
  ];

  return (
    <div className="flex flex-col gap-3">
      <p className="text-[11px] text-dim">
        Synthetic evaluation on held-out scenarios — not field-validated. &ldquo;Within two nodes&rdquo; uses graph-distance definition; top-3 shown as proxy (Net1 is a small network where top-3 ≈ two-hop radius).
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-[10px] uppercase tracking-wider text-dim">
            <tr>
              <th className="pb-2">Metric</th>
              <th className="pb-2 text-right">Target</th>
              <th className="pb-2 text-right">Achieved</th>
              <th className="pb-2 text-right">Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ label, target, actual, fmt, denominator }) => {
              const numericActual = actual as number | null;
              const met = numericActual != null && numericActual >= target;
              const status = numericActual == null ? "not-evaluated" : met ? "achieved" : "not-achieved";
              return (
                <tr key={label} className="border-t border-line">
                  <td className="py-2.5">{label}</td>
                  <td className="py-2.5 text-right font-mono text-dim">≥ {fmt(target)}</td>
                  <td className="py-2.5 text-right font-mono">
                    {numericActual == null ? "—" : (
                      <>
                        <span className={met ? "text-ok" : "text-bad"}>{fmt(numericActual)}</span>
                        {denominator != null && <span className="ml-1 text-[10px] text-dim">/ {denominator}</span>}
                      </>
                    )}
                  </td>
                  <td className="py-2.5 text-right">
                    {status === "not-evaluated" && <Chip tone="dim">not evaluated</Chip>}
                    {status === "achieved" && <Chip tone="ok">achieved</Chip>}
                    {status === "not-achieved" && <Chip tone="bad">not achieved</Chip>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function EvalResults({ r }: { r: any }) {
  const sel = r.selection;
  const classes: string[] = r.dataset.classes;
  const cm: number[][] = r.approaches[sel.selected].overall.confusion_matrix;
  const rc = AP.map((a) => r.approaches[a].overall.risk_coverage);
  const rcData = rc[0].map((_: any, i: number) => ({
    coverage: rc[0][i].coverage,
    physics: rc[0][i].risk,
    random_forest: rc[1][i].risk,
    hybrid: rc[2][i].risk,
  }));
  const loc = r.localization.by_mismatch;
  const det = r.detection;
  const inv = r.investigation;

  return (
    <div className="flex flex-col gap-5 text-sm">
      <p className="text-xs text-dim">
        {r.disclaimer} Test split: {r.dataset.test} scenarios (train {r.dataset.train}, validation {r.dataset.val}); leak/valve/demand test locations are never seen in training.
      </p>

      {/* Approach comparison */}
      <div>
        <h3 className="mb-2 text-[11px] uppercase tracking-wider text-dim">Model comparison</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-left text-[10px] uppercase tracking-wider text-dim">
              <tr>
                <th className="py-1">Model</th>
                <th>n</th><th>Accuracy</th><th>Macro-P</th><th>Macro-R</th><th>Macro-F1</th>
                <th>F1 @0%</th><th>F1 @5%</th><th>F1 @15%</th>
                <th>Brier</th><th>ECE</th><th>Coverage @thr</th><th>Selective risk</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {AP.map((a) => {
                const o = r.approaches[a].overall;
                const b = r.approaches[a].by_mismatch;
                return (
                  <tr key={a} className={`border-t border-line ${a === sel.selected ? "text-accent" : ""}`}>
                    <td className="py-1 font-sans">
                      {AL[a]} {a === sel.selected && <Chip tone="info">selected</Chip>}
                    </td>
                    <td>{o.n}</td>
                    <td>{pct(o.accuracy)}</td>
                    <td>{fx(o.macro_precision)}</td>
                    <td>{fx(o.macro_recall)}</td>
                    <td>{fx(o.macro_f1)}</td>
                    <td>{fx(b["0.0"].macro_f1)}</td>
                    <td>{fx(b["0.05"].macro_f1)}</td>
                    <td>{fx(b["0.15"].macro_f1)}</td>
                    <td>{fx(o.brier)}</td>
                    <td>{fx(o.ece)}</td>
                    <td>{pct(o.coverage_at_threshold)}</td>
                    <td>{o.selective_risk == null ? "N/A" : pct(o.selective_risk)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="mt-1 text-[11px] text-dim">
          Per mismatch level n = {Object.values(r.dataset.test_by_mismatch).join(" / ")}. Probabilities temperature-scaled on validation.
        </p>
      </div>

      {/* Selection rule */}
      <div className="rounded-md border border-line p-3 text-xs">
        <div className="mb-1 font-medium">
          Architecture selection: <span className="text-accent">{AL[sel.selected]}</span>
        </div>
        <div className="text-dim">{sel.rule}</div>
        <div className="mt-2 flex flex-wrap gap-2">
          {Object.entries(sel.checks).map(([k, v]) => (
            <Chip key={k} tone={v ? "ok" : "bad"}>{k}: {String(v)}</Chip>
          ))}
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Confusion matrix */}
        <div>
          <h3 className="mb-2 text-[11px] uppercase tracking-wider text-dim">
            Confusion matrix — {AL[sel.selected]} (rows = truth, cols = predicted)
          </h3>
          <div className="overflow-x-auto">
            <table className="font-mono text-[10px]">
              <thead>
                <tr>
                  <th />
                  {classes.map((c) => (
                    <th key={c} className="px-1 text-dim" title={c}>
                      {c.split("_").map((w) => w[0]).join("").toUpperCase()}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {cm.map((row, i) => {
                  const tot = row.reduce((a, b) => a + b, 0);
                  return (
                    <tr key={i}>
                      <td className="pr-2 text-right text-dim">{classes[i]}</td>
                      {row.map((v, j) => (
                        <td
                          key={j}
                          className="h-6 w-8 text-center"
                          style={{ background: `rgba(${i === j ? "34,211,238" : "248,113,113"},${tot ? (v / tot) * 0.8 : 0})` }}
                        >
                          {v || ""}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Risk-coverage */}
        <div>
          <h3 className="mb-2 text-[11px] uppercase tracking-wider text-dim">Risk–coverage curve (lower is better)</h3>
          <ResponsiveContainer width="100%" height={210}>
            <LineChart data={rcData} margin={{ left: 0, right: 8, top: 4 }}>
              <CartesianGrid stroke="#dde4ed" strokeDasharray="2 4" />
              <XAxis dataKey="coverage" type="number" domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} />
              <YAxis tickFormatter={(v) => `${Math.round(v * 100)}%`} width={44} />
              <Tooltip
                contentStyle={{ background: "#ffffff", border: "1px solid #dde4ed", borderRadius: 0, fontSize: 12, color: "#0d1117" }}
                formatter={(v) => pct(Number(v))}
                labelFormatter={(v) => `coverage ${pct(Number(v))}`}
              />
              <Legend />
              <Line dataKey="physics" name="Physics" stroke="#7c3aed" dot={false} isAnimationActive={false} />
              <Line dataKey="random_forest" name="Random Forest" stroke="#0369a1" dot={false} isAnimationActive={false} />
              <Line dataKey="hybrid" name="Hybrid" stroke="#d97706" dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Localisation + Detection + Investigation */}
      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded-md border border-line p-3 text-xs">
          <h3 className="mb-2 text-[11px] uppercase tracking-wider text-dim">Leak localisation (physics)</h3>
          <table className="w-full font-mono">
            <thead className="text-left text-dim">
              <tr><th>Mismatch</th><th>n</th><th>Top-1</th><th>Top-3</th><th>Mean dist</th></tr>
            </thead>
            <tbody>
              {["0.0", "0.05", "0.15", "all"].map((k) => loc[k] && (
                <tr key={k} className="border-t border-line">
                  <td>{k === "all" ? "all" : `${Number(k) * 100}%`}</td>
                  <td>{loc[k].n}</td>
                  <td>{pct(loc[k].top1)}</td>
                  <td>{pct(loc[k].top3)}</td>
                  <td>{fx(loc[k].mean_distance_m, 0)} m</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-1 text-dim">Random baseline: top-1 {pct(r.localization.random_baseline_top1)}, top-3 {pct(r.localization.random_baseline_top3)}.</p>
        </div>

        <div className="rounded-md border border-line p-3 text-xs">
          <h3 className="mb-2 text-[11px] uppercase tracking-wider text-dim">Detection (online)</h3>
          <dl className="grid grid-cols-2 gap-1 font-mono">
            <dt className="font-sans text-dim">False alarms / day</dt><dd>{fx(det.false_alarms_per_day, 2)} (n={det.n_normal})</dd>
            <dt className="font-sans text-dim">Detection rate</dt><dd>{pct(det.event_detection_rate)} (n={det.n_events})</dd>
            <dt className="font-sans text-dim">Median delay</dt><dd>{fx(det.median_detection_delay_h, 1)} h</dd>
            <dt className="font-sans text-dim">P90 delay</dt><dd>{fx(det.p90_detection_delay_h, 1)} h</dd>
            <dt className="font-sans text-dim">Latency p95</dt><dd>{fx(r.latency.p95_ms, 0)} ms (n={r.latency.n})</dd>
          </dl>
        </div>

        <div className="rounded-md border border-line p-3 text-xs">
          <h3 className="mb-2 text-[11px] uppercase tracking-wider text-dim">Active investigation vs random</h3>
          <dl className="grid grid-cols-2 gap-1 font-mono">
            <dt className="font-sans text-dim">Cases (n)</dt><dd>{inv.n_with_recommendation_and_truth_in_pair}</dd>
            <dt className="font-sans text-dim">Before reading</dt><dd>{pct(inv.accuracy_before_measurement)}</dd>
            <dt className="font-sans text-dim">Recommended node</dt><dd className="text-ok">{pct(inv.accuracy_recommended_node)}</dd>
            <dt className="font-sans text-dim">Random node</dt><dd>{pct(inv.accuracy_random_eligible_node)}</dd>
            <dt className="font-sans text-dim">No reliable loc.</dt><dd>{inv.n_truth_in_pair_but_no_reliable_location}</dd>
          </dl>
          <p className="mt-1 text-dim">{inv.definition}</p>
        </div>
      </div>
    </div>
  );
}

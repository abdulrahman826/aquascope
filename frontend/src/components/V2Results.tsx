"use client";
import { useEffect, useState } from "react";
import { api, ApiError, fx, type Rate, type V2Results as R } from "@/lib/api";
import { Chip, Empty, Panel } from "./ui";

const NAMES: Record<string, string> = {
  A0: "A0 · act on top diagnosis, no gate", A1: "A1 · gate only, never measure", A2: "A2 · v1 (primary)",
  A3: "A3 · random junction", A4: "A4 · largest predicted difference", A5: "A5 · v2 exactly as planned",
  A5g: "A5g · v2 gate-aware (experimental)", oracle: "Oracle (knows the truth)",
};
const frac = (r: Rate) => `${Math.round(r.numerator)}/${r.denominator}`;
const ci = (r: Rate) => (r.ci95 ? ` [${(100 * r.ci95[0]).toFixed(1)}, ${(100 * r.ci95[1]).toFixed(1)}]` : "");
const p = (r: Rate) => (r.value == null ? "N/A" : `${(100 * r.value).toFixed(1)}%`);

export default function V2Results() {
  const [r, setR] = useState<R | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [noise, setNoise] = useState("0.1");
  useEffect(() => { api.v2Results().then(setR, (e) => setErr(e instanceof ApiError ? e.message : String(e))); }, []);
  return (
    <Panel title="Measurement planning: v1 vs v2 vs baselines" right={<Chip tone="warn">experimental method</Chip>}>
      {err ? <Empty>{err}</Empty> : !r ? <p className="text-sm text-dim">Loading…</p> : (() => {
        const e = r.by_gauge_noise[noise] ?? Object.values(r.by_gauge_noise)[0];
        const g = e.gate_A5g, d = g.paired_resolved_difference;
        return (
          <div className="flex flex-col gap-3 text-sm">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-dim">Gauge noise:</span>
              {Object.keys(r.by_gauge_noise).sort().map((k) => (
                <button key={k} onClick={() => setNoise(k)} className={`rounded border px-2 py-0.5 font-mono ${k === noise ? "border-accent text-accent" : "border-line text-dim"}`}>{k} m</button>))}
              <span className="ml-auto text-dim">{e.n_scenarios} held-out scenarios ({r.split}), {e.n_errors} errors</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="text-left text-[10px] uppercase tracking-wider text-dim">
                  <tr><th className="py-1">System</th><th>Faults fixed [95% CI]</th><th>Wrong actions</th><th>Measured</th><th>Avg cost (u)</th><th>Wrong confirmations</th></tr>
                </thead>
                <tbody className="font-mono">
                  {Object.entries(e.systems).map(([k, s]) => (
                    <tr key={k} className={`border-t border-line ${k === "A2" ? "text-accent" : k === "A5g" ? "text-warn" : ""}`}>
                      <td className="py-1 font-sans">{NAMES[k] ?? k}</td>
                      <td>{frac(s.resolved_rate)} = {p(s.resolved_rate)}<span className="text-dim">{ci(s.resolved_rate)}</span></td>
                      <td className={s.wrong_location_or_class_action_rate.numerator > 0 ? "text-bad" : ""}>{frac(s.wrong_location_or_class_action_rate)}</td>
                      <td>{frac(s.measurement_rate)}</td><td>{fx(s.mean_measurement_cost.value, 2)}</td>
                      <td>{s.wrong_confirmation_rate.denominator ? frac(s.wrong_confirmation_rate) : "—"}</td>
                    </tr>))}
                </tbody>
              </table>
            </div>
            <div className="rounded-md border border-line p-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">Pre-registered demo gate (A5g vs A2):</span>
                <Chip tone={g.wrong_action_not_higher ? "ok" : "bad"}>wrong actions not higher: {String(g.wrong_action_not_higher)}</Chip>
                <Chip tone={g.resolved_higher ? "ok" : "bad"}>more faults fixed: {String(g.resolved_higher)}</Chip>
              </div>
              <p className="mt-1 text-dim">Paired difference in faults fixed: {d.difference == null ? "N/A" : `${(100 * d.difference).toFixed(1)} points`}
                {d.ci95 && ` (95% CI ${(100 * d.ci95[0]).toFixed(1)} to ${(100 * d.ci95[1]).toFixed(1)}, n = ${d.n})`}.
                {d.ci95 && d.ci95[0] <= 0 && d.ci95[1] >= 0 ? " The interval includes zero: no clear improvement, so v1 stays primary." : ""}</p>
            </div>
            {Object.keys(e.sensitivity).length > 0 && (
              <p className="text-[11px] text-dim">A5g sensitivity (faults fixed): {Object.entries(e.sensitivity).map(([k, s]) => `${k.split("|")[1]} ${frac(s)}`).join(" · ")}. Reported only; not used to tune.</p>)}
            <p className="text-[11px] text-dim">{r.disclaimer} Faults fixed out of hydraulic-fault scenarios; wrong actions and measurements out of all scenarios.
              Cost table (declared, relative units): co-located gauge {r.cost_table.co_located_gauge} u, unmonitored junction {r.cost_table.unmonitored_junction} u.
              Bootstrap: {r.bootstrap.resamples} resamples, stratified by {r.bootstrap.stratified_by}.</p>
          </div>);
      })()}
    </Panel>
  );
}

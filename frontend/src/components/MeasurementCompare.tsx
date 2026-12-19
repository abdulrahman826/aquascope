"use client";
import { useState } from "react";
import type { AppState } from "@/app/net1/page";
import { api, ApiError, fx, type V2Plan } from "@/lib/api";
import { Button, Chip, ErrorBox, Panel, Spinner } from "./ui";

/** v1 (primary) vs v2 (EXPERIMENTAL) measurement choice for the current scenario. v2 never replaces v1 here. */
export default function MeasurementCompare({ s }: { s: AppState }) {
  const [v2, setV2] = useState<{ of: string; plan: V2Plan } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const inv = s.inv, sid = s.sid;
  if (!inv || !sid) return null;
  const plan = v2?.of === sid ? v2.plan : null;
  const load = async () => {
    setBusy(true); setErr(null);
    try { setV2({ of: sid, plan: await api.investigateV2(sid) }); }
    catch (e) { setErr(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e)); }
    finally { setBusy(false); }
  };
  const sep = Object.fromEntries(inv.candidates.map((c) => [c.node, c.separation]));
  const canMeasure = (n: string) => inv.candidates.some((c) => c.node === n);
  return (
    <Panel title="Measurement compare: v1 vs v2" right={<Chip tone="warn">v2 experimental method</Chip>}>
      <ErrorBox error={err} />
      {!plan ? (
        <div className="flex flex-col items-start gap-2">
          <p className="text-sm text-dim">v1 (above) picks the junction that best separates the two leading explanations. v2 scores every junction by
            expected decision value minus a declared measurement cost, over the top few explanations, and may say “stop”. Advisory recommendation.</p>
          {busy ? <Spinner label="Computing v2 decision values…" /> : <Button variant="ghost" onClick={load} disabled={!!s.busy}>Compute v2 comparison</Button>}
        </div>
      ) : (
        <div className="flex flex-col gap-3 text-sm">
          <div className="grid gap-2 md:grid-cols-2">
            <div className="rounded-md border border-accent/50 bg-accent/5 p-2.5">
              <div className="text-[10px] uppercase tracking-wider text-accent">v1 · primary</div>
              <div className="mt-1 font-mono text-lg">{inv.recommended_node ? `J-${inv.recommended_node}` : "no reliable location"}</div>
              <div className="text-xs text-dim">top-2 noise-aware separation</div>
            </div>
            <div className="rounded-md border border-warn/50 bg-warn/5 p-2.5">
              <div className="text-[10px] uppercase tracking-wider text-warn">v2 · experimental{plan.variant ? ` · ${plan.variant}` : ""}</div>
              <div className="mt-1 font-mono text-lg">{plan.decision === "measure" ? `J-${plan.recommended_node}` : "stop"}</div>
              <div className="text-xs text-dim">{plan.explanation}</div>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="text-left text-[10px] uppercase tracking-wider text-dim">
                <tr><th className="py-1">Junction</th><th>v1 separation (σ)</th><th>v2 decision value</th><th>Cost</th><th>Value − cost</th><th title="Diagnostic only; not used to choose">Info gain (bits, diagnostic)</th></tr>
              </thead>
              <tbody className="font-mono">
                {plan.candidates.map((c) => (
                  <tr key={c.node} className={`border-t border-line ${c.node === plan.recommended_node ? "text-warn" : c.node === inv.recommended_node ? "text-accent" : ""}`}>
                    <td className="py-1">J-{c.node}{c.monitored ? <span className="ml-1 text-dim">(sensor)</span> : null}</td>
                    <td>{sep[c.node] == null ? "—" : fx(sep[c.node], 2)}</td><td>{fx(c.evsi, 3)}</td>
                    <td>{fx(c.cost_utility, 3)} <span className="text-dim">({c.cost_units} u)</span></td><td>{fx(c.net_value, 3)}</td>
                    <td className="text-dim">{fx(c.expected_information_gain_bits_diagnostic_only, 3)}</td>
                  </tr>))}
              </tbody>
            </table>
          </div>
          {plan.recommended_node && plan.recommended_node !== inv.recommended_node && canMeasure(plan.recommended_node) && (
            <div><Button variant="ghost" disabled={!!s.busy} onClick={() => s.measure(plan.recommended_node!)}>Take the reading at v2&apos;s J-{plan.recommended_node} instead</Button></div>)}
          <div className="rounded-md border border-line p-2.5 text-[11px] text-dim">
            <div className="mb-1 font-medium text-fg">Declared assumptions (relative units, not real costs)</div>
            Cost table: co-located gauge {plan.assumptions.cost_table.co_located_gauge} u, unmonitored junction {plan.assumptions.cost_table.unmonitored_junction} u;
            1 u = {plan.assumptions.cost_to_utility} utility. Correct action +1, wrong action −{plan.assumptions.L_wrong}, waiting −{plan.assumptions.L_delay}.
            K = {plan.assumptions.K} explanations{plan.residual_probability != null && ` + “something else” (${(100 * plan.residual_probability).toFixed(1)}%)`}.
            {" "}Information gain changes belief; decision value changes the action. They are different and only decision value is used.
            {" "}Held-out results: Experiments tab.
          </div>
          <ul className="list-disc pl-4 text-[11px] text-dim">{plan.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        </div>)}
    </Panel>
  );
}

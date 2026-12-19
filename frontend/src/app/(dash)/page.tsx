"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { city } from "@/lib/city";
import { Chip, Panel, Stat } from "@/components/ui";
import { STATUS, useCity } from "@/lib/CityContext";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Ev = Record<string, any>;
const pct = (x: number | null | undefined) => (x == null ? "—" : `${(100 * x).toFixed(1)}%`);

export default function Overview() {
  const { net, cfg, sid, live, diag } = useCity();
  const [ev, setEv] = useState<Ev | null | "none">(null);
  useEffect(() => { let on = true; city.evaluation("test").then((e) => on && setEv(e)).catch(() => on && setEv("none")); return () => { on = false; }; }, []);
  const f = live.frame;
  const fam = ev && ev !== "none" ? ev.approaches?.fused?.family_4_faults_only : null;
  const loc = ev && ev !== "none" ? ev.leak_localisation?.methods?.[ev.leak_localisation.used_in_diagnosis ?? "physics"] : null;
  const c = net?.summary.counts;
  const st = STATUS[live.status];
  const top = diag?.location?.candidates[0];
  return (
    <div className="mx-auto max-w-6xl space-y-3 p-4">
      <div className="grid gap-3 md:grid-cols-3">
        <Panel title="R1 · Network" right={<Link href="/network" className="text-xs text-accent">Open →</Link>}>
          {c ? <div className="grid grid-cols-3 gap-2">
            <Stat label="Junctions" value={c.junctions} /><Stat label="Pipes" value={c.pipes} /><Stat label="Sensors" value={cfg.length} sub="pressure + flow" />
            <Stat label="Reservoirs" value={c.reservoirs} /><Stat label="Tanks" value={c.tanks} /><Stat label="Pumps" value={c.pumps} /></div>
            : <p className="text-sm text-dim">Loading network…</p>}
          <p className="mt-2 text-[11px] text-dim">Verified EPANET model {net?.model_id}. Sensor placement is configured and served by Core.</p>
        </Panel>
        <Panel title="R1 · Live scenario" right={<Link href={sid ? "/telemetry" : "/scenario"} className="text-xs text-accent">{sid ? "Telemetry →" : "Start →"}</Link>}>
          <div className="mb-2 flex items-center gap-2"><Chip tone={st.tone}>{st.label}</Chip>{f && <span className="text-xs text-dim">simulated {f.simulated_label} · refresh {f.refresh_interval_s} s</span>}</div>
          {f ? <div className="grid grid-cols-2 gap-2">
            <Stat label="Min pressure" value={f.summary.pressure_min_m != null ? `${f.summary.pressure_min_m.toFixed(1)} m` : "—"} sub={f.summary.pressure_status} />
            <Stat label="Supply" value={f.summary.supply_total_L_s != null ? `${f.summary.supply_total_L_s.toFixed(0)} L/s` : "—"} sub={f.summary.flow_status} /></div>
            : <p className="text-sm text-dim">No scenario is running. Inject one of the four fault families in the Scenario lab.</p>}
        </Panel>
        <Panel title="R2 · Latest diagnosis" right={<Link href="/diagnosis" className="text-xs text-accent">Open →</Link>}>
          {diag ? <div className="space-y-1 text-sm">
            <div className="text-lg font-medium capitalize">{diag.family}{diag.subtype ? <span className="ml-2 text-xs font-normal text-dim">{String(diag.subtype).replace(/_/g, " ")}</span> : null}</div>
            {top && <div className="text-xs text-dim">Suspected {diag.location?.kind}: <span className="font-mono text-fg">{top.id}</span></div>}
            <div className="text-xs text-dim">Decision <span className="text-fg">{diag.recommendation.action}</span> · fused family confidence {diag.confidence.percent.toFixed(1)}%</div></div>
            : <p className="text-sm text-dim">{sid ? "Run a diagnosis once the stream reaches simulated hour 54 (or start the scenario there)." : "Start a scenario, then diagnose it."}</p>}
        </Panel>
      </div>
      <Panel title="R2 · Evaluation of the diagnosis (synthetic benchmark)" right={<Link href="/benchmark" className="text-xs text-accent">Full benchmark →</Link>}>
        {ev === null ? <p className="text-sm text-dim">Loading evaluation…</p> : ev === "none" ? <p className="text-sm text-dim">No evaluation has been run on this backend.</p> : (
          <div className="grid gap-2 sm:grid-cols-3">
            <Stat label="Held-out scenarios" value={ev.counts?.evaluated_n ?? "—"} sub="target ≥ 50" />
            <Stat label="Fault-type accuracy" value={fam ? <>{pct(fam.accuracy)}</> : "—"} sub={fam ? `${fam.correct}/${fam.n} faults · target ≥ 85%` : "target ≥ 85%"} tone={fam ? (fam.accuracy >= 0.85 ? "ok" : "bad") : "text"} />
            <Stat label="Leak within two nodes" value={loc ? pct(loc.within_2_hops?.rate) : "—"} sub={loc ? `${loc.within_2_hops?.numerator}/${loc.within_2_hops?.denominator} · target ≥ 70%` : "target ≥ 70%"} tone={loc ? (loc.within_2_hops?.rate >= 0.7 ? "ok" : "bad") : "text"} />
          </div>)}
        <p className="mt-2 text-[11px] text-dim">Simulated EPANET scenarios with held-out fault locations; these are synthetic-benchmark figures, not field accuracy.</p>
      </Panel>
    </div>
  );
}

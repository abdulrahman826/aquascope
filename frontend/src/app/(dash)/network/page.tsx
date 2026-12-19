"use client";
import Link from "next/link";
import { Chip, Panel, Stat } from "@/components/ui";
import CityMap, { suspectProps } from "@/components/city/CityMap";
import SensorChart from "@/components/city/SensorChart";
import InjectedToggle from "@/components/city/InjectedToggle";
import { useCity } from "@/lib/CityContext";

export default function NetworkPage() {
  const { net, cfg, sid, live, sel, setSel, suspects, diag, injected } = useCity();
  const f = live.frame;
  const readings = f?.sensors ?? [];
  const chosen = sel?.kind === "sensor" ? readings.find((r) => r.id === sel.id) : undefined;
  const node = sel?.kind === "node" ? net?.nodes.find((n) => n.id === sel.id) : undefined;
  const link = sel?.kind === "link" ? net?.links.find((l) => l.id === sel.id) : undefined;
  const alerts = f?.summary.active_alerts ?? 0;
  return (
    <div className="grid gap-3 p-3 pb-4 lg:h-full lg:grid-cols-[minmax(0,1fr)_340px]">
      <section aria-label="Network" className="relative h-[45vh] min-h-[260px] overflow-hidden rounded-lg border border-line bg-panel p-2 lg:h-full">
        {net ? <CityMap net={net} readings={readings} configured={cfg} selection={sel} onSelect={setSel} {...suspectProps(net, suspects)} injected={injected} />
          : <div className="grid h-full place-items-center text-sm text-dim">Loading network…</div>}
        {!sid && net && <div className="absolute inset-x-0 top-4 mx-auto w-fit rounded-md border border-line bg-panel/95 px-4 py-2 text-sm text-dim">
          Showing the configured sensor placement. <Link href="/scenario" className="text-accent underline">Start a scenario</Link> for live readings.</div>}
      </section>
      <aside className="flex flex-col gap-3 lg:min-h-0 lg:overflow-y-auto">
        {net && <Panel title="Network (verified EPANET model)">
          <dl className="grid grid-cols-3 gap-x-2 gap-y-1 text-xs">
            {([["Junctions", net.summary.counts.junctions], ["Reservoirs", net.summary.counts.reservoirs], ["Tanks", net.summary.counts.tanks],
              ["Pipes", net.summary.counts.pipes], ["Pumps", net.summary.counts.pumps], ["Valves", net.summary.counts.valves]] as const).map(([k, v]) => (
              <div key={k}><dt className="text-dim">{k}</dt><dd className="font-mono text-base">{v}</dd></div>))}
          </dl>
          <p className="mt-2 text-[11px] text-dim">{cfg.length} configured sensors ({cfg.filter((s) => s.type === "pressure").length} pressure, {cfg.filter((s) => s.type === "flow").length} flow), placed by Core.</p>
        </Panel>}
        <div className="grid grid-cols-2 gap-2">
          <Stat label="Pressure" value={f?.summary.pressure_min_m != null ? `${f.summary.pressure_min_m.toFixed(1)} m` : "—"}
            sub={f ? <>min · {f.summary.pressure_status}</> : "min"} tone={f?.summary.pressure_status === "deviating" ? "warn" : "text"} />
          <Stat label="Supply" value={f?.summary.supply_total_L_s != null ? `${f.summary.supply_total_L_s.toFixed(0)} L/s` : "—"}
            sub={f ? <>pumps + tanks · {f.summary.flow_status}</> : "pumps + tanks"} tone={f?.summary.flow_status === "deviating" ? "warn" : "text"} />
          <Stat label="Sensors" value={f ? `${f.summary.active_sensors}/${f.summary.total_sensors}` : "—"} sub="reporting" tone={f && f.summary.active_sensors < f.summary.total_sensors ? "warn" : "text"} />
          <Stat label="Alerts" value={f ? alerts : "—"} sub={f?.alert.active ? "anomaly detected" : "none active"} tone={alerts ? "bad" : "ok"} />
        </div>
        <Panel title={chosen ? `Sensor ${chosen.id}` : node ? `${node.kind} ${node.id}` : link ? `${link.kind} ${link.id}` : "Inspector"}>
          {chosen ? (
            <div className="space-y-2 text-sm">
              <div className="flex items-baseline justify-between"><span className="font-mono text-xl">{chosen.value === null ? "no data" : `${chosen.value.toFixed(chosen.type === "pressure" ? 1 : 2)} ${chosen.unit}`}</span>
                <Chip tone={chosen.status === "ok" ? "ok" : "bad"}>{chosen.status.replace("_", " ")}</Chip></div>
              <div className="text-xs text-dim">{chosen.type} sensor at {chosen.node ? `node ${chosen.node}` : `link ${chosen.link}`} · zone {chosen.zone}
                {chosen.expected !== null && <> · model expects {chosen.expected.toFixed(chosen.type === "pressure" ? 1 : 2)} {chosen.unit}</>}</div>
              <SensorChart points={live.series[chosen.id] ?? []} unit={chosen.unit} label={chosen.id} />
              <div className="text-[11px] text-dim">Updated {new Date(chosen.last_updated_utc).toLocaleTimeString([], { hour12: false })} · simulated {Math.floor(chosen.last_updated_sim_s / 3600)} h</div>
            </div>
          ) : node ? (
            <dl className="grid grid-cols-2 gap-1 text-xs"><dt className="text-dim">Zone</dt><dd>{node.zone}</dd><dt className="text-dim">Elevation</dt><dd>{node.elevation_m.toFixed(1)} m</dd>
              {node.base_demand_cmh != null && <><dt className="text-dim">Base demand</dt><dd>{node.base_demand_cmh.toFixed(1)} m³/h</dd></>}
              {node.pressure_sensor && <><dt className="text-dim">Sensor</dt><dd>{node.pressure_sensor}</dd></>}</dl>
          ) : link ? (
            <dl className="grid grid-cols-2 gap-1 text-xs"><dt className="text-dim">Connects</dt><dd className="font-mono">{link.from} → {link.to}</dd><dt className="text-dim">Role</dt><dd>{link.role}</dd>
              {link.length_m != null && <><dt className="text-dim">Length</dt><dd>{link.length_m.toFixed(0)} m</dd></>}
              {link.diameter_mm != null && <><dt className="text-dim">Diameter</dt><dd>{link.diameter_mm} mm</dd></>}
              {link.flow_sensor && <><dt className="text-dim">Sensor</dt><dd>{link.flow_sensor}</dd></>}</dl>
          ) : <p className="text-sm text-dim">Select a sensor, node or pipe on the map.</p>}
        </Panel>
        <InjectedToggle />
        {suspects.label && <p className="text-xs text-warn">Amber on the map: {suspects.label} (Core&apos;s diagnosis{diag ? `, simulated hour ${diag.diagnosis_time.hours.toFixed(0)}` : ""}; not confirmed). See <Link href="/diagnosis" className="underline">Diagnosis</Link>.</p>}
        {sid && !suspects.label && <p className="text-xs text-dim">{f && !f.diagnosis_available
          ? <>Core can diagnose from simulated hour 54; the stream is at hour {Math.floor(f.simulated_time_s / 3600)}, about {Math.ceil((54 - f.simulated_time_s / 3600) * 10 / 60)} min away (one simulated hour per 10 s). Start the scenario with &ldquo;Start at simulated hour 54&rdquo; to skip the wait.</>
          : <>Waiting for Core&apos;s diagnosis. No fault is drawn until it points to one; the injected fault is hidden from this view.</>}</p>}
      </aside>
    </div>
  );
}

"use client";
import Link from "next/link";
import { useState } from "react";
import { Chip, Empty, Panel } from "@/components/ui";
import SensorChart from "@/components/city/SensorChart";
import { useCity } from "@/lib/CityContext";

export default function TelemetryPage() {
  const { sid, live, cfg } = useCity();
  const [pick, setPick] = useState<string | null>(null);
  const f = live.frame;
  if (!sid || !f) return (
    <div className="p-4">
      <Empty>{sid ? "Waiting for the first telemetry frame from Core…" : <>No live scenario. <Link href="/scenario" className="text-accent underline">Start one in the Scenario lab</Link> to stream telemetry.</>}</Empty>
      <p className="mt-3 text-xs text-dim">{cfg.length} sensors are configured by Core; their readings appear here once a scenario is running.</p>
    </div>);
  const chosen = f.sensors.find((s) => s.id === (pick ?? f.sensors[0]?.id));
  const dig = (t: string) => (t === "pressure" ? 1 : 2);
  return (
    <div className="grid gap-3 p-3 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <Panel title="Sensor readings (Core telemetry)" right={<span className="text-[11px] text-dim">dashboard refresh {f.refresh_interval_s} s · hydraulic sample every {f.sample_interval_s} s · scenario clock {f.simulated_label}</span>}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-dim"><th className="py-1 pr-3">Sensor</th><th className="pr-3">Type</th><th className="pr-3">Component</th><th className="pr-2 text-right">Reading</th><th className="pr-4">Unit</th><th className="pr-4 text-right">Model</th><th className="pr-3">Status</th><th>Updated</th></tr></thead>
            <tbody>{f.sensors.map((s) => (
              <tr key={s.id} onClick={() => setPick(s.id)} className={`cursor-pointer border-t border-line hover:bg-accent/5 ${chosen?.id === s.id ? "bg-accent/10" : ""}`}>
                <td className="py-1 pr-3 font-mono">{s.id}</td><td className="pr-3">{s.type}</td><td className="pr-3 font-mono">{s.node ? `node ${s.node}` : `link ${s.link}`}</td>
                <td className="pr-2 text-right font-mono">{s.value === null ? "no data" : s.value.toFixed(dig(s.type))}</td><td className="pr-4 text-dim">{s.unit}</td>
                <td className="pr-4 text-right font-mono text-dim">{s.expected === null ? "—" : s.expected.toFixed(dig(s.type))}</td>
                <td className="pr-3"><Chip tone={s.status === "ok" ? "ok" : "bad"}>{s.status.replace("_", " ")}</Chip></td>
                <td className="font-mono text-dim">{new Date(s.last_updated_utc).toLocaleTimeString([], { hour12: false })}</td></tr>))}</tbody>
          </table>
        </div>
      </Panel>
      <Panel title={chosen ? `Trend · ${chosen.id}` : "Trend"}>
        {chosen ? <>
          <SensorChart points={live.series[chosen.id] ?? []} unit={chosen.unit} label={chosen.id} />
          <p className="mt-2 text-[11px] text-dim">Solid: Core&apos;s sensor reading. Reference: the nominal digital-twin model for the same time. {chosen.type} sensor at {chosen.node ? `node ${chosen.node}` : `link ${chosen.link}`}, zone {chosen.zone}.</p>
        </> : <Empty>Select a sensor.</Empty>}
      </Panel>
    </div>
  );
}

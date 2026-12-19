"use client";
import { useState } from "react";
import type { CityState } from "@/app/net1/page";
import CityMap, { type Selection } from "@/components/city/CityMap";
import { Chip, Empty, Panel } from "./ui";

export default function Explorer({ cs }: { cs: CityState }) {
  const [sel, setSel] = useState<Selection>(null);
  if (!cs.net) return <Empty>Loading city network topology…</Empty>;

  const chosen = sel?.kind === "sensor" ? cs.readings.find((r) => r.id === sel.id) : undefined;
  const node   = sel?.kind === "node"   ? cs.net.nodes.find((n) => n.id === sel.id) : undefined;
  const link   = sel?.kind === "link"   ? cs.net.links.find((l) => l.id === sel.id) : undefined;
  const connectedLinks = node ? cs.net.links.filter((l) => l.from === node.id || l.to === node.id) : [];

  return (
    <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
      <Panel title={`${cs.net.model_id} · ${cs.net.summary.counts.junctions} junctions — click to inspect`}>
        <div className="relative h-[520px]">
          <CityMap
            net={cs.net}
            readings={cs.readings}
            configured={cs.cfg}
            selection={sel}
            onSelect={setSel}
            candidatePipes={cs.candidatePipes}
            candidateNodes={cs.candidateNodes}
            suspectSensors={cs.suspectSensors}
          />
        </div>
      </Panel>

      <div className="flex flex-col gap-4">
        {/* Inspector */}
        <Panel title={chosen ? `Sensor ${chosen.id}` : node ? `${node.kind} ${node.id}` : link ? `${link.kind} ${link.id}` : "Inspector"}>
          {chosen ? (
            <div className="flex flex-col gap-2 text-sm">
              <div className="flex items-center gap-2">
                <span className="font-mono text-lg">
                  {chosen.value === null ? "no data" : `${chosen.value.toFixed(chosen.type === "pressure" ? 1 : 2)} ${chosen.unit}`}
                </span>
                <Chip tone={chosen.status === "ok" ? "ok" : "bad"}>{chosen.status.replace("_", " ")}</Chip>
                <Chip tone="dim">{chosen.type}</Chip>
              </div>
              {chosen.expected !== null && (
                <div className="text-xs text-dim">
                  Model expects: <span className="font-mono text-fg">{chosen.expected.toFixed(chosen.type === "pressure" ? 1 : 2)} {chosen.unit}</span>
                  {" — "}deviation: <span className="font-mono text-fg">
                    {Math.abs((chosen.value ?? chosen.expected) - chosen.expected).toFixed(2)} {chosen.unit}
                  </span>
                </div>
              )}
              <dl className="grid grid-cols-2 gap-1 text-xs">
                <dt className="text-dim">Zone</dt><dd>{chosen.zone}</dd>
                {chosen.node && <><dt className="text-dim">At node</dt><dd className="font-mono">{chosen.node}</dd></>}
                {chosen.link && <><dt className="text-dim">At link</dt><dd className="font-mono">{chosen.link}</dd></>}
                <dt className="text-dim">Last sim</dt>
                <dd>{Math.floor(chosen.last_updated_sim_s / 3600)} h</dd>
              </dl>
            </div>
          ) : node ? (
            <div className="flex flex-col gap-2 text-sm">
              <div className="flex items-center gap-2">
                <span className="font-mono text-base">{node.id}</span>
                <Chip tone="info">{node.kind}</Chip>
                {node.pressure_sensor && <Chip tone="ok">sensor {node.pressure_sensor}</Chip>}
              </div>
              <dl className="grid grid-cols-2 gap-1 text-xs">
                <dt className="text-dim">Zone</dt><dd>{node.zone}</dd>
                <dt className="text-dim">Elevation</dt><dd>{node.elevation_m.toFixed(1)} m</dd>
                {node.base_demand_cmh != null && <><dt className="text-dim">Base demand</dt><dd>{node.base_demand_cmh.toFixed(1)} m³/h</dd></>}
              </dl>
              {connectedLinks.length > 0 && (
                <>
                  <div className="text-[10px] uppercase tracking-wider text-dim">Connected links</div>
                  <ul className="font-mono text-xs">
                    {connectedLinks.map((l) => (
                      <li key={l.id}>{l.kind} {l.id}: {l.from}→{l.to}
                        {l.length_m ? ` · ${l.length_m.toFixed(0)} m` : ""}
                        {l.diameter_mm ? ` · Ø${l.diameter_mm} mm` : ""}
                        {l.flow_sensor ? " · flow sensor" : ""}
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {!node.pressure_sensor && node.kind === "junction" && (
                <p className="text-xs text-dim">Unmonitored junction — eligible for a portable gauge.</p>
              )}
            </div>
          ) : link ? (
            <div className="flex flex-col gap-2 text-sm">
              <div className="flex items-center gap-2">
                <span className="font-mono text-base">{link.id}</span>
                <Chip tone="info">{link.kind}</Chip>
                <Chip tone="dim">{link.role}</Chip>
              </div>
              <dl className="grid grid-cols-2 gap-1 text-xs">
                <dt className="text-dim">Connects</dt><dd className="font-mono">{link.from} → {link.to}</dd>
                <dt className="text-dim">Zone</dt><dd>{link.zone}</dd>
                {link.length_m != null && <><dt className="text-dim">Length</dt><dd>{link.length_m.toFixed(0)} m</dd></>}
                {link.diameter_mm != null && <><dt className="text-dim">Diameter</dt><dd>{link.diameter_mm} mm</dd></>}
                {link.flow_sensor && <><dt className="text-dim">Sensor</dt><dd>{link.flow_sensor}</dd></>}
              </dl>
            </div>
          ) : (
            <p className="text-sm text-dim">Click a sensor, junction, pipe, or pump on the map to inspect it.</p>
          )}
        </Panel>

        {/* Diagnosis summary if available */}
        {cs.diag && (
          <Panel title="Active diagnosis">
            <div className="flex flex-col gap-2 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone={cs.diag.uncertainty.state === "confident" ? "ok" : "warn"}>
                  {cs.diag.family.replace("_", " ")}
                </Chip>
                <span className="font-mono text-xs text-dim">{cs.diag.confidence.percent.toFixed(1)}% confidence</span>
              </div>
              {cs.diag.location && (
                <div className="text-xs text-dim">
                  Suspect {cs.diag.location.kind}:{" "}
                  {cs.diag.location.candidates.slice(0, 3).map((c) => (
                    <span key={c.id} className="mr-1.5 font-mono text-fg">{c.id}</span>
                  ))}
                </div>
              )}
              <p className="text-[11px] text-dim">{cs.diag.recommendation.reason}</p>
            </div>
          </Panel>
        )}

        {/* Network summary */}
        <Panel title="Network summary">
          <dl className="grid grid-cols-2 gap-1 text-xs">
            {Object.entries(cs.net.summary.counts).map(([k, v]) => (
              <><dt key={`${k}-dt`} className="capitalize text-dim">{k}</dt><dd key={`${k}-dd`} className="font-mono">{v}</dd></>
            ))}
            <dt className="text-dim">Independent loops</dt>
            <dd className="font-mono">{cs.net.summary.independent_loops}</dd>
          </dl>
          <div className="mt-2 text-[10px] uppercase tracking-wider text-dim">Zones</div>
          <div className="flex flex-wrap gap-1 text-xs">
            {Object.entries(cs.net.summary.zones).map(([zone, count]) => (
              <span key={zone} className="rounded border border-line bg-ink/40 px-1.5 py-0.5 font-mono">{zone}: {count}</span>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}

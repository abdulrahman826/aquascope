"use client";
import { useEffect, useState } from "react";
import { api, fx, pipeInspectUrl, type DimensionView, type NetLink, type OperatorDamage } from "@/lib/api";
import { Chip, Empty } from "./ui";

const LABEL: Record<DimensionView["provenance"], string> = {
  SIMULATION_GROUND_TRUTH: "SIMULATED GROUND TRUTH", MEASURED: "MEASURED", ESTIMATED: "ESTIMATED", UNKNOWN: "UNKNOWN",
};
const dim = (d: DimensionView) => (d.value === null ? "Not established" : `${fx(d.value, 1)} ${d.unit}`);

/** Operator view of one pipe, selected on the 2D map by its canonical Core id. Damage is shown only as a labelled
 * hypothesis; confirmed damage exists only after the facilitator reveal, in the 3D viewer's reveal view. */
export default function PipeInspector({ pipeId, link, sid }: { pipeId: string; link: NetLink | undefined; sid: string | null }) {
  // the result is tied to the scenario it was fetched for, so a stale answer is never shown for another selection
  const [res, setRes] = useState<{ sid: string; dmg: OperatorDamage | null; err: string | null } | null>(null);
  useEffect(() => {
    if (!sid) return;
    let live = true;
    api.damage(sid).then((d) => live && setRes({ sid, dmg: d, err: null }))
      .catch((e) => live && setRes({ sid, dmg: null, err: e instanceof Error ? e.message : String(e) }));
    return () => { live = false; };
  }, [sid]);
  const cur = res && res.sid === sid ? res : null;
  const dmg = cur?.dmg ?? null, err = cur?.err ?? null;
  if (!link) return <Empty>Unknown pipe “{pipeId}”: Core has no such link.</Empty>;
  const sus = dmg?.suspected.find((x) => x.pipe_id === pipeId);
  return (
    <div className="flex flex-col gap-2 text-sm" data-testid="pipe-inspector">
      <div className="flex items-center gap-2"><span className="font-mono text-lg">{link.id}</span><Chip tone="info">pipe</Chip></div>
      <div className="font-mono text-xs text-dim">Node {link.from} → Node {link.to} · {fx(link.length_m, 0)} m{link.diameter_mm ? ` · Ø${link.diameter_mm} mm` : " · diameter not in Core data"}{link.flow_sensor ? " · flow sensor" : ""}</div>
      {!sid && <div className="text-dim">Load a scenario to see diagnosis evidence for this pipe.</div>}
      {err && <div className="text-bad">Damage view unavailable: {err}</div>}
      {dmg && !sus && <div className="text-dim">No damage hypothesis for this pipe (diagnosis: {dmg.diagnosis_status}).{dmg.suspected.length ? ` Current leading hypothesis: pipe ${dmg.suspected[0].pipe_id}.` : ""}</div>}
      {sus && (
        <div className="rounded border border-warn/40 bg-warn/10 p-2" data-testid="suspected-damage">
          <div className="text-xs font-semibold text-warn">{dmg!.label}</div>
          <div className="text-xs text-dim">{sus.note}</div>
          <div className="mt-1 font-mono text-xs">Length: {dim(sus.crack_length_mm)} · Width: {dim(sus.crack_width_mm)} · Depth: {dim(sus.crack_depth_mm)} <span className="text-dim">[{LABEL[sus.crack_length_mm.provenance]}]</span></div>
        </div>)}
      <a className="underline text-xs" href={pipeInspectUrl(link.id)} target="_blank" rel="noreferrer" data-testid="open-3d">Open 3D inspection of pipe {link.id}</a>
    </div>
  );
}

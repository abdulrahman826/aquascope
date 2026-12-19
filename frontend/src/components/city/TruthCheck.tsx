"use client";
import { useMemo } from "react";
import { Panel } from "@/components/ui";
import { useCity } from "@/lib/CityContext";

/** Facilitator comparison: the Scenario-lab input versus Core's diagnosis, using the benchmark's own distance (fewest graph hops
 * between any endpoint of one pipe and any endpoint of the other). Shown only while the red marker is on; it changes nothing in the diagnosis. */
export default function TruthCheck() {
  const { net, diag, injected, showInjected } = useCity();
  const loc = diag?.location, truth = injected.links[0] ?? injected.sensors[0] ?? injected.zone ?? injected.nodes[0] ?? null;
  const hops = useMemo(() => {
    if (!net || !loc || loc.kind !== "pipe" || !injected.links[0] || !loc.candidates[0]) return null;
    const link = (id: string) => net.links.find((l) => l.id === id);
    const a = link(injected.links[0]), b = link(loc.candidates[0].id);
    if (!a || !b) return null;
    const adj = new Map<string, string[]>();
    for (const l of net.links) { (adj.get(l.from) ?? adj.set(l.from, []).get(l.from)!).push(l.to); (adj.get(l.to) ?? adj.set(l.to, []).get(l.to)!).push(l.from); }
    const dist = new Map<string, number>(); const q = [a.from, a.to]; q.forEach((n) => dist.set(n, 0));
    for (let i = 0; i < q.length; i++) for (const m of adj.get(q[i]) ?? []) if (!dist.has(m)) { dist.set(m, dist.get(q[i])! + 1); q.push(m); }
    return Math.min(dist.get(b.from) ?? 99, dist.get(b.to) ?? 99);
  }, [net, loc, injected.links]);
  if (!showInjected || !truth || !diag || !loc || diag.family === "normal") return null;
  const top = loc.candidates[0].id, rank = loc.candidates.findIndex((c) => c.id === truth) + 1;
  const hit = loc.kind === "pipe" ? hops !== null && hops <= 2 : top === truth;
  return (
    <Panel title="Facilitator check · injected vs diagnosed">
      <dl className="grid grid-cols-2 gap-1 text-xs">
        <dt className="text-dim">Injected (Scenario lab)</dt><dd className="font-mono text-bad">{truth}</dd>
        <dt className="text-dim">Core&apos;s top suspect</dt><dd className="font-mono text-warn">{top}</dd>
        {loc.kind === "pipe" && <><dt className="text-dim">Distance</dt><dd>{hops === null ? "n/a" : hops === 0 ? "0 hops (same pipe or shared junction)" : `${hops} hops`}</dd></>}
        <dt className="text-dim">Injected in Core&apos;s ranking</dt><dd>{rank ? `#${rank}` : "not in the listed candidates"}</dd>
      </dl>
      <p className={`mt-2 text-xs ${hit ? "text-ok" : "text-warn"}`}>{hit ? (loc.kind === "pipe" ? "Within two nodes, the benchmark's localisation criterion." : "Exact match.") : "Not a match."}
        <span className="block text-dim">Core ranks leaks without seeing the injected pipe; this panel compares afterwards.</span></p>
    </Panel>
  );
}

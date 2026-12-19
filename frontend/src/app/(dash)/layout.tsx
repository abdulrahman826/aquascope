"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Chip } from "@/components/ui";
import { CityProvider, STATUS, clock, useCity } from "@/lib/CityContext";

const NAV = [
  { href: "/", label: "Overview", group: "" },
  { href: "/network", label: "Network", group: "R1" },
  { href: "/telemetry", label: "Live telemetry", group: "R1" },
  { href: "/scenario", label: "Scenario lab", group: "R1" },
  { href: "/diagnosis", label: "Diagnosis", group: "R2" },
  { href: "/benchmark", label: "Benchmark", group: "R2" },
] as const;

function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { net, live, boot, sid } = useCity();
  const cur = NAV.find((n) => n.href === path) ?? NAV[0];
  const st = STATUS[live.status];
  const f = live.frame;
  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh lg:flex-row">
      <nav aria-label="Sections" className="flex shrink-0 gap-1 overflow-x-auto border-b border-line bg-panel px-2 py-2 lg:w-52 lg:flex-col lg:overflow-visible lg:border-b-0 lg:border-r lg:px-3 lg:py-4">
        <div className="hidden px-2 pb-3 lg:block">
          <div className="text-base font-semibold tracking-wide text-accent">AquaScope</div>
          <div className="text-[11px] text-dim">Water network diagnosis</div>
        </div>
        {NAV.map((n, i) => (
          <span key={n.href} className="flex lg:block">
            {n.group && NAV[i - 1]?.group !== n.group && <span className="hidden px-2 pb-1 pt-3 text-[10px] uppercase tracking-wider text-dim lg:block">{n.group === "R1" ? "R1 · Network & telemetry" : "R2 · Diagnosis & evaluation"}</span>}
            <Link href={n.href} aria-current={n.href === path ? "page" : undefined}
              className={`whitespace-nowrap rounded-md px-3 py-1.5 text-sm transition-colors lg:block ${n.href === path ? "bg-accent/15 text-accent" : "text-dim hover:text-fg"}`}>{n.label}</Link>
          </span>
        ))}
        <Link href="/net1" className="ml-auto whitespace-nowrap rounded-md px-3 py-1.5 text-xs text-dim hover:text-fg lg:ml-0 lg:mt-auto lg:block">Net1 (9-junction legacy) →</Link>
      </nav>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-3 border-b border-line bg-panel px-4 text-sm">
          <span className="text-dim">AquaScope</span><span className="text-dim">/</span><h1 className="font-medium">{cur.group ? `${cur.group} · ` : ""}{cur.label}</h1>
          {net && <span className="hidden md:inline"><Chip tone="info">{net.model_id} · {net.summary.counts.junctions} junctions</Chip></span>}
          <span className="ml-auto flex items-center gap-3">
            <span className="hidden text-xs text-dim md:inline">
              {f ? <>Last update <span className="font-mono text-fg">{clock(live.lastOk)}</span> · simulated <span className="font-mono text-fg">{f.simulated_label}</span> · dashboard refresh {f.refresh_interval_s} s · hydraulic step {f.sample_interval_s} s</> : sid ? "Waiting for the first frame…" : "No live scenario"}
            </span>
            <Chip tone={st.tone}>{st.label}</Chip>
          </span>
        </header>
        {(live.status === "stale" || live.status === "disconnected") && (
          <div role="alert" className={`shrink-0 px-4 py-1.5 text-xs ${live.status === "stale" ? "bg-warn/10 text-warn" : "bg-bad/10 text-bad"}`}>
            {live.status === "stale" ? `No update for more than ${Math.round((live.now - (live.lastOk ?? live.now)) / 1000)} s. Showing the last readings received.`
              : `Backend not reachable (${live.error}). Showing the last readings received; nothing is estimated while it is down.`}
          </div>)}
        {boot && <div role="status" className="shrink-0 bg-bad/10 px-4 py-1.5 text-xs text-bad">{boot}</div>}
        <main className="min-h-0 flex-1 overflow-auto">{children}</main>
      </div>
    </div>
  );
}

export default function DashLayout({ children }: { children: ReactNode }) {
  return <CityProvider><Shell>{children}</Shell></CityProvider>;
}

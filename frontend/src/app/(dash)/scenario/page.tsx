"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import ScenarioPanel from "@/components/city/ScenarioPanel";
import { Panel } from "@/components/ui";
import { useCity } from "@/lib/CityContext";

export default function ScenarioPage() {
  const { sid, setSid, setInjected, live } = useCity();
  const router = useRouter();
  return (
    <div className="mx-auto grid max-w-5xl gap-3 p-4 lg:grid-cols-[minmax(0,420px)_1fr]">
      <ScenarioPanel active={!!sid} onStarted={(s, inj) => { setSid(s); setInjected(inj); router.push("/network"); }} />
      <Panel title="How it works">
        <ul className="list-disc space-y-1 pl-4 text-xs text-dim">
          <li>The four fault families (leak, sensor fault, pump fault, demand change) are injected into Core&apos;s EPANET simulation or sensor layer. The fault stays hidden from the operator views.</li>
          <li>The dashboard refreshes every 10 s of wall-clock time. This is not the hydraulic time step (900 s of simulated time per sample).</li>
          <li>{sid ? <>A scenario is running ({live.status}). <Link href="/network" className="text-accent underline">Open the network</Link> or <Link href="/diagnosis" className="text-accent underline">run a diagnosis</Link>.</> : "No scenario is running yet."}</li>
        </ul>
      </Panel>
    </div>
  );
}

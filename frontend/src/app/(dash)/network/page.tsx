"use client";
import Link from "next/link";
import { Chip, Panel, Stat } from "@/components/ui";
import CityMap, { suspectProps } from "@/components/city/CityMap";
import SensorChart from "@/components/city/SensorChart";
import InjectedToggle from "@/components/city/InjectedToggle";
import { useCity } from "@/lib/CityContext";
import { useI18n } from "@/lib/i18n";
import { useVal } from "@/lib/i18n/useVal";

export default function NetworkPage() {
  const { net, cfg, sid, live, sel, setSel, suspects, diag, injected } = useCity();
  const { t } = useI18n(); const v = useVal();
  const f = live.frame;
  const readings = f?.sensors ?? [];
  const chosen = sel?.kind === "sensor" ? readings.find((r) => r.id === sel.id) : undefined;
  const node = sel?.kind === "node" ? net?.nodes.find((n) => n.id === sel.id) : undefined;
  const link = sel?.kind === "link" ? net?.links.find((l) => l.id === sel.id) : undefined;
  const alerts = f?.summary.active_alerts ?? 0;
  return (
    <div className="grid gap-3 p-3 pb-4 lg:h-full lg:grid-cols-[minmax(0,1fr)_340px]">
      <section aria-label={t("pg.net.aria")} className="relative h-[45vh] min-h-[260px] overflow-hidden rounded-lg border border-line bg-panel p-2 lg:h-full">
        {net ? <CityMap net={net} readings={readings} configured={cfg} selection={sel} onSelect={setSel} {...suspectProps(net, suspects)} injected={injected} />
          : <div className="grid h-full place-items-center text-sm text-dim">{t("pg.ov.loadingNet")}</div>}
        {!sid && net && <div className="absolute inset-x-0 top-4 mx-auto w-fit rounded-md border border-line bg-panel/95 px-4 py-2 text-sm text-dim">
          {t("pg.net.showing")} <Link href="/scenario" className="text-accent underline">{t("pg.net.startScen")}</Link> {t("pg.net.forLive")}</div>}
      </section>
      <aside className="flex flex-col gap-3 lg:min-h-0 lg:overflow-y-auto">
        {net && <Panel title={t("pg.net.panel")}>
          <dl className="grid grid-cols-3 gap-x-2 gap-y-1 text-xs">
            {([[t("pg.ov.junctions"), net.summary.counts.junctions], [t("pg.ov.reservoirs"), net.summary.counts.reservoirs], [t("pg.ov.tanks"), net.summary.counts.tanks],
              [t("pg.ov.pipes"), net.summary.counts.pipes], [t("pg.ov.pumps"), net.summary.counts.pumps], [t("pg.net.valves"), net.summary.counts.valves]] as const).map(([k, v]) => (
              <div key={k}><dt className="text-dim">{k}</dt><dd className="font-mono text-base">{v}</dd></div>))}
          </dl>
          <p className="mt-2 text-[11px] text-dim">{t("pg.net.configured", { n: cfg.length, p: cfg.filter((s) => s.type === "pressure").length, f: cfg.filter((s) => s.type === "flow").length })}</p>
        </Panel>}
        <div className="grid grid-cols-2 gap-2">
          <Stat label={t("pg.net.pressure")} value={f?.summary.pressure_min_m != null ? `${f.summary.pressure_min_m.toFixed(1)} m` : "—"}
            sub={f ? t("pg.net.minStatus", { s: v(f.summary.pressure_status) }) : t("pg.net.min")} tone={f?.summary.pressure_status === "deviating" ? "warn" : "text"} />
          <Stat label={t("pg.ov.supply")} value={f?.summary.supply_total_L_s != null ? `${f.summary.supply_total_L_s.toFixed(0)} L/s` : "—"}
            sub={f ? t("pg.net.pumpsTanks", { s: v(f.summary.flow_status) }) : t("pg.net.pumpsTanks0")} tone={f?.summary.flow_status === "deviating" ? "warn" : "text"} />
          <Stat label={t("pg.ov.sensors")} value={f ? `${f.summary.active_sensors}/${f.summary.total_sensors}` : "—"} sub={t("pg.net.reporting")} tone={f && f.summary.active_sensors < f.summary.total_sensors ? "warn" : "text"} />
          <Stat label={t("pg.net.alerts")} value={f ? alerts : "—"} sub={f?.alert.active ? t("pg.net.anomaly") : t("pg.net.none")} tone={alerts ? "bad" : "ok"} />
        </div>
        <Panel title={chosen ? t("pg.net.sensorN", { id: chosen.id }) : node ? `${v(node.kind)} ${node.id}` : link ? `${v(link.kind)} ${link.id}` : t("pg.net.inspector")}>
          {chosen ? (
            <div className="space-y-2 text-sm">
              <div className="flex items-baseline justify-between"><span className="font-mono text-xl">{chosen.value === null ? t("pg.net.noData") : `${chosen.value.toFixed(chosen.type === "pressure" ? 1 : 2)} ${chosen.unit}`}</span>
                <Chip tone={chosen.status === "ok" ? "ok" : "bad"}>{v(chosen.status)}</Chip></div>
              <div className="text-xs text-dim">{t("pg.net.sensorAt", { type: v(chosen.type), where: chosen.node ? t("pg.net.node", { id: chosen.node }) : t("pg.net.link", { id: chosen.link ?? "" }), z: chosen.zone })}
                {chosen.expected !== null && <> · {t("pg.net.expects", { v: chosen.expected.toFixed(chosen.type === "pressure" ? 1 : 2), u: chosen.unit })}</>}</div>
              <SensorChart points={live.series[chosen.id] ?? []} unit={chosen.unit} label={chosen.id} />
              <div className="text-[11px] text-dim">{t("pg.net.updated", { t: new Date(chosen.last_updated_utc).toLocaleTimeString([], { hour12: false }), h: Math.floor(chosen.last_updated_sim_s / 3600) })}</div>
            </div>
          ) : node ? (
            <dl className="grid grid-cols-2 gap-1 text-xs"><dt className="text-dim">{t("pg.net.zone")}</dt><dd>{node.zone}</dd><dt className="text-dim">{t("pg.net.elevation")}</dt><dd>{node.elevation_m.toFixed(1)} m</dd>
              {node.base_demand_cmh != null && <><dt className="text-dim">{t("pg.net.baseDemand")}</dt><dd>{node.base_demand_cmh.toFixed(1)} m³/h</dd></>}
              {node.pressure_sensor && <><dt className="text-dim">{t("pg.net.sensor")}</dt><dd>{node.pressure_sensor}</dd></>}</dl>
          ) : link ? (
            <dl className="grid grid-cols-2 gap-1 text-xs"><dt className="text-dim">{t("pg.net.connects")}</dt><dd className="font-mono">{link.from} → {link.to}</dd><dt className="text-dim">{t("pg.net.role")}</dt><dd>{v(link.role)}</dd>
              {link.length_m != null && <><dt className="text-dim">{t("pg.net.length")}</dt><dd>{link.length_m.toFixed(0)} m</dd></>}
              {link.diameter_mm != null && <><dt className="text-dim">{t("pg.net.diameter")}</dt><dd>{link.diameter_mm} mm</dd></>}
              {link.flow_sensor && <><dt className="text-dim">{t("pg.net.sensor")}</dt><dd>{link.flow_sensor}</dd></>}</dl>
          ) : <p className="text-sm text-dim">{t("pg.net.select")}</p>}
        </Panel>
        <InjectedToggle />
        {suspects.label && <p className="text-xs text-warn">{t("pg.net.amber", { label: suspects.label, when: diag ? t("pg.net.atHour", { h: diag.diagnosis_time.hours.toFixed(0) }) : "" })} <Link href="/diagnosis" className="underline">{t("dash.nav.diagnosis")}</Link>.</p>}
        {sid && !suspects.label && <p className="text-xs text-dim">{f && !f.diagnosis_available
          ? <>{t("pg.net.early", { h: Math.floor(f.simulated_time_s / 3600), m: Math.ceil((54 - f.simulated_time_s / 3600) * 10 / 60) })}</>
          : <>{t("pg.net.waitDiag")}</>}</p>}
      </aside>
    </div>
  );
}

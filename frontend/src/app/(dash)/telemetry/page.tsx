"use client";
import Link from "next/link";
import { useState } from "react";
import { Chip, Empty, Panel } from "@/components/ui";
import SensorChart from "@/components/city/SensorChart";
import { useCity } from "@/lib/CityContext";
import { useI18n } from "@/lib/i18n";
import { useVal } from "@/lib/i18n/useVal";

export default function TelemetryPage() {
  const { sid, live, cfg } = useCity();
  const { t } = useI18n(); const v = useVal();
  const [pick, setPick] = useState<string | null>(null);
  const f = live.frame;
  if (!sid || !f) return (
    <div className="p-4">
      <Empty>{sid ? t("pg.tel.waiting") : <>{t("pg.tel.noLive")} <Link href="/scenario" className="text-accent underline">{t("pg.tel.startOne")}</Link> {t("pg.tel.toStream")}</>}</Empty>
      <p className="mt-3 text-xs text-dim">{t("pg.tel.configured", { n: cfg.length })}</p>
    </div>);
  const chosen = f.sensors.find((s) => s.id === (pick ?? f.sensors[0]?.id));
  const dig = (ty: string) => (ty === "pressure" ? 1 : 2);
  return (
    <div className="grid gap-3 p-3 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <Panel title={t("pg.tel.panel")} right={<span className="text-[11px] text-dim">{t("pg.tel.info", { r: f.refresh_interval_s, s: f.sample_interval_s, c: f.simulated_label })}</span>}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-dim"><th className="py-1 pr-3">{t("pg.tel.sensor")}</th><th className="pr-3">{t("pg.tel.type")}</th><th className="pr-3">{t("pg.tel.component")}</th><th className="pr-2 text-right">{t("pg.tel.reading")}</th><th className="pr-4">{t("pg.tel.unit")}</th><th className="pr-4 text-right">{t("pg.tel.model")}</th><th className="pr-3">{t("pg.tel.status")}</th><th>{t("pg.tel.updated")}</th></tr></thead>
            <tbody>{f.sensors.map((s) => (
              <tr key={s.id} onClick={() => setPick(s.id)} className={`cursor-pointer border-t border-line hover:bg-accent/5 ${chosen?.id === s.id ? "bg-accent/10" : ""}`}>
                <td className="py-1 pr-3 font-mono">{s.id}</td><td className="pr-3">{v(s.type)}</td><td className="pr-3 font-mono">{s.node ? t("pg.net.node", { id: s.node }) : t("pg.net.link", { id: s.link ?? "" })}</td>
                <td className="pr-2 text-right font-mono">{s.value === null ? t("pg.net.noData") : s.value.toFixed(dig(s.type))}</td><td className="pr-4 text-dim">{s.unit}</td>
                <td className="pr-4 text-right font-mono text-dim">{s.expected === null ? "—" : s.expected.toFixed(dig(s.type))}</td>
                <td className="pr-3"><Chip tone={s.status === "ok" ? "ok" : "bad"}>{v(s.status)}</Chip></td>
                <td className="font-mono text-dim">{new Date(s.last_updated_utc).toLocaleTimeString([], { hour12: false })}</td></tr>))}</tbody>
          </table>
        </div>
      </Panel>
      <Panel title={chosen ? t("pg.tel.trendOf", { id: chosen.id }) : t("pg.tel.trend")}>
        {chosen ? <>
          <SensorChart points={live.series[chosen.id] ?? []} unit={chosen.unit} label={chosen.id} />
          <p className="mt-2 text-[11px] text-dim">{t("pg.tel.note", { type: v(chosen.type), where: chosen.node ? t("pg.net.node", { id: chosen.node }) : t("pg.net.link", { id: chosen.link ?? "" }), z: chosen.zone })}</p>
        </> : <Empty>{t("pg.tel.selectSensor")}</Empty>}
      </Panel>
    </div>
  );
}

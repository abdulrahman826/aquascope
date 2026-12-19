"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { city } from "@/lib/city";
import { Chip, Panel, Stat } from "@/components/ui";
import { useCity } from "@/lib/CityContext";
import { useI18n } from "@/lib/i18n";
import { useVal } from "@/lib/i18n/useVal";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Ev = Record<string, any>;
const pct = (x: number | null | undefined) => (x == null ? "—" : `${(100 * x).toFixed(1)}%`);

export default function Overview() {
  const { net, cfg, sid, live, diag } = useCity();
  const { t } = useI18n(); const v = useVal();
  const [ev, setEv] = useState<Ev | null | "none">(null);
  useEffect(() => { let on = true; city.evaluation("test").then((e) => on && setEv(e)).catch(() => on && setEv("none")); return () => { on = false; }; }, []);
  const f = live.frame;
  const fam = ev && ev !== "none" ? ev.approaches?.fused?.family_4_faults_only : null;
  const loc = ev && ev !== "none" ? ev.leak_localisation?.methods?.[ev.leak_localisation.used_in_diagnosis ?? "physics"] : null;
  const c = net?.summary.counts;
  const stTone = ({ idle: "dim", connecting: "info", live: "ok", stale: "warn", disconnected: "bad", finished: "dim" } as const)[live.status];
  const top = diag?.location?.candidates[0];
  return (
    <div className="mx-auto max-w-6xl space-y-3 p-4">
      <div className="grid gap-3 md:grid-cols-3">
        <Panel title={t("pg.ov.r1net")} right={<Link href="/network" className="text-xs text-accent">{t("pg.ov.open")}</Link>}>
          {c ? <div className="grid grid-cols-3 gap-2">
            <Stat label={t("pg.ov.junctions")} value={c.junctions} /><Stat label={t("pg.ov.pipes")} value={c.pipes} /><Stat label={t("pg.ov.sensors")} value={cfg.length} sub={t("pg.ov.sensorsSub")} />
            <Stat label={t("pg.ov.reservoirs")} value={c.reservoirs} /><Stat label={t("pg.ov.tanks")} value={c.tanks} /><Stat label={t("pg.ov.pumps")} value={c.pumps} /></div>
            : <p className="text-sm text-dim">{t("pg.ov.loadingNet")}</p>}
          <p className="mt-2 text-[11px] text-dim">{t("pg.ov.verified", { id: net?.model_id ?? "" })}</p>
        </Panel>
        <Panel title={t("pg.ov.liveScenario")} right={<Link href={sid ? "/telemetry" : "/scenario"} className="text-xs text-accent">{sid ? t("pg.ov.telemetryLink") : t("pg.ov.startLink")}</Link>}>
          <div className="mb-2 flex items-center gap-2"><Chip tone={stTone}>{t(`status.${live.status}`)}</Chip>{f && <span className="text-xs text-dim">{t("pg.ov.simRefresh", { t: f.simulated_label, s: f.refresh_interval_s })}</span>}</div>
          {f ? <div className="grid grid-cols-2 gap-2">
            <Stat label={t("pg.ov.minPressure")} value={f.summary.pressure_min_m != null ? `${f.summary.pressure_min_m.toFixed(1)} m` : "—"} sub={v(f.summary.pressure_status)} />
            <Stat label={t("pg.ov.supply")} value={f.summary.supply_total_L_s != null ? `${f.summary.supply_total_L_s.toFixed(0)} L/s` : "—"} sub={v(f.summary.flow_status)} /></div>
            : <p className="text-sm text-dim">{t("pg.ov.noScenario")}</p>}
        </Panel>
        <Panel title={t("pg.ov.latest")} right={<Link href="/diagnosis" className="text-xs text-accent">{t("pg.ov.open")}</Link>}>
          {diag ? <div className="space-y-1 text-sm">
            <div className="text-lg font-medium capitalize">{t(`diag.${diag.family}`)}{diag.subtype ? <span className="ml-2 text-xs font-normal text-dim">{v(String(diag.subtype))}</span> : null}</div>
            {top && <div className="text-xs text-dim">{t("pg.ov.suspected", { kind: v(diag.location?.kind) })} <span className="font-mono text-fg">{top.id}</span></div>}
            <div className="text-xs text-dim">{t("pg.ov.decision")} <span className="text-fg">{t(`diag.${diag.recommendation.action.replace("-", "_")}`)}</span> · {t("pg.ov.fusedConf")} {diag.confidence.percent.toFixed(1)}%</div></div>
            : <p className="text-sm text-dim">{sid ? t("pg.ov.runHint") : t("pg.ov.startHint")}</p>}
        </Panel>
      </div>
      <Panel title={t("pg.ov.evalTitle")} right={<Link href="/benchmark" className="text-xs text-accent">{t("pg.ov.fullBench")}</Link>}>
        {ev === null ? <p className="text-sm text-dim">{t("pg.ov.loadingEval")}</p> : ev === "none" ? <p className="text-sm text-dim">{t("pg.ov.noEval")}</p> : (
          <div className="grid gap-2 sm:grid-cols-3">
            <Stat label={t("pg.ov.heldOut")} value={ev.counts?.evaluated_n ?? "—"} sub={t("pg.ov.target50")} />
            <Stat label={t("pg.ov.faultAcc")} value={fam ? <>{pct(fam.accuracy)}</> : "—"} sub={fam ? t("pg.ov.faultsTarget", { c: fam.correct, n: fam.n }) : t("pg.ov.target85")} tone={fam ? (fam.accuracy >= 0.85 ? "ok" : "bad") : "text"} />
            <Stat label={t("pg.ov.leak2")} value={loc ? pct(loc.within_2_hops?.rate) : "—"} sub={loc ? `${loc.within_2_hops?.numerator}/${loc.within_2_hops?.denominator} · ${t("pg.ov.target70")}` : t("pg.ov.target70")} tone={loc ? (loc.within_2_hops?.rate >= 0.7 ? "ok" : "bad") : "text"} />
          </div>)}
        <p className="mt-2 text-[11px] text-dim">{t("pg.ov.synthNote")}</p>
      </Panel>
    </div>
  );
}

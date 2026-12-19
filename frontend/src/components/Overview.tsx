"use client";
import { useState } from "react";
import type { AppState, CityState } from "@/app/net1/page";
import type { MapHighlights } from "./NetworkMap";
import { Button, Chip, Empty, Panel, STATUS, type Tone } from "./ui";
import { fx, hours, NET1_PRESSURE_UNIT as PU } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import CityMap, { type Selection } from "@/components/city/CityMap";

type Go = (t: "Overview" | "Network" | "Telemetry" | "Diagnosis" | "Investigation" | "Experiments") => void;

function InlineMetric({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <span className="flex items-baseline gap-1.5">
      <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-dim/50">{label}</span>
      <span className={`font-mono text-[11px] ${tone ?? "text-fg"}`}>{value}</span>
    </span>
  );
}

export default function Overview({ s, hl, cs, go, onCityNetwork }: { s: AppState; hl: MapHighlights; cs: CityState; go: Go; onCityNetwork?: () => void }) {
  const { t } = useI18n();
  const [citySel, setCitySel] = useState<Selection>(null);

  // ── city data (from shared hook) ────────────────────────────────────────────
  const cityReadings = cs.readings;
  const cityAlerts   = cs.frame?.summary.active_alerts ?? 0;
  const junctions    = cs.net?.summary.counts.junctions ?? null;

  // ── Net1 data ───────────────────────────────────────────────────────────────
  const d = s.diag, tel = s.tel;
  const last = tel ? tel.telemetry.time.length - 1 : 0;
  const pumpQ = tel ? tel.telemetry.flow["9"][last] : null;
  const tankQ = tel ? tel.telemetry.flow["110"][last] : null;
  const st = d ? STATUS[d.status] : null;
  const lead = d?.hypotheses[0];

  const alerts: { tone: Tone; text: string }[] = [];
  if (d?.detection.alarm) alerts.push({
    tone: "warn",
    text: `Anomaly alarm at t = ${hours(d.detection.first_alarm_time!).toFixed(1)} h (${d.detection.n_alarm_episodes} episode${d.detection.n_alarm_episodes === 1 ? "" : "s"})`,
  });
  if (d && d.status !== "CONFIDENT") alerts.push({ tone: st!.tone, text: d.reason });
  if (d && d.status === "CONFIDENT" && lead && lead.event_class !== "normal") alerts.push({
    tone: "bad",
    text: `${lead.label} (p = ${lead.probability.toFixed(2)})${lead.candidate_locations.length ? ` — ${lead.candidate_locations.join(", ")}` : ""}`,
  });
  for (const [id, tone] of Object.entries(hl.sensorTone ?? {})) {
    if (tone !== "ok") alerts.push({ tone: tone as Tone, text: `Sensor ${id}: abnormal residual or health flag` });
  }

  return (
    <div className="flex flex-col gap-3">
      {/* Compact status strip */}
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-b border-line pb-3">
        <InlineMetric
          label={t("overview.backend")}
          value={s.health?.status ?? "—"}
          tone={s.health?.status === "ok" ? "text-ok" : "text-warn"}
        />
        <span className="text-line">|</span>
        <InlineMetric
          label={t("overview.diagnosis")}
          value={d ? d.status.replace(/_/g, " ") : t("header.noScenario")}
          tone={st ? { ok: "text-ok", warn: "text-warn", bad: "text-bad", info: "text-accent", text: "text-fg", dim: "text-dim" }[st.tone] : "text-dim/50"}
        />
        <span className="text-line">|</span>
        <InlineMetric
          label={t("overview.pumpP9")}
          value={pumpQ == null ? "—" : `${fx(pumpQ, 1)} L/s`}
          tone={pumpQ != null && pumpQ > 1 ? "text-accent" : "text-dim/70"}
        />
        <span className="text-line">|</span>
        <InlineMetric
          label={t("overview.tankT2")}
          value={tankQ == null ? "—" : `${fx(Math.abs(tankQ), 1)} L/s`}
          tone="text-dim/70"
        />
        {s.sid && (
          <>
            <span className="text-line">|</span>
            <InlineMetric label={t("overview.scenLabel")} value={s.sid} />
          </>
        )}
      </div>

      {/* Main 3:2 layout */}
      <div className="grid gap-3 lg:grid-cols-[3fr_2fr]">

        {/* Left — dominant city map */}
        <Panel
          title={cs.net ? `${cs.net.model_id} · ${junctions} ${t("city.junctions")} · GNN+GRU` : t("overview.cityNetwork")}
          right={
            <div className="flex items-center gap-2">
              {cs.frame && (
                <Chip tone={cityAlerts > 0 ? "bad" : "ok"}>
                  {cityAlerts > 0 ? `${cityAlerts} alert${cityAlerts > 1 ? "s" : ""}` : t("header.nominal")}
                </Chip>
              )}
              {onCityNetwork && <Button variant="ghost" onClick={onCityNetwork}>{t("overview.liveView")}</Button>}
            </div>
          }
        >
          <div className="relative h-[420px]">
            {cs.net
              ? <CityMap net={cs.net} readings={cityReadings} configured={cs.cfg}
                  selection={citySel} onSelect={setCitySel}
                  candidatePipes={cs.candidatePipes} candidateNodes={cs.candidateNodes} suspectSensors={cs.suspectSensors} />
              : <div className="grid h-full place-items-center text-sm text-dim animate-pulse">{t("city.loadingNetwork")}</div>
            }
          </div>
          {/* Live metrics strip */}
          {cs.frame && (
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 border-t border-line pt-2">
              <InlineMetric label="PRESSURE MIN"
                value={cs.frame.summary.pressure_min_m != null ? `${cs.frame.summary.pressure_min_m.toFixed(1)} m` : "—"}
                tone={cs.frame.summary.pressure_status === "deviating" ? "text-warn" : undefined} />
              <span className="text-line">|</span>
              <InlineMetric label="SUPPLY"
                value={cs.frame.summary.supply_total_L_s != null ? `${cs.frame.summary.supply_total_L_s.toFixed(0)} L/s` : "—"} />
              <span className="text-line">|</span>
              <InlineMetric label="SENSORS"
                value={`${cs.frame.summary.active_sensors}/${cs.frame.summary.total_sensors}`}
                tone={cs.frame.summary.active_sensors < cs.frame.summary.total_sensors ? "text-warn" : undefined} />
              <span className="text-line">|</span>
              <InlineMetric label="SIM TIME" value={cs.frame.simulated_label} />
            </div>
          )}
        </Panel>

        {/* Right — information stack */}
        <div className="flex flex-col gap-3">

          {/* Assessment */}
          <Panel title={t("overview.currentAssessment")}>
            {!d ? (
              <div className="py-2">
                <p className="font-mono text-[11px] text-dim/60">{t("overview.noScenarioLoaded")}</p>
                <button
                  className="mt-2 font-mono text-[11px] text-accent underline-offset-2 hover:underline"
                  onClick={() => go("Experiments")}
                >
                  {t("overview.injectEvent")}
                </button>
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                {/* Status badge */}
                <div className="flex items-start gap-3">
                  <Chip tone={st!.tone}>{d.status.replace(/_/g, " ")}</Chip>
                  <p className="text-[11px] text-dim leading-tight">{d.reason}</p>
                </div>
                {/* Lead hypothesis */}
                {lead && lead.event_class !== "normal" && (
                  <div className="border-l border-accent/30 pl-3">
                    <div className="font-mono text-xs text-fg">{lead.label}</div>
                    <div className="mt-0.5 font-mono text-[10px] text-dim">
                      p = {lead.probability.toFixed(3)}
                      {lead.candidate_locations.length > 0 && (
                        <span className="ml-2">· candidates: {lead.candidate_locations.slice(0, 4).join(", ")}{lead.candidate_locations.length > 4 ? "…" : ""}</span>
                      )}
                    </div>
                  </div>
                )}
                {lead && lead.event_class === "normal" && (
                  <p className="font-mono text-xs text-ok">{t("overview.normalOp")}</p>
                )}
              </div>
            )}
          </Panel>

          {/* Active alerts */}
          <Panel title={t("overview.activeAlerts")}>
            {!d ? (
              <Empty>{t("overview.loadScenario")}</Empty>
            ) : alerts.length === 0 ? (
              <p className="font-mono text-[11px] text-ok">{t("overview.allClear")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {alerts.map((a, i) => (
                  <li key={i} className="flex gap-2">
                    <Chip tone={a.tone}>{a.tone === "bad" ? "alarm" : a.tone === "warn" ? "warn" : "info"}</Chip>
                    <span className="text-[11px] text-dim leading-tight">{a.text}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {/* Sensor health table */}
          <Panel title={t("overview.sensorHealth")}>
            {!d ? (
              <Empty>{t("overview.evalSensors")}</Empty>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-[11px]">
                  <thead className="text-left font-mono text-[9px] uppercase tracking-[0.14em] text-dim/60">
                    <tr>
                      <th className="pb-2">{t("overview.id")}</th>
                      <th className="pb-2">{t("overview.shift")}</th>
                      <th className="pb-2">{t("overview.noise")}</th>
                      <th className="pb-2">{t("overview.frozen")}</th>
                      <th className="pb-2">{t("overview.state")}</th>
                    </tr>
                  </thead>
                  <tbody className="font-mono">
                    {s.net?.sensors.pressure.map((id) => (
                      <tr key={id} className="border-t border-line">
                        <td className="py-1.5 text-dim/80">P-{id}</td>
                        <td className="py-1.5">{fx(d.features[`shift_${id}`], 2)} {PU}</td>
                        <td className="py-1.5">{fx(d.features[`noise_ratio_${id}`], 2)}</td>
                        <td className="py-1.5">{(100 * d.features[`stuck_${id}`]).toFixed(0)}%</td>
                        <td className="py-1.5">
                          <Chip tone={hl.sensorTone?.[id] ?? "dim"}>
                            {hl.sensorTone?.[id] ?? "—"}
                          </Chip>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-2 font-mono text-[9px] text-dim/40">
                  {t("overview.sigma")} {fx(Number(d.physics.indicators.pressure_sigma_m), 2)} {PU} {t("overview.atMismatch")}
                </p>
              </div>
            )}
          </Panel>

          {/* Recent scenarios */}
          <Panel
            title={t("overview.recentScenarios")}
            right={<Button variant="ghost" onClick={() => go("Experiments")}>{t("overview.new")}</Button>}
          >
            {s.scenarios.length === 0 ? (
              <Empty>{t("overview.noScenarios")}</Empty>
            ) : (
              <ul className="flex max-h-48 flex-col gap-0.5 overflow-y-auto">
                {s.scenarios.slice(0, 10).map((x) => (
                  <li key={x.scenario_id}>
                    <button
                      onClick={() => s.load(x.scenario_id)}
                      className={`flex w-full items-center justify-between px-2 py-1.5 text-left transition-colors hover:bg-line/30 ${x.scenario_id === s.sid ? "bg-accent/5 text-accent" : ""}`}
                    >
                      <span className="font-mono text-[10px]">{x.scenario_id}</span>
                      <span className="font-mono text-[9px] text-dim/60">
                        {x.spec.mismatch * 100}% · seed {x.spec.seed}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>

    </div>
  );
}

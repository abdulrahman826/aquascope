"use client";
import type { AppState } from "@/app/page";
import NetworkMap, { type MapHighlights } from "./NetworkMap";
import { Button, Chip, Empty, Panel, STATUS, type Tone } from "./ui";
import { fx, hours } from "@/lib/api";

type Go = (t: "Overview" | "Network" | "Telemetry" | "Diagnosis" | "Investigation" | "Experiments") => void;

function InlineMetric({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <span className="flex items-baseline gap-1.5">
      <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-dim/50">{label}</span>
      <span className={`font-mono text-[11px] ${tone ?? "text-fg"}`}>{value}</span>
    </span>
  );
}

export default function Overview({ s, hl, go }: { s: AppState; hl: MapHighlights; go: Go }) {
  const d = s.diag, t = s.tel;
  const last = t ? t.telemetry.time.length - 1 : 0;
  const pumpQ = t ? t.telemetry.flow["9"][last] : null;
  const tankQ = t ? t.telemetry.flow["110"][last] : null;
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
          label="BACKEND"
          value={s.health?.status ?? "—"}
          tone={s.health?.status === "ok" ? "text-ok" : "text-warn"}
        />
        <span className="text-line">|</span>
        <InlineMetric
          label="DIAGNOSIS"
          value={d ? d.status.replace(/_/g, " ") : "no scenario"}
          tone={st ? { ok: "text-ok", warn: "text-warn", bad: "text-bad", info: "text-accent", text: "text-fg", dim: "text-dim" }[st.tone] : "text-dim/50"}
        />
        <span className="text-line">|</span>
        <InlineMetric
          label="PUMP P9"
          value={pumpQ == null ? "—" : `${fx(pumpQ, 1)} L/s`}
          tone={pumpQ != null && pumpQ > 1 ? "text-accent" : "text-dim/70"}
        />
        <span className="text-line">|</span>
        <InlineMetric
          label="TANK T2"
          value={tankQ == null ? "—" : `${fx(Math.abs(tankQ), 1)} L/s`}
          tone="text-dim/70"
        />
        {s.sid && (
          <>
            <span className="text-line">|</span>
            <InlineMetric label="SCENARIO" value={s.sid} />
          </>
        )}
      </div>

      {/* Main 3:2 layout */}
      <div className="grid gap-3 lg:grid-cols-[3fr_2fr]">

        {/* Left — dominant map */}
        <Panel
          title="Net1 · Epanet benchmark network"
          right={<Button variant="ghost" onClick={() => go("Network")}>Explorer →</Button>}
        >
          {s.net
            ? <NetworkMap net={s.net} h={hl} />
            : <Empty>Loading topology…</Empty>
          }
        </Panel>

        {/* Right — information stack */}
        <div className="flex flex-col gap-3">

          {/* Assessment */}
          <Panel title="Current assessment">
            {!d ? (
              <div className="py-2">
                <p className="font-mono text-[11px] text-dim/60">No scenario loaded.</p>
                <button
                  className="mt-2 font-mono text-[11px] text-accent underline-offset-2 hover:underline"
                  onClick={() => go("Experiments")}
                >
                  Inject an event →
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
                  <p className="font-mono text-xs text-ok">Normal operating conditions.</p>
                )}
              </div>
            )}
          </Panel>

          {/* Active alerts */}
          <Panel title="Active alerts">
            {!d ? (
              <Empty>Load a scenario to see alerts.</Empty>
            ) : alerts.length === 0 ? (
              <p className="font-mono text-[11px] text-ok">All clear — residuals within range.</p>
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
          <Panel title="Pressure sensor health">
            {!d ? (
              <Empty>Load a scenario to evaluate sensors.</Empty>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-[11px]">
                  <thead className="text-left font-mono text-[9px] uppercase tracking-[0.14em] text-dim/60">
                    <tr>
                      <th className="pb-2">ID</th>
                      <th className="pb-2">Shift</th>
                      <th className="pb-2">Noise</th>
                      <th className="pb-2">Frozen</th>
                      <th className="pb-2">State</th>
                    </tr>
                  </thead>
                  <tbody className="font-mono">
                    {s.net?.sensors.pressure.map((id) => (
                      <tr key={id} className="border-t border-line">
                        <td className="py-1.5 text-dim/80">P-{id}</td>
                        <td className="py-1.5">{fx(d.features[`shift_${id}`], 2)} m</td>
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
                  σ ≈ {fx(Number(d.physics.indicators.pressure_sigma_m), 2)} m at this mismatch level
                </p>
              </div>
            )}
          </Panel>

          {/* Recent scenarios */}
          <Panel
            title="Recent scenarios"
            right={<Button variant="ghost" onClick={() => go("Experiments")}>New</Button>}
          >
            {s.scenarios.length === 0 ? (
              <Empty>None yet.</Empty>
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

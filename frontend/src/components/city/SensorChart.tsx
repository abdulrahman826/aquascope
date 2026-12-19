"use client";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Point } from "@/lib/useLive";
import { useI18n } from "@/lib/i18n";

const hhmm = (h: number) => `D${Math.floor(h / 24) + 1} ${String(Math.floor(h % 24)).padStart(2, "0")}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`;

/** Last 48 h of one sensor against the physics model's expectation. A missing reading is a gap in the line, never a filled value. */
export default function SensorChart({ points, unit, label }: { points: Point[]; unit: string; label: string }) {
  const missing = points.filter((p) => p.v === null).length;
  const { t } = useI18n();
  return (
    <figure className="m-0">
      <div className="h-44 w-full" role="img" aria-label={t("pg.chart.trend", { l: label, u: unit })}>
        <ResponsiveContainer>
          <LineChart data={points} margin={{ top: 6, right: 8, bottom: 0, left: -4 }}>
            <CartesianGrid stroke="#dde4ed" strokeDasharray="2 4" vertical={false} />
            <XAxis dataKey="h" type="number" domain={["dataMin", "dataMax"]} tickFormatter={hhmm} minTickGap={48} tickLine={false} axisLine={{ stroke: "#dde4ed" }} />
            <YAxis domain={["auto", "auto"]} tickFormatter={(v: number) => v.toFixed(1)} width={44} tickLine={false} axisLine={false} />
            <Tooltip contentStyle={{ background: "#ffffff", border: "1px solid #dde4ed", borderRadius: 0, fontSize: 11, color: "#0d1117" }} labelFormatter={(h) => hhmm(Number(h))}
              formatter={(v, n) => [v === null || v === undefined ? "no data" : `${Number(v).toFixed(2)} ${unit}`, n === "v" ? "measured" : "model"]} />
            <Line dataKey="e" stroke="#94a3b8" strokeDasharray="4 3" dot={false} strokeWidth={1.4} isAnimationActive={false} name="e" />
            <Line dataKey="v" stroke="#0369a1" dot={false} strokeWidth={1.8} connectNulls={false} isAnimationActive={false} name="v" />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-1 flex gap-3 text-[10px] text-dim">
        <span><span className="mr-1 inline-block h-0.5 w-4 bg-accent align-middle" />{t("pg.chart.measured", { u: unit })}</span>
        <span><span className="mr-1 inline-block h-0.5 w-4 border-t border-dashed border-dim align-middle" />{t("pg.chart.expected")}</span>
        {missing > 0 && <span className="text-warn">{t("pg.chart.missing", { n: missing })}</span>}
      </figcaption>
    </figure>
  );
}

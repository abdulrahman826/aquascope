"use client";
import { useMemo, useRef, useState } from "react";
import type { CSensor, CNetwork, CNode, Reading } from "@/lib/city";
import type { Suspects } from "@/lib/CityContext";
import { useI18n } from "@/lib/i18n";

export type Selection = { kind: "sensor" | "node" | "link"; id: string } | null;
type Tone = "ok" | "warn" | "bad";
const TONE: Record<Tone, string> = { ok: "#0369a1", warn: "#b45309", bad: "#dc2626" };

// Brighter palette for highlighted states
const CAND_COLOR   = "#ea580c"; // orange-600 — candidate pipe / node
const SUSPECT_COLOR = "#d97706"; // amber-600  — suspect sensor

function sensorTone(r: Reading | undefined): Tone {
  if (!r || r.status !== "ok" || r.value === null) return "bad";
  if (r.expected === null) return "ok";
  const dev = Math.abs(r.value - r.expected);
  const lim = r.type === "pressure" ? 1.5 : Math.max(0.05 * Math.abs(r.expected), 0.5);
  return dev > lim ? "warn" : "ok";
}

/** Network map (SVG). Coordinates come from Core's /api/city/network and /api/city/sensors; nothing is placed by the client. */
/** Map Core's diagnosis (CityContext `suspects`) to the three highlight lists CityMap draws. A zone suspect tints every junction in the zone. */
export function suspectProps(net: CNetwork | null, s: Suspects) {
  const zone = s.zone && net ? net.nodes.filter((n) => n.zone === s.zone).map((n) => n.id) : [];
  return { candidatePipes: s.links, candidateNodes: [...s.nodes, ...zone], suspectSensors: s.sensors };
}

export default function CityMap({ net, readings, configured = [], selection, onSelect, candidatePipes, candidateNodes = [], suspectSensors = [], injected }: {
  net: CNetwork; readings: Reading[]; configured?: CSensor[]; selection: Selection; onSelect: (s: Selection) => void;
  candidatePipes: string[]; candidateNodes?: string[]; suspectSensors?: string[];
  /** The facilitator's Scenario-lab input (never from Core). Drawn in red only when the caller passes it. */
  injected?: Suspects;
}) {
  const inj = injected;
  const nodes    = useMemo(() => Object.fromEntries(net.nodes.map((n) => [n.id, n])), [net]);
  const candSet  = useMemo(() => new Set(candidatePipes),  [candidatePipes]);
  const candNodes = useMemo(() => new Set(candidateNodes), [candidateNodes]);
  const suspSet  = useMemo(() => new Set(suspectSensors),  [suspectSensors]);

  const box = useMemo(() => {
    const xs = net.nodes.map((n) => n.x), ys = net.nodes.map((n) => -n.y);
    const pad = 260;
    return { x: Math.min(...xs) - pad, y: Math.min(...ys) - pad, w: Math.max(...xs) - Math.min(...xs) + 2 * pad, h: Math.max(...ys) - Math.min(...ys) + 2 * pad };
  }, [net]);
  const [view, setView] = useState(box);
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean } | null>(null);
  const svg  = useRef<SVGSVGElement>(null);
  const unit = view.w / 700;
  const byId = useMemo(() => Object.fromEntries(readings.map((r) => [r.id, r])), [readings]);

  const hasHighlights = candidatePipes.length > 0 || candidateNodes.length > 0 || suspectSensors.length > 0;

  const zoom = (f: number, cx = view.x + view.w / 2, cy = view.y + view.h / 2) => {
    const w = Math.min(box.w * 1.2, Math.max(box.w / 8, view.w * f)), h = w * (box.h / box.w);
    setView({ x: cx - ((cx - view.x) * w) / view.w, y: cy - ((cy - view.y) * h) / view.h, w, h });
  };
  const toMap = (e: { clientX: number; clientY: number }) => {
    const r = svg.current!.getBoundingClientRect();
    return { x: view.x + ((e.clientX - r.left) / r.width) * view.w, y: view.y + ((e.clientY - r.top) / r.height) * view.h };
  };
  const tip = (e: React.PointerEvent, text: string) => {
    const r = svg.current!.getBoundingClientRect();
    setHover({ x: e.clientX - r.left, y: e.clientY - r.top, text });
  };
  const sel = (s: Selection) => (e: React.MouseEvent) => { e.stopPropagation(); if (!drag.current?.moved) onSelect(s); };

  return (
    <div className="relative h-full w-full select-none">
      <svg ref={svg} role="img" aria-label="Water network map with sensor positions"
        viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
        className="h-full w-full touch-none cursor-grab active:cursor-grabbing"
        style={{ background: "#f4f8fc" }}
        preserveAspectRatio="xMidYMid meet"
        onWheel={(e) => { const p = toMap(e); zoom(e.deltaY > 0 ? 1.15 : 0.87, p.x, p.y); }}
        onPointerDown={(e) => { (e.target as Element).setPointerCapture?.(e.pointerId); drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false }; }}
        onPointerMove={(e) => {
          const d = drag.current; if (!d) return;
          const r = svg.current!.getBoundingClientRect();
          const dx = ((e.clientX - d.x) / r.width) * view.w, dy = ((e.clientY - d.y) / r.height) * view.h;
          if (Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) > 4) d.moved = true;
          if (d.moved) setView((v) => ({ ...v, x: d.vx - dx, y: d.vy - dy }));
        }}
        onPointerUp={() => { setTimeout(() => (drag.current = null), 0); }}
        onClick={() => { if (!drag.current?.moved) onSelect(null); }}>

        {/* ── pipes / links ───────────────────────────────────────────────── */}
        {net.links.map((l) => {
          const a = nodes[l.from], b = nodes[l.to];
          if (!a || !b) return null;
          const isSel  = selection?.kind === "link" && selection.id === l.id;
          const isCand = candSet.has(l.id);
          const baseW  = l.kind === "pump" ? 5 : l.role === "transfer" ? 4.2 : l.role === "main" ? 3 : l.role === "spur" ? 1.2 : 1.8;

          // Dim non-highlighted links when any highlights are active
          const baseOpacity = hasHighlights && !isCand && !isSel ? 0.35 : 0.9;

          return (
            <g key={l.id}>
              {inj?.links.includes(l.id) && <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y} stroke="#f87171" strokeWidth={(baseW + 13) * unit * 0.8} strokeLinecap="round" opacity={0.55} pointerEvents="none" />}
              {/* base pipe */}
              <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y}
                stroke={isSel ? "#0369a1" : l.kind === "pump" ? "#2563eb" : "#7a9db8"}
                strokeWidth={baseW * unit * 0.8} strokeLinecap="round" opacity={baseOpacity} />

              {/* candidate pipe — wide orange glow + pulsing overlay */}
              {isCand && <>
                {/* outer glow */}
                <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y}
                  stroke={CAND_COLOR} strokeWidth={(baseW + 6) * unit} strokeLinecap="round" opacity={0.25} pointerEvents="none">
                  <animate attributeName="opacity" values="0.25;0.08;0.25" dur="1.3s" repeatCount="indefinite" />
                </line>
                {/* sharp coloured pipe */}
                <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y}
                  stroke={CAND_COLOR} strokeWidth={(baseW + 2.5) * unit} strokeLinecap="round" opacity={1} pointerEvents="none" />
                {/* dashed marching overlay */}
                <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y}
                  stroke="#fff" strokeWidth={1.6 * unit} strokeLinecap="round" opacity={0.7}
                  strokeDasharray={`${8 * unit} ${12 * unit}`} pointerEvents="none">
                  <animate attributeName="stroke-dashoffset" from="0" to={`${-20 * unit}`} dur="0.9s" repeatCount="indefinite" />
                </line>
              </>}

              {/* hit target */}
              <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y} stroke="transparent" strokeWidth={14 * unit}
                onClick={sel({ kind: "link", id: l.id })}
                onPointerMove={(e) => tip(e, `${l.kind === "pump" ? "Pump" : "Pipe"} ${l.id} · ${l.role}${l.diameter_mm ? ` · DN${l.diameter_mm}` : ""}${isCand ? " — SUSPECT" : ""}`)}
                onPointerLeave={() => setHover(null)} style={{ cursor: "pointer" }} />

              {/* pump symbol */}
              {l.kind === "pump" && <circle cx={(a.x + b.x) / 2} cy={-(a.y + b.y) / 2} r={9 * unit}
                fill="#f0f5fa" stroke="#2563eb" strokeWidth={2 * unit} pointerEvents="none" />}
            </g>
          );
        })}

        {/* ── nodes ───────────────────────────────────────────────────────── */}
        {net.nodes.map((n: CNode) => {
          const isSel      = selection?.kind === "node" && selection.id === n.id;
          const isCandNode = candNodes.has(n.id);
          const dimmed     = hasHighlights && !isCandNode && !isSel && n.kind === "junction";
          const common = {
            onClick: sel({ kind: "node", id: n.id }),
            onPointerMove: (e: React.PointerEvent) => tip(e, `${n.kind} ${n.id} · ${n.elevation_m.toFixed(0)} m${isCandNode ? " — SUSPECT LOCATION" : ""}`),
            onPointerLeave: () => setHover(null),
            style: { cursor: "pointer" },
          };

          if (n.kind === "junction") {
            const r = (isSel ? 7 : isCandNode ? 7 : 4.2) * unit;
            const red = !!inj && (inj.nodes.includes(n.id) || (!!inj.zone && n.zone === inj.zone));
            return (
              <g key={n.id} opacity={dimmed ? 0.3 : 1}>
                {red && <circle cx={n.x} cy={-n.y} r={(inj!.zone ? 11 : 20) * unit} fill="#f87171" fillOpacity={0.22} stroke="#f87171" strokeWidth={(inj!.zone ? 1.4 : 3) * unit} pointerEvents="none" />}
                {/* pulsing rings for candidate */}
                {isCandNode && <>
                  <circle cx={n.x} cy={-n.y} r={18 * unit} fill="none" stroke={CAND_COLOR} strokeWidth={2 * unit} opacity={0} pointerEvents="none">
                    <animate attributeName="r"       from={`${10 * unit}`} to={`${22 * unit}`} dur="1.5s" repeatCount="indefinite" />
                    <animate attributeName="opacity" values="0.7;0"                             dur="1.5s" repeatCount="indefinite" />
                  </circle>
                  <circle cx={n.x} cy={-n.y} r={13 * unit} fill="none" stroke={CAND_COLOR} strokeWidth={1.5 * unit} opacity={0} pointerEvents="none">
                    <animate attributeName="r"       from={`${10 * unit}`} to={`${22 * unit}`} dur="1.5s" begin="0.5s" repeatCount="indefinite" />
                    <animate attributeName="opacity" values="0.5;0"                             dur="1.5s" begin="0.5s" repeatCount="indefinite" />
                  </circle>
                </>}
                {/* node fill */}
                <circle cx={n.x} cy={-n.y} r={r}
                  fill={isCandNode ? "#fff7ed" : isSel ? "#0369a1" : "#c5d5e4"}
                  stroke={isCandNode ? CAND_COLOR : isSel ? "#0369a1" : "none"}
                  strokeWidth={isCandNode ? 2.8 * unit : 0}
                  {...common} />
              </g>
            );
          }
          if (n.kind === "tank")
            return <rect key={n.id} x={n.x - 11 * unit} y={-n.y - 11 * unit} width={22 * unit} height={22 * unit}
              fill="#e8f2fb" stroke={isSel ? "#0369a1" : "#15803d"} strokeWidth={2.4 * unit} {...common} />;

          const p = `${n.x},${-n.y - 13 * unit} ${n.x - 12 * unit},${-n.y + 10 * unit} ${n.x + 12 * unit},${-n.y + 10 * unit}`;
          return <polygon key={n.id} points={p} fill="#e8f2fb" stroke={isSel ? "#0369a1" : "#2563eb"} strokeWidth={2.4 * unit} {...common} />;
        })}

        {/* ── sensors ─────────────────────────────────────────────────────── */}
        {(readings.length ? readings : configured.map((c) => ({ ...c, value: null, expected: null, status: "idle" as const }))).map((r) => {
          const idle    = (r.status as string) === "idle";
          const isSusp  = suspSet.has(r.id);
          const tone    = isSusp ? "warn" : sensorTone(byId[r.id]);
          const isAnom  = !idle && tone !== "ok";
          const stroke  = idle ? "#94a3b8" : TONE[tone];
          const on      = selection?.kind === "sensor" && selection.id === r.id;
          // Larger when anomalous, even larger when suspect
          const baseSize = on ? 13 : isSusp ? 13 : isAnom ? 11.5 : 9.5;
          const s        = baseSize * unit;
          const x = r.x, y = -r.y;
          const common = {
            onClick: sel({ kind: "sensor", id: r.id }),
            onPointerMove: (e: React.PointerEvent) => tip(e,
              `${r.id} · ${r.type}${isSusp ? " — SUSPECT" : ""} · ${idle ? "awaiting scenario" : r.value === null ? "no data" : `${r.value.toFixed(r.type === "pressure" ? 1 : 2)} ${r.unit}`}`),
            onPointerLeave: () => setHover(null),
            style: { cursor: "pointer" },
          };

          // Dim ok sensors when any highlight is active
          const dimmed = hasHighlights && !isSusp && !isAnom && !on && !idle;

          return (
            <g key={r.id} opacity={dimmed ? 0.4 : 1}>
              {inj?.sensors.includes(r.id) && <circle cx={x} cy={y} r={s * 2.8} fill="#f87171" fillOpacity={0.2} stroke="#f87171" strokeWidth={3 * unit} pointerEvents="none" />}
              {/* suspect pulse rings */}
              {isSusp && <>
                <circle cx={x} cy={y} r={0} fill="none" stroke={SUSPECT_COLOR} strokeWidth={2 * unit} opacity={0} pointerEvents="none">
                  <animate attributeName="r"       from={`${13 * unit}`} to={`${24 * unit}`} dur="1.2s" repeatCount="indefinite" />
                  <animate attributeName="opacity" values="0.8;0"                             dur="1.2s" repeatCount="indefinite" />
                </circle>
                <circle cx={x} cy={y} r={0} fill="none" stroke={SUSPECT_COLOR} strokeWidth={1.5 * unit} opacity={0} pointerEvents="none">
                  <animate attributeName="r"       from={`${13 * unit}`} to={`${24 * unit}`} dur="1.2s" begin="0.4s" repeatCount="indefinite" />
                  <animate attributeName="opacity" values="0.5;0"                             dur="1.2s" begin="0.4s" repeatCount="indefinite" />
                </circle>
              </>}
              {/* anomalous sensor — single slow pulse */}
              {!isSusp && isAnom && (
                <circle cx={x} cy={y} r={0} fill="none" stroke={stroke} strokeWidth={1.5 * unit} opacity={0} pointerEvents="none">
                  <animate attributeName="r"       from={`${s}`} to={`${s * 1.9}`} dur="2s" repeatCount="indefinite" />
                  <animate attributeName="opacity" values="0.5;0"                   dur="2s" repeatCount="indefinite" />
                </circle>
              )}
              {/* sensor shape */}
              {r.type === "pressure"
                ? <circle cx={x} cy={y} r={s} fill="#ffffff" stroke={stroke}
                    strokeWidth={(on || isSusp ? 3.6 : isAnom ? 3 : 2.4) * unit} {...common} />
                : <rect x={x - s} y={y - s} width={2 * s} height={2 * s}
                    transform={`rotate(45 ${x} ${y})`} fill="#ffffff" stroke={stroke}
                    strokeWidth={(on || isSusp ? 3.6 : isAnom ? 3 : 2.4) * unit} {...common} />}
            </g>
          );
        })}
      </svg>

      {/* zoom controls */}
      <div className="absolute right-2 top-2 flex flex-col gap-1">
        {([["+", () => zoom(0.8)], ["−", () => zoom(1.25)], ["⟲", () => setView(box)]] as const).map(([t, f]) => (
          <button key={t} type="button"
            aria-label={t === "+" ? "Zoom in" : t === "−" ? "Zoom out" : "Reset view"}
            onClick={f}
            className="h-7 w-7 rounded border border-line bg-panel/90 text-sm text-fg hover:border-accent/60">
            {t}
          </button>
        ))}
      </div>

      {/* tooltip */}
      {hover && (
        <div className="pointer-events-none absolute z-10 rounded border border-line bg-panel px-2 py-1 text-[11px] text-fg shadow"
          style={{ left: Math.min(hover.x + 12, 9999), top: hover.y + 12 }}>
          {hover.text}
        </div>
      )}

      <Legend hasHighlights={hasHighlights} showInjected={!!inj && !!inj.label} />
    </div>
  );
}

function Item({ children, label }: { children: React.ReactNode; label: string }) {
  return <span className="flex items-center gap-1.5">{children}<span>{label}</span></span>;
}

function Legend({ hasHighlights, showInjected }: { hasHighlights: boolean; showInjected: boolean }) {
  const { t } = useI18n();
  return (
    <div className="absolute bottom-2 left-2 flex max-w-[calc(100%-1rem)] flex-wrap items-center gap-x-3 gap-y-1 rounded border border-line bg-panel/90 px-2.5 py-1.5 text-[10px] text-dim">
      <Item label={t("pg.map.okSensor")}><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="#fff" stroke="#0369a1" strokeWidth="2" /></svg></Item>
      <Item label={t("pg.map.deviating")}><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="#fff" stroke="#b45309" strokeWidth="2.5" /></svg></Item>
      <Item label={t("pg.map.noData")}><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="#fff" stroke="#dc2626" strokeWidth="2.5" /></svg></Item>
      <Item label={t("pg.map.flowSensor")}><svg width="12" height="12"><rect x="2.5" y="2.5" width="7" height="7" transform="rotate(45 6 6)" fill="#fff" stroke="#0369a1" strokeWidth="2" /></svg></Item>
      <Item label={t("pg.map.junction")}><svg width="12" height="12"><circle cx="6" cy="6" r="2.6" fill="#c5d5e4" /></svg></Item>
      {showInjected && <Item label={t("pg.map.injected")}><svg width="16" height="12"><line x1="0" y1="6" x2="16" y2="6" stroke="#f87171" strokeWidth="6" opacity="0.7" /></svg></Item>}
      <Item label={t("pg.map.tank")}><svg width="12" height="12"><rect x="2" y="2" width="8" height="8" fill="#e8f2fb" stroke="#15803d" strokeWidth="1.6" /></svg></Item>
      <Item label={t("pg.map.reservoir")}><svg width="12" height="12"><polygon points="6,1.5 1.5,10 10.5,10" fill="#e8f2fb" stroke="#2563eb" strokeWidth="1.6" /></svg></Item>
      {hasHighlights && <>
        <span className="text-line">|</span>
        <Item label={t("pg.map.suspectPipe")}>
          <svg width="22" height="10">
            <line x1="1" y1="5" x2="21" y2="5" stroke={CAND_COLOR} strokeWidth="4" strokeLinecap="round" />
            <line x1="1" y1="5" x2="21" y2="5" stroke="#fff" strokeWidth="1.4" strokeLinecap="round" strokeDasharray="4 6" />
          </svg>
        </Item>
        <Item label={t("pg.map.suspectNode")}><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="#fff7ed" stroke={CAND_COLOR} strokeWidth="2.5" /></svg></Item>
        <Item label={t("pg.map.suspectSensor")}><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="#fff" stroke={SUSPECT_COLOR} strokeWidth="2.5" /></svg></Item>
      </>}
    </div>
  );
}

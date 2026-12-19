"use client";
import { useMemo, useRef, useState } from "react";
import type { CSensor, CNetwork, CNode, Reading } from "@/lib/city";
import type { Suspects } from "@/lib/CityContext";

export type Selection = { kind: "sensor" | "node" | "link"; id: string } | null;
type Tone = "ok" | "warn" | "bad";
const TONE: Record<Tone, string> = { ok: "#22d3ee", warn: "#fbbf24", bad: "#f87171" };

function sensorTone(r: Reading | undefined): Tone {
  if (!r || r.status !== "ok" || r.value === null) return "bad";
  if (r.expected === null) return "ok";
  const dev = Math.abs(r.value - r.expected);
  const lim = r.type === "pressure" ? 1.5 : Math.max(0.05 * Math.abs(r.expected), 0.5);
  return dev > lim ? "warn" : "ok";
}

/** Network map (SVG). Coordinates come from Core's /api/city/network and /api/city/sensors; nothing is placed by the client. */
export default function CityMap({ net, readings, configured = [], selection, onSelect, suspects, injected }: {
  net: CNetwork; readings: Reading[]; configured?: CSensor[]; selection: Selection; onSelect: (s: Selection) => void; suspects: Suspects; injected: Suspects;
}) {
  const nodes = useMemo(() => Object.fromEntries(net.nodes.map((n) => [n.id, n])), [net]);
  const box = useMemo(() => {
    const xs = net.nodes.map((n) => n.x), ys = net.nodes.map((n) => -n.y);
    const pad = 260;
    return { x: Math.min(...xs) - pad, y: Math.min(...ys) - pad, w: Math.max(...xs) - Math.min(...xs) + 2 * pad, h: Math.max(...ys) - Math.min(...ys) + 2 * pad };
  }, [net]);
  const [view, setView] = useState(box);
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean } | null>(null);
  const svg = useRef<SVGSVGElement>(null);
  const unit = view.w / 700;                              // marker size in map units follows the zoom
  const byId = useMemo(() => Object.fromEntries(readings.map((r) => [r.id, r])), [readings]);
  const cand = new Set(suspects.links);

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
      <svg ref={svg} role="img" aria-label="Water network map with sensor positions" viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
        className="h-full w-full touch-none rounded-md bg-ink/70 cursor-grab active:cursor-grabbing" preserveAspectRatio="xMidYMid meet"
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
        {/* links */}
        {net.links.map((l) => {
          const a = nodes[l.from], b = nodes[l.to];
          const isSel = selection?.kind === "link" && selection.id === l.id;
          const isCand = cand.has(l.id);
          const w = l.kind === "pump" ? 5 : l.role === "transfer" ? 4.2 : l.role === "main" ? 3 : l.role === "spur" ? 1.2 : 1.8;
          return (
            <g key={l.id}>
              {injected.links.includes(l.id) && <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y} stroke="#f87171" strokeWidth={(w + 13) * unit * 0.8} strokeLinecap="round" opacity={0.55} pointerEvents="none" />}
              <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y} stroke={isCand ? (suspects.top === l.id || l.kind === "pump" ? "#fbbf24" : "#d9a21b") : isSel ? "#e2e8f0" : l.kind === "pump" ? "#3b82f6" : "#33486b"}
                strokeWidth={(isCand ? w + (suspects.top === l.id || l.kind === "pump" ? 2.6 : 1.4) : w) * unit * 0.8} strokeLinecap="round" opacity={isCand && suspects.top !== l.id && l.kind !== "pump" ? 0.7 : isCand || isSel ? 1 : 0.95} />
              <line x1={a.x} y1={-a.y} x2={b.x} y2={-b.y} stroke="transparent" strokeWidth={14 * unit} onClick={sel({ kind: "link", id: l.id })}
                onPointerMove={(e) => tip(e, `${l.kind === "pump" ? "Pump" : "Pipe"} ${l.id} · ${l.role}${l.diameter_mm ? ` · DN${l.diameter_mm}` : ""}`)}
                onPointerLeave={() => setHover(null)} style={{ cursor: "pointer" }} />
              {l.kind === "pump" && <circle cx={(a.x + b.x) / 2} cy={-(a.y + b.y) / 2} r={9 * unit} fill="#0d1526" stroke="#3b82f6" strokeWidth={2 * unit} pointerEvents="none" />}
            </g>
          );
        })}
        {/* nodes */}
        {net.nodes.map((n: CNode) => {
          const isSel = selection?.kind === "node" && selection.id === n.id;
          const common = { onClick: sel({ kind: "node", id: n.id }), onPointerMove: (e: React.PointerEvent) => tip(e, `${n.kind} ${n.id} · ${n.elevation_m.toFixed(0)} m elev.`),
            onPointerLeave: () => setHover(null), style: { cursor: "pointer" } };
          if (n.kind === "junction") {
            const hot = suspects.nodes.includes(n.id) || n.zone === suspects.zone;
            const red = injected.nodes.includes(n.id) || n.zone === injected.zone;
            return <g key={n.id}>
              {red && <circle cx={n.x} cy={-n.y} r={(injected.zone ? 11 : 20) * unit} fill="#f87171" fillOpacity={0.22} stroke="#f87171" strokeWidth={(injected.zone ? 1.4 : 3) * unit} pointerEvents="none" />}
              {hot && <circle cx={n.x} cy={-n.y} r={(suspects.zone ? 9 : 16) * unit} fill="#fbbf24" fillOpacity={suspects.zone ? 0.22 : 0.18} stroke="#fbbf24" strokeWidth={(suspects.zone ? 1 : 2.4) * unit} pointerEvents="none" />}
              <circle cx={n.x} cy={-n.y} r={(isSel ? 7 : 4.2) * unit} fill={isSel ? "#e2e8f0" : hot ? "#fbbf24" : "#5b7096"} {...common} /></g>;
          }
          if (n.kind === "tank")
            return <rect key={n.id} x={n.x - 11 * unit} y={-n.y - 11 * unit} width={22 * unit} height={22 * unit} fill="#0d1526" stroke={isSel ? "#e2e8f0" : "#34d399"} strokeWidth={2.4 * unit} {...common} />;
          const p = `${n.x},${-n.y - 13 * unit} ${n.x - 12 * unit},${-n.y + 10 * unit} ${n.x + 12 * unit},${-n.y + 10 * unit}`;
          return <polygon key={n.id} points={p} fill="#0d1526" stroke={isSel ? "#e2e8f0" : "#3b82f6"} strokeWidth={2.4 * unit} {...common} />;
        })}
        {/* sensors */}
        {(readings.length ? readings : configured.map((c) => ({ ...c, value: null, expected: null, status: "idle" as const }))).map((r) => {
          const idle = (r.status as string) === "idle";
          const tone = sensorTone(byId[r.id]);
          const stroke = idle ? "#7d8fb3" : TONE[tone];
          const on = selection?.kind === "sensor" && selection.id === r.id;
          const x = r.x, y = -r.y, s = (on ? 12 : 9.5) * unit;
          const common = { onClick: sel({ kind: "sensor", id: r.id }), onPointerMove: (e: React.PointerEvent) =>
            tip(e, `${r.id} · ${r.type} · ${idle ? "awaiting a scenario" : r.value === null ? "no data" : `${r.value.toFixed(r.type === "pressure" ? 1 : 2)} ${r.unit}`}`),
            onPointerLeave: () => setHover(null), style: { cursor: "pointer" } };
          const flagged = suspects.sensors.includes(r.id);
          return <g key={r.id}>
            {injected.sensors.includes(r.id) && <circle cx={x} cy={y} r={s * 2.8} fill="#f87171" fillOpacity={0.2} stroke="#f87171" strokeWidth={3 * unit} pointerEvents="none" />}
            {flagged && <circle cx={x} cy={y} r={s * 2.2} fill="#fbbf24" fillOpacity={0.16} stroke="#fbbf24" strokeWidth={2.6 * unit} strokeDasharray={`${4 * unit} ${3 * unit}`} pointerEvents="none" />}
            {r.type === "pressure"
              ? <circle cx={x} cy={y} r={s} fill="#0d1526" stroke={stroke} strokeWidth={(on ? 3.4 : 2.4) * unit} {...common} />
              : <rect x={x - s} y={y - s} width={2 * s} height={2 * s} transform={`rotate(45 ${x} ${y})`} fill="#0d1526" stroke={stroke} strokeWidth={(on ? 3.4 : 2.4) * unit} {...common} />}</g>;
        })}
      </svg>
      <div className="absolute right-2 top-2 flex flex-col gap-1">
        {[["+", () => zoom(0.8)], ["−", () => zoom(1.25)], ["⟲", () => setView(box)]].map(([t, f]) => (
          <button key={t as string} type="button" aria-label={t === "+" ? "Zoom in" : t === "−" ? "Zoom out" : "Reset view"} onClick={f as () => void}
            className="h-7 w-7 rounded border border-line bg-panel/90 text-sm text-fg hover:border-accent/60">{t as string}</button>))}
      </div>
      {hover && <div className="pointer-events-none absolute z-10 rounded border border-line bg-panel px-2 py-1 text-[11px] text-fg shadow"
        style={{ left: Math.min(hover.x + 12, 9999), top: hover.y + 12 }}>{hover.text}</div>}
      <Legend />
    </div>
  );
}

function Item({ children, label }: { children: React.ReactNode; label: string }) {
  return <span className="flex items-center gap-1.5">{children}<span>{label}</span></span>;
}

function Legend() {
  return (
    <div className="absolute bottom-2 left-2 flex max-w-[calc(100%-1rem)] flex-wrap items-center gap-x-3 gap-y-1 rounded border border-line bg-panel/90 px-2.5 py-1.5 text-[10px] text-dim">
      <Item label="Pressure sensor"><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="none" stroke="#22d3ee" strokeWidth="2" /></svg></Item>
      <Item label="Flow sensor"><svg width="12" height="12"><rect x="2.5" y="2.5" width="7" height="7" transform="rotate(45 6 6)" fill="none" stroke="#22d3ee" strokeWidth="2" /></svg></Item>
      <Item label="Deviating"><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="none" stroke="#fbbf24" strokeWidth="2" /></svg></Item>
      <Item label="No data"><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="none" stroke="#f87171" strokeWidth="2" /></svg></Item>
      <Item label="Junction"><svg width="12" height="12"><circle cx="6" cy="6" r="2.6" fill="#5b7096" /></svg></Item>
      <Item label="Tank"><svg width="12" height="12"><rect x="2" y="2" width="8" height="8" fill="none" stroke="#34d399" strokeWidth="1.6" /></svg></Item>
      <Item label="Reservoir"><svg width="12" height="12"><polygon points="6,1.5 1.5,10 10.5,10" fill="none" stroke="#3b82f6" strokeWidth="1.6" /></svg></Item>
      <Item label="Pump"><svg width="16" height="12"><line x1="0" y1="6" x2="16" y2="6" stroke="#3b82f6" strokeWidth="3" /></svg></Item>
      <Item label="Injected fault (facilitator)"><svg width="16" height="12"><line x1="0" y1="6" x2="16" y2="6" stroke="#f87171" strokeWidth="6" opacity="0.7" /></svg></Item>
      <Item label="Suspected fault (Core diagnosis)"><svg width="16" height="12"><line x1="0" y1="6" x2="16" y2="6" stroke="#fbbf24" strokeWidth="3.5" /></svg></Item>
    </div>
  );
}

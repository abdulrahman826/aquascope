"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Network } from "@/lib/api";

export type MapHighlights = {
  candidatePipes?: string[];
  candidateNodes?: string[];
  suspectSensors?: string[];
  sensorTone?: Record<string, "ok" | "warn" | "bad">;
  recommended?: string | null;
  measured?: string | null;
  truePipe?: string | null;
  trueNode?: string | null;
};

const X = (x: number) => 50 + (x - 10) * 9.5;
const Y = (y: number) => 34 + (90 - y) * 4.4;
const RANK_STROKE = ["#ef4444", "#f97316", "#f59e0b"];
const RANK_FILL   = ["rgba(239,68,68,0.12)", "rgba(249,115,22,0.10)", "rgba(245,158,11,0.08)"];
const TONE_STROKE = { ok: "#15803d", warn: "#b45309", bad: "#dc2626" };
const TONE_FILL   = { ok: "rgba(21,128,61,0.08)", warn: "rgba(180,83,9,0.08)", bad: "rgba(220,38,38,0.08)" };

type Cam = { tx: number; ty: number; scale: number };
const INITIAL_CAM: Cam = { tx: 0, ty: 0, scale: 1 };
const SVG_W = 660, SVG_H = 440;

/** Chevron arrow at pipe midpoint showing nominal flow direction */
function FlowChevron({ x1, y1, x2, y2, color = "#94a3b8", opacity = 0.55 }: {
  x1: number; y1: number; x2: number; y2: number; color?: string; opacity?: number;
}) {
  const mx = (x1 + x2) / 2;
  const my = (y1 + y2) / 2;
  const angle = Math.atan2(y2 - y1, x2 - x1) * 180 / Math.PI;
  return (
    <g transform={`translate(${mx},${my}) rotate(${angle})`} opacity={opacity} pointerEvents="none">
      <polyline points="-5,-3.5 0,0 -5,3.5" fill="none" stroke={color} strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </g>
  );
}

export default function NetworkMap({ net, h = {}, onNode, selected, onPipe, selectedPipe }: {
  net: Network; h?: MapHighlights; onNode?: (id: string) => void; selected?: string | null;
  /** pipe click: receives Core's canonical link id (never an array index) */
  onPipe?: (id: string) => void; selectedPipe?: string | null;
}) {
  const pos = Object.fromEntries(net.nodes.map((n) => [n.id, [X(n.x), Y(n.y)] as const]));
  const pipeRank = (id: string) => h.candidatePipes?.indexOf(id) ?? -1;

  const svgRef = useRef<SVGSVGElement>(null);
  const dragRef = useRef<{ sx: number; sy: number; ctx: number; cty: number } | null>(null);
  const [cam, setCam] = useState<Cam>(INITIAL_CAM);
  const [dragging, setDragging] = useState(false);

  const handleWheel = useCallback((e: WheelEvent) => {
    e.preventDefault();
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const mx = (e.clientX - rect.left) / rect.width * SVG_W;
    const my = (e.clientY - rect.top) / rect.height * SVG_H;
    setCam((c) => {
      const factor = e.deltaY < 0 ? 1.15 : 0.87;
      const ns = Math.max(0.4, Math.min(10, c.scale * factor));
      return { tx: mx - (mx - c.tx) * ns / c.scale, ty: my - (my - c.ty) * ns / c.scale, scale: ns };
    });
  }, []);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    svg.addEventListener("wheel", handleWheel, { passive: false });
    return () => svg.removeEventListener("wheel", handleWheel);
  }, [handleWheel]);

  const onMouseDown = useCallback((e: React.MouseEvent<SVGSVGElement>) => {
    if ((e.target as SVGElement).closest("[data-node]")) return;
    dragRef.current = { sx: e.clientX, sy: e.clientY, ctx: cam.tx, cty: cam.ty };
    setDragging(true);
  }, [cam.tx, cam.ty]);

  const onMouseMove = useCallback((e: React.MouseEvent<SVGSVGElement>) => {
    if (!dragRef.current) return;
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const scaleX = SVG_W / rect.width;
    const dx = (e.clientX - dragRef.current.sx) * scaleX;
    const dy = (e.clientY - dragRef.current.sy) * scaleX;
    setCam((c) => ({ ...c, tx: dragRef.current!.ctx + dx, ty: dragRef.current!.cty + dy }));
  }, []);

  const onMouseUp = useCallback(() => { dragRef.current = null; setDragging(false); }, []);
  const reset = useCallback(() => setCam(INITIAL_CAM), []);

  return (
    <div className="relative">
      <svg
        ref={svgRef}
        viewBox={`0 0 ${SVG_W} ${SVG_H}`}
        className="h-auto w-full select-none"
        style={{ cursor: dragging ? "grabbing" : "grab" }}
        overflow="hidden"
        role="img"
        aria-label="Net1 network topology"
        onMouseDown={onMouseDown}
        onMouseMove={onMouseMove}
        onMouseUp={onMouseUp}
        onMouseLeave={onMouseUp}
      >
        <defs>
          {/* Two-level engineering grid */}
          <pattern id="minor-grid" width="10" height="10" patternUnits="userSpaceOnUse">
            <path d="M 10 0 L 0 0 0 10" fill="none" stroke="rgba(3,105,161,0.055)" strokeWidth="0.4" />
          </pattern>
          <pattern id="major-grid" width="50" height="50" patternUnits="userSpaceOnUse">
            <rect width="50" height="50" fill="url(#minor-grid)" />
            <path d="M 50 0 L 0 0 0 50" fill="none" stroke="rgba(3,105,161,0.11)" strokeWidth="0.75" />
          </pattern>

          {/* Clip content to map area */}
          <clipPath id="map-clip">
            <rect width={SVG_W} height={SVG_H - 24} />
          </clipPath>

          {/* Glow filters */}
          <filter id="fx-cand" x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="4" result="b" />
            <feFlood floodColor="#ef4444" floodOpacity="0.35" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
          <filter id="fx-sensor" x="-100%" y="-100%" width="300%" height="300%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="4" result="b" />
            <feFlood floodColor="#0369a1" floodOpacity="0.28" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
          <filter id="fx-warn" x="-100%" y="-100%" width="300%" height="300%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="4" result="b" />
            <feFlood floodColor="#b45309" floodOpacity="0.4" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
          <filter id="fx-bad" x="-100%" y="-100%" width="300%" height="300%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="4" result="b" />
            <feFlood floodColor="#dc2626" floodOpacity="0.45" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
          <filter id="fx-truth" x="-100%" y="-100%" width="300%" height="300%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="5" result="b" />
            <feFlood floodColor="#9333ea" floodOpacity="0.38" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
          <filter id="fx-rec" x="-100%" y="-100%" width="300%" height="300%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="5" result="b" />
            <feFlood floodColor="#0369a1" floodOpacity="0.4" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>

        {/* ── Engineering canvas ───────────────────────── */}
        <rect width={SVG_W} height={SVG_H} fill="#f4f8fc" />
        <rect width={SVG_W} height={SVG_H} fill="url(#major-grid)" />

        {/* Border line at bottom separating legend */}
        <line x1={0} y1={SVG_H - 24} x2={SVG_W} y2={SVG_H - 24}
          stroke="rgba(3,105,161,0.11)" strokeWidth="0.75" />

        {/* ── Zoomable network ─────────────────────────── */}
        <g clipPath="url(#map-clip)">
          <g transform={`translate(${cam.tx} ${cam.ty}) scale(${cam.scale})`}>

            {/* ── Pipes (render order: halos → bodies → flow arrows → labels → sensors) */}
            {/* Pass 1: truth + candidate halos */}
            {net.links.map((l) => {
              const [x1, y1] = pos[l.from]; const [x2, y2] = pos[l.to];
              const r = pipeRank(l.id);
              const isTrue = h.truePipe === l.id;
              const baseW = l.type === "pump" ? 2.5 : Math.max(2, (l.diameter_mm ?? 150) / 70);
              return (
                <g key={`h-${l.id}`}>
                  {isTrue && (
                    <line x1={x1} y1={y1} x2={x2} y2={y2}
                      stroke="#9333ea" strokeWidth={baseW + 14} strokeOpacity={0.18}
                      filter="url(#fx-truth)" />
                  )}
                  {r >= 0 && (
                    <>
                      {/* Soft area halo */}
                      <line x1={x1} y1={y1} x2={x2} y2={y2}
                        stroke={RANK_STROKE[Math.min(r, 2)]} strokeWidth={baseW + 16}
                        strokeOpacity={0.08} strokeLinecap="round" />
                      {/* Tight glow halo */}
                      <line x1={x1} y1={y1} x2={x2} y2={y2}
                        stroke={RANK_STROKE[Math.min(r, 2)]} strokeWidth={baseW + 6}
                        strokeOpacity={0.18} strokeLinecap="round" />
                    </>
                  )}
                </g>
              );
            })}

            {/* Pass 2: pipe bodies */}
            {net.links.map((l) => {
              const [x1, y1] = pos[l.from]; const [x2, y2] = pos[l.to];
              const r = pipeRank(l.id);
              const isPump = l.type === "pump";
              const baseW = isPump ? 2.5 : Math.max(2, (l.diameter_mm ?? 150) / 70);
              const mainColor = r >= 0 ? RANK_STROKE[Math.min(r, 2)] : isPump ? "#0369a1" : "#6b90b0";
              const bodyColor = r >= 0 ? RANK_FILL[Math.min(r, 2)] : isPump ? "rgba(3,105,161,0.08)" : "rgba(107,144,176,0.14)";
              const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
              return (
                <g key={`p-${l.id}`}>
                  {selectedPipe === l.id && <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#0369a1" strokeWidth={baseW * 2.8 + 6} strokeOpacity={0.35} strokeLinecap="round" data-testid={`pipe-selected-${l.id}`} />}
                  {/* Pipe body (wider, translucent — visual weight for diameter) */}
                  <line x1={x1} y1={y1} x2={x2} y2={y2}
                    stroke={bodyColor} strokeWidth={baseW * 2.8}
                    strokeLinecap="round" />
                  {/* Pipe centerline */}
                  <line x1={x1} y1={y1} x2={x2} y2={y2}
                    stroke={mainColor}
                    strokeWidth={r >= 0 ? baseW + 1 : baseW}
                    strokeDasharray={isPump ? "6 4" : undefined}
                    strokeLinecap="round"
                    filter={r >= 0 ? "url(#fx-cand)" : undefined}
                  />
                  {onPipe && l.type === "pipe" && (
                    <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="transparent" strokeWidth={14} style={{ cursor: "pointer" }} data-testid={`pipe-${l.id}`}
                      role="button" tabIndex={0} aria-label={`Inspect pipe ${l.id}`}
                      onClick={() => onPipe(l.id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") onPipe(l.id); }} />
                  )}
                  {/* Flow direction chevron at midpoint */}
                  <FlowChevron x1={x1} y1={y1} x2={x2} y2={y2}
                    color={r >= 0 ? RANK_STROKE[Math.min(r, 2)] : isPump ? "#0369a1" : "#6b90b0"}
                    opacity={r >= 0 ? 0.8 : isPump ? 0.9 : 0.5}
                  />
                  {/* Pump symbol at midpoint */}
                  {isPump && (
                    <g>
                      <circle cx={mx} cy={my} r={7} fill="#f0f5fa" stroke="#0369a1" strokeWidth="1.5" />
                      <circle cx={mx} cy={my} r={3.5} fill="none" stroke="#0369a1" strokeWidth="1.2" />
                      <line x1={mx} y1={my - 3.5} x2={mx} y2={my + 3.5} stroke="#0369a1" strokeWidth="1" />
                    </g>
                  )}
                  {/* Flow sensor diamond at midpoint */}
                  {l.flow_sensor && !isPump && (
                    <g transform={`translate(${mx},${my}) rotate(45)`}>
                      <rect x={-4} y={-4} width={8} height={8}
                        fill="#ffffff" stroke="#2563eb" strokeWidth="1.4" />
                    </g>
                  )}
                  {/* Pipe ID label */}
                  {!isPump && (
                    <text x={mx} y={my - (l.flow_sensor ? 10 : 7)} textAnchor="middle"
                      fill={r >= 0 ? RANK_STROKE[Math.min(r, 2)] : "#7a97b0"}
                      fontFamily="var(--font-geist-mono)" fontSize="8.5" fontWeight={r >= 0 ? "600" : "400"}>
                      {l.id}{r >= 0 ? ` ·${r + 1}` : ""}
                    </text>
                  )}
                </g>
              );
            })}

            {/* ── Nodes */}
            {net.nodes.map((n) => {
              const [x, y] = pos[n.id];
              const tone = h.sensorTone?.[n.id];
              const suspect = h.suspectSensors?.includes(n.id);
              const nodeRank = h.candidateNodes?.indexOf(n.id) ?? -1;
              const isSel = selected === n.id;
              const isRec = h.recommended === n.id;
              const isMeas = h.measured === n.id;
              const isTrueN = h.trueNode === n.id;

              // Sensor state drives fill and stroke
              const hasAlert = suspect || tone === "bad";
              const hasWarn  = tone === "warn";
              const isHealthy = n.pressure_sensor && !hasAlert && !hasWarn;

              const outerR = n.pressure_sensor ? 8 : n.type === "junction" ? 4.5 : 0;
              const strokeColor = hasAlert ? TONE_STROKE.bad
                : hasWarn ? TONE_STROKE.warn
                : nodeRank >= 0 ? RANK_STROKE[Math.min(nodeRank, 2)]
                : n.pressure_sensor ? "#0369a1"
                : "#7a97b0";
              const fillColor = hasAlert ? "rgba(220,38,38,0.08)"
                : hasWarn ? "rgba(180,83,9,0.08)"
                : nodeRank >= 0 ? RANK_FILL[Math.min(nodeRank, 2)]
                : n.pressure_sensor ? "#ffffff"
                : "#dde8f0";
              const filter = hasAlert ? "url(#fx-bad)"
                : hasWarn ? "url(#fx-warn)"
                : nodeRank >= 0 ? "url(#fx-cand)"
                : isRec ? "url(#fx-rec)"
                : isHealthy ? "url(#fx-sensor)"
                : undefined;

              return (
                <g key={n.id} data-node={n.id}
                  onClick={onNode ? (e) => { e.stopPropagation(); onNode(n.id); } : undefined}
                  style={{ cursor: onNode ? "pointer" : "default" }}>

                  {/* Truth halo */}
                  {isTrueN && (
                    <circle cx={x} cy={y} r={outerR + 12} fill="#9333ea" fillOpacity={0.12}
                      filter="url(#fx-truth)" />
                  )}

                  {/* Measurement ring */}
                  {isMeas && (
                    <circle cx={x} cy={y} r={outerR + 15} fill="none"
                      stroke="#15803d" strokeWidth="1.5" strokeDasharray="3 2" />
                  )}

                  {/* Recommended pulse rings */}
                  {isRec && <>
                    <circle cx={x} cy={y} r={outerR + 10} fill="none"
                      stroke="#0369a1" strokeWidth="1" strokeDasharray="2.5 2.5" opacity={0.6} />
                    <circle cx={x} cy={y} r={outerR + 5} fill="none"
                      stroke="#0369a1" strokeWidth="1.5" className="target-ring" />
                  </>}

                  {/* Selection dashed ring */}
                  {isSel && (
                    <circle cx={x} cy={y} r={outerR + 7} fill="none"
                      stroke="#0369a1" strokeWidth="1" strokeDasharray="2 2" opacity={0.5} />
                  )}

                  {/* ── Reservoir shape */}
                  {n.type === "reservoir" && (
                    <g>
                      {/* Base rect */}
                      <rect x={x - 12} y={y - 12} width={24} height={24}
                        fill="#e8f2fb" stroke="#2563eb" strokeWidth="1.8" rx="1" />
                      {/* Three horizontal lines = water layers */}
                      {[y - 5, y, y + 5].map((ly, i) => (
                        <line key={i} x1={x - 7} y1={ly} x2={x + 7} y2={ly}
                          stroke="#2563eb" strokeWidth="1" strokeOpacity={0.5 + i * 0.15} />
                      ))}
                    </g>
                  )}

                  {/* ── Tank shape */}
                  {n.type === "tank" && (
                    <g>
                      <rect x={x - 11} y={y - 14} width={22} height={28}
                        fill="#e8f2fb" stroke="#2563eb" strokeWidth="1.8" rx="1" />
                      {/* Fill level indicator */}
                      <rect x={x - 8} y={y + 2} width={16} height={8}
                        fill="#2563eb" fillOpacity={0.18} rx="0.5" />
                      {/* Top cap */}
                      <line x1={x - 11} y1={y - 10} x2={x + 11} y2={y - 10}
                        stroke="#2563eb" strokeWidth="1" strokeOpacity={0.4} />
                    </g>
                  )}

                  {/* ── Junction */}
                  {n.type === "junction" && (
                    <>
                      {/* Outer circle */}
                      <circle cx={x} cy={y} r={outerR}
                        fill={fillColor} stroke={strokeColor}
                        strokeWidth={hasAlert || hasWarn ? 2 : n.pressure_sensor ? 1.8 : 1.2}
                        filter={filter}
                      />
                      {/* Inner sensor dot — only for pressure sensors */}
                      {n.pressure_sensor && (
                        <circle cx={x} cy={y} r={2.5}
                          fill={hasAlert ? TONE_STROKE.bad : hasWarn ? TONE_STROKE.warn : "#0369a1"} />
                      )}
                      {/* Candidate inner fill ring */}
                      {nodeRank >= 0 && (
                        <circle cx={x} cy={y} r={outerR - 2.5}
                          fill="none" stroke={RANK_STROKE[Math.min(nodeRank, 2)]}
                          strokeWidth="1" strokeOpacity={0.6} />
                      )}
                    </>
                  )}

                  {/* Node label */}
                  <text
                    x={n.type === "reservoir" ? x + 15 : n.type === "tank" ? x + 14 : x + outerR + 4}
                    y={y + 3.5}
                    fill={hasAlert ? TONE_STROKE.bad : hasWarn ? TONE_STROKE.warn : nodeRank >= 0 ? RANK_STROKE[Math.min(nodeRank, 2)] : "#4a6a85"}
                    fontFamily="var(--font-geist-mono)"
                    fontSize={n.pressure_sensor ? "10" : "9"}
                    fontWeight={n.pressure_sensor || nodeRank >= 0 ? "600" : "400"}>
                    {n.type === "reservoir" ? "R9" : n.type === "tank" ? "T2" : n.id}
                  </text>
                </g>
              );
            })}
          </g>
        </g>

        {/* ── Legend bar ─────────────────────────────────────────────────────── */}
        <g transform={`translate(0,${SVG_H - 23})`} fontFamily="var(--font-geist-mono)" fontSize="8.5">
          {/* Legend items — evenly spaced */}
          {/* Pressure sensor */}
          <g transform="translate(10,0)">
            <circle cx="6" cy="6" r="6" fill="#ffffff" stroke="#0369a1" strokeWidth="1.8"
              filter="url(#fx-sensor)" />
            <circle cx="6" cy="6" r="2" fill="#0369a1" />
            <text x="16" y="10" fill="#4a6a85">Pressure sensor</text>
          </g>
          {/* Flow sensor */}
          <g transform="translate(130,0)">
            <g transform="translate(6,6) rotate(45)">
              <rect x={-4} y={-4} width={8} height={8} fill="#ffffff" stroke="#2563eb" strokeWidth="1.4" />
            </g>
            <text x="16" y="10" fill="#4a6a85">Flow sensor</text>
          </g>
          {/* Pump */}
          <g transform="translate(222,0)">
            <circle cx="6" cy="6" r="6" fill="#f0f5fa" stroke="#0369a1" strokeWidth="1.5" />
            <circle cx="6" cy="6" r="3" fill="none" stroke="#0369a1" strokeWidth="1" />
            <text x="16" y="10" fill="#4a6a85">Pump</text>
          </g>
          {/* Candidate pipe */}
          <g transform="translate(290,0)">
            <line x1="0" y1="6" x2="20" y2="6" stroke="#ef4444" strokeWidth="3" strokeLinecap="round" />
            <text x="24" y="10" fill="#4a6a85">Fault candidate #1–3</text>
          </g>
          {/* Recommended */}
          <g transform="translate(440,0)">
            <circle cx="6" cy="6" r="6" fill="#ffffff" stroke="#0369a1" strokeWidth="1.8"
              filter="url(#fx-rec)" />
            <circle cx="6" cy="6" r="2" fill="#0369a1" />
            <circle cx="6" cy="6" r="10" fill="none" stroke="#0369a1" strokeWidth="1" strokeDasharray="2 2" />
            <text x="20" y="10" fill="#4a6a85">Recommended reading</text>
          </g>
          {/* Ground truth */}
          <g transform="translate(590,0)">
            <circle cx="6" cy="6" r="6" fill="#9333ea" fillOpacity="0.18"
              filter="url(#fx-truth)" />
            <text x="16" y="10" fill="#4a6a85">Ground truth</text>
          </g>
        </g>
      </svg>

      {/* Camera reset */}
      {(cam.scale !== 1 || cam.tx !== 0 || cam.ty !== 0) && (
        <button onClick={reset}
          className="absolute right-2 top-2 border border-line bg-panel/90 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.1em] text-dim/60 transition-colors hover:text-fg">
          reset view
        </button>
      )}
      <div className="absolute left-2 top-2 font-mono text-[8px] uppercase tracking-[0.1em] text-dim/30 pointer-events-none select-none">
        scroll · zoom · drag · pan
      </div>
    </div>
  );
}

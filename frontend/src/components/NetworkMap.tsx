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
const TONE_COLOR = { ok: "#22c55e", warn: "#f59e0b", bad: "#ef4444" };

type Cam = { tx: number; ty: number; scale: number };
const INITIAL_CAM: Cam = { tx: 0, ty: 0, scale: 1 };
const SVG_W = 660, SVG_H = 440;

export default function NetworkMap({ net, h = {}, onNode, selected }: {
  net: Network; h?: MapHighlights; onNode?: (id: string) => void; selected?: string | null;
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
      const newScale = Math.max(0.4, Math.min(10, c.scale * factor));
      const newTx = mx - (mx - c.tx) * newScale / c.scale;
      const newTy = my - (my - c.ty) * newScale / c.scale;
      return { tx: newTx, ty: newTy, scale: newScale };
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

  const onMouseUp = useCallback(() => {
    dragRef.current = null;
    setDragging(false);
  }, []);

  const reset = useCallback(() => setCam(INITIAL_CAM), []);
  const transform = `translate(${cam.tx} ${cam.ty}) scale(${cam.scale})`;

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
          {/* Grid pattern */}
          <pattern id="map-grid" width="20" height="20" patternUnits="userSpaceOnUse">
            <path d="M 20 0 L 0 0 0 20" fill="none" stroke="rgba(14,47,80,0.35)" strokeWidth="0.5" />
          </pattern>

          {/* Vignette */}
          <radialGradient id="map-vignette" cx="50%" cy="50%" r="65%">
            <stop offset="0%" stopColor="transparent" />
            <stop offset="100%" stopColor="rgba(3,8,16,0.65)" />
          </radialGradient>

          {/* Glow filters */}
          <filter id="fx-cand" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="3" result="b" />
            <feFlood floodColor="#ef4444" floodOpacity="0.55" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>

          <filter id="fx-sensor" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="3.5" result="b" />
            <feFlood floodColor="#22d3ee" floodOpacity="0.5" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>

          <filter id="fx-warn" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="3.5" result="b" />
            <feFlood floodColor="#f59e0b" floodOpacity="0.55" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>

          <filter id="fx-bad" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="4" result="b" />
            <feFlood floodColor="#ef4444" floodOpacity="0.65" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>

          <filter id="fx-truth" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="4" result="b" />
            <feFlood floodColor="#e879f9" floodOpacity="0.5" result="c" />
            <feComposite in="c" in2="b" operator="in" result="g" />
            <feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>

        {/* Atmospheric background */}
        <rect width={SVG_W} height={SVG_H} fill="#030f1c" />
        <rect width={SVG_W} height={SVG_H} fill="url(#map-grid)" />
        {/* Subtle warm glow at centre */}
        <ellipse cx={SVG_W * 0.5} cy={SVG_H * 0.45} rx={SVG_W * 0.4} ry={SVG_H * 0.35}
          fill="rgba(34,100,200,0.04)" />
        <rect width={SVG_W} height={SVG_H} fill="url(#map-vignette)" />

        {/* Zoomable/pannable content */}
        <g transform={transform}>
          {/* Pipes */}
          {net.links.map((l) => {
            const [x1, y1] = pos[l.from]; const [x2, y2] = pos[l.to];
            const r = pipeRank(l.id);
            const isTrue = h.truePipe === l.id;
            const isPump = l.type === "pump";
            const baseW = isPump ? 2 : Math.max(1.5, (l.diameter_mm ?? 150) / 90);
            const stroke = r >= 0 ? RANK_STROKE[Math.min(r, 2)] : isPump ? "#22d3ee" : "#1a3356";
            const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
            return (
              <g key={l.id}>
                {/* Truth halo */}
                {isTrue && (
                  <line x1={x1} y1={y1} x2={x2} y2={y2}
                    stroke="#e879f9" strokeWidth={baseW + 10} strokeOpacity={0.2}
                    filter="url(#fx-truth)" />
                )}
                {/* Candidate glow halo */}
                {r >= 0 && (
                  <line x1={x1} y1={y1} x2={x2} y2={y2}
                    stroke={RANK_STROKE[Math.min(r, 2)]} strokeWidth={baseW + 8} strokeOpacity={0.15} />
                )}
                {/* Main pipe line */}
                <line x1={x1} y1={y1} x2={x2} y2={y2}
                  stroke={stroke} strokeWidth={r >= 0 ? baseW + 1.5 : baseW}
                  strokeDasharray={isPump ? "5 3.5" : undefined}
                  strokeLinecap="round"
                  filter={r >= 0 ? "url(#fx-cand)" : undefined}
                />
                {/* Pipe label */}
                <text x={mx} y={my - 5} textAnchor="middle"
                  fill={r >= 0 ? RANK_STROKE[Math.min(r, 2)] : "#1f3a5a"}
                  fontFamily="var(--font-geist-mono)" fontSize="9">
                  {isPump ? `P${l.id}` : l.id}{r >= 0 ? ` ·${r + 1}` : ""}
                </text>
                {/* Flow sensor indicator */}
                {l.flow_sensor && (
                  <rect x={mx - 3.5} y={my + 4} width="7" height="7"
                    fill="#030f1c" stroke="#3b82f6" strokeWidth="1.5" />
                )}
              </g>
            );
          })}

          {/* Nodes */}
          {net.nodes.map((n) => {
            const [x, y] = pos[n.id];
            const tone = h.sensorTone?.[n.id];
            const suspect = h.suspectSensors?.includes(n.id);
            const nodeRank = h.candidateNodes?.indexOf(n.id) ?? -1;
            const isSel = selected === n.id;
            const isRec = h.recommended === n.id;
            const isMeas = h.measured === n.id;
            const isTrueN = h.trueNode === n.id;

            const sensorFilter = suspect
              ? "url(#fx-bad)"
              : tone === "bad" ? "url(#fx-bad)"
              : tone === "warn" ? "url(#fx-warn)"
              : n.pressure_sensor ? "url(#fx-sensor)"
              : undefined;

            const nodeColor = nodeRank >= 0
              ? RANK_STROKE[Math.min(nodeRank, 2)]
              : n.pressure_sensor ? "#0d1526" : "#1a3356";
            const strokeColor = suspect
              ? "#ef4444" : tone ? TONE_COLOR[tone]
              : n.pressure_sensor ? "#22d3ee" : "#2a4d7a";
            const strokeW = suspect ? 2.5 : n.pressure_sensor ? 2 : 1;
            const r = n.pressure_sensor ? 7.5 : 5;

            return (
              <g key={n.id} data-node={n.id}
                onClick={onNode ? (e) => { e.stopPropagation(); onNode(n.id); } : undefined}
                style={{ cursor: onNode ? "pointer" : "default" }}>
                {/* Truth halo */}
                {isTrueN && (
                  <circle cx={x} cy={y} r={r + 10} fill="#e879f9" fillOpacity={0.15}
                    filter="url(#fx-truth)" />
                )}
                {/* Recommended rings */}
                {isRec && <circle cx={x} cy={y} r={r + 5} fill="none" stroke="#22d3ee" strokeWidth="1.5" className="target-ring" />}
                {isRec && <circle cx={x} cy={y} r={r + 10} fill="none" stroke="#22d3ee" strokeWidth="1" strokeDasharray="2.5 2.5" />}
                {/* Measured ring */}
                {isMeas && <circle cx={x} cy={y} r={r + 13} fill="none" stroke="#22c55e" strokeWidth="1.5" />}
                {/* Node shape */}
                {n.type === "reservoir" && (
                  <rect x={x - 10} y={y - 10} width="20" height="20"
                    fill="#030f1c" stroke="#3b82f6" strokeWidth="1.5"
                    filter={sensorFilter} />
                )}
                {n.type === "tank" && (
                  <rect x={x - 13} y={y - 8} width="26" height="16"
                    fill="#030f1c" stroke="#3b82f6" strokeWidth="1.5" />
                )}
                {n.type === "junction" && (
                  <circle cx={x} cy={y} r={r}
                    fill={nodeColor}
                    stroke={strokeColor}
                    strokeWidth={strokeW}
                    filter={sensorFilter}
                  />
                )}
                {/* Selection ring */}
                {isSel && (
                  <circle cx={x} cy={y} r={r + 6} fill="none" stroke="#c8ddf5" strokeWidth="1" strokeDasharray="2 2" />
                )}
                {/* Node label */}
                <text x={x + r + 4} y={y + 3.5}
                  fill="#4a6a8a" fontFamily="var(--font-geist-mono)" fontSize="10">
                  {n.type === "reservoir" ? "R9" : n.type === "tank" ? "T2" : n.id}
                </text>
              </g>
            );
          })}
        </g>

        {/* Fixed legend */}
        <g transform="translate(12,428)" fontFamily="var(--font-geist-mono)" fontSize="9">
          <circle cx="5" cy="0" r="5.5" fill="#0d1526" stroke="#22d3ee" strokeWidth="1.5"
            filter="url(#fx-sensor)" />
          <text x="15" y="3.5" fill="#3d5570">pressure sensor</text>
          <rect x="108" y="-4" width="7" height="7" fill="#030f1c" stroke="#3b82f6" strokeWidth="1.5" />
          <text x="120" y="3.5" fill="#3d5570">flow sensor</text>
          <line x1="192" y1="0" x2="212" y2="0" stroke="#ef4444" strokeWidth="3.5" />
          <text x="217" y="3.5" fill="#3d5570">candidate #1–3</text>
          <circle cx="320" cy="0" r="5.5" fill="none" stroke="#22d3ee" strokeDasharray="2.5 2.5" />
          <text x="330" y="3.5" fill="#3d5570">recommended</text>
          <circle cx="428" cy="0" r="6" fill="#e879f9" fillOpacity="0.25"
            filter="url(#fx-truth)" />
          <text x="439" y="3.5" fill="#3d5570">ground truth</text>
        </g>
      </svg>

      {/* Camera reset */}
      {(cam.scale !== 1 || cam.tx !== 0 || cam.ty !== 0) ? (
        <button
          onClick={reset}
          className="absolute right-2 top-2 border border-line bg-panel/90 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.1em] text-dim/60 transition-colors hover:text-fg"
          title="Reset view"
        >
          reset view
        </button>
      ) : null}
      <div className="absolute left-2 top-2 font-mono text-[8px] uppercase tracking-[0.1em] text-dim/30 pointer-events-none select-none">
        scroll · zoom · drag · pan
      </div>
    </div>
  );
}

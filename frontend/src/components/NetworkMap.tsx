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
const TONE = { ok: "#34d399", warn: "#fbbf24", bad: "#f87171" };
const RANK = ["#f87171", "#fb923c", "#fbbf24"];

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

  // Wheel zoom toward cursor
  const handleWheel = useCallback((e: WheelEvent) => {
    e.preventDefault();
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    // Mouse in SVG coordinates (pre-transform)
    const mx = (e.clientX - rect.left) / rect.width * SVG_W;
    const my = (e.clientY - rect.top) / rect.height * SVG_H;
    setCam((c) => {
      const factor = e.deltaY < 0 ? 1.15 : 0.87;
      const newScale = Math.max(0.4, Math.min(10, c.scale * factor));
      // Keep the content point under the cursor fixed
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
    // Only pan on background clicks (not node clicks)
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
          <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
            <path d="M 20 0 L 0 0 0 20" fill="none" stroke="#12203a" strokeWidth="1" />
          </pattern>
        </defs>

        {/* Fixed background grid — not affected by camera */}
        <rect width={SVG_W} height={SVG_H} fill="url(#grid)" />

        {/* Zoomable/pannable content */}
        <g transform={transform}>
          {net.links.map((l) => {
            const [x1, y1] = pos[l.from]; const [x2, y2] = pos[l.to];
            const r = pipeRank(l.id);
            const isTrue = h.truePipe === l.id;
            const stroke = r >= 0 ? RANK[Math.min(r, 2)] : l.type === "pump" ? "#22d3ee" : "#2f4469";
            const w = l.type === "pump" ? 2 : Math.max(2, (l.diameter_mm ?? 150) / 80);
            const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
            return (
              <g key={l.id}>
                {isTrue && <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#e879f9" strokeWidth={w + 8} strokeOpacity={0.35} />}
                <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={stroke} strokeWidth={r >= 0 ? w + 2 : w}
                  strokeDasharray={l.type === "pump" ? "6 4" : undefined} strokeLinecap="round" />
                <text x={mx} y={my - 6} textAnchor="middle" className="fill-dim font-mono" fontSize="10">
                  {l.type === "pump" ? `P${l.id}` : l.id}{r >= 0 ? ` #${r + 1}` : ""}
                </text>
                {l.flow_sensor && <rect x={mx - 4} y={my + 3} width="8" height="8" fill="#0d1526" stroke="#3b82f6" strokeWidth="1.5" />}
              </g>
            );
          })}

          {net.nodes.map((n) => {
            const [x, y] = pos[n.id];
            const tone = h.sensorTone?.[n.id];
            const suspect = h.suspectSensors?.includes(n.id);
            const nodeRank = h.candidateNodes?.indexOf(n.id) ?? -1;
            const isSel = selected === n.id;
            return (
              <g key={n.id} data-node={n.id}
                onClick={onNode ? (e) => { e.stopPropagation(); onNode(n.id); } : undefined}
                style={{ cursor: onNode ? "pointer" : "default" }}>
                {h.recommended === n.id && <circle cx={x} cy={y} r="9" fill="none" stroke="#22d3ee" strokeWidth="2" className="target-ring" />}
                {h.recommended === n.id && <circle cx={x} cy={y} r="14" fill="none" stroke="#22d3ee" strokeWidth="1.5" strokeDasharray="3 3" />}
                {h.measured === n.id && <circle cx={x} cy={y} r="17" fill="none" stroke="#34d399" strokeWidth="1.5" />}
                {h.trueNode === n.id && <circle cx={x} cy={y} r="15" fill="#e879f9" fillOpacity={0.25} />}
                {n.type === "reservoir" && <rect x={x - 11} y={y - 11} width="22" height="22" rx="3" fill="#0d1526" stroke="#3b82f6" strokeWidth="2" />}
                {n.type === "tank" && <rect x={x - 14} y={y - 9} width="28" height="18" rx="2" fill="#0d1526" stroke="#3b82f6" strokeWidth="2" />}
                {n.type === "junction" && (
                  <circle cx={x} cy={y} r={n.pressure_sensor ? 8 : 5.5}
                    fill={nodeRank >= 0 ? RANK[Math.min(nodeRank, 2)] : n.pressure_sensor ? "#0d1526" : "#2f4469"}
                    stroke={suspect ? "#f87171" : tone ? TONE[tone] : n.pressure_sensor ? "#22d3ee" : "#2f4469"}
                    strokeWidth={suspect ? 3 : n.pressure_sensor ? 2.5 : 1} />
                )}
                {isSel && <circle cx={x} cy={y} r="12" fill="none" stroke="#dbe5f5" strokeWidth="1" />}
                <text x={x + 12} y={y + 4} className="fill-fg font-mono" fontSize="11">
                  {n.type === "reservoir" ? "R9" : n.type === "tank" ? "T2" : n.id}
                </text>
              </g>
            );
          })}
        </g>

        {/* Fixed legend — always at bottom, not affected by camera */}
        <g transform="translate(14,428)" className="font-mono" fontSize="10">
          <circle cx="5" cy="0" r="6" fill="#0d1526" stroke="#22d3ee" strokeWidth="2" />
          <text x="16" y="4" className="fill-dim">pressure sensor</text>
          <rect x="112" y="-4" width="8" height="8" fill="#0d1526" stroke="#3b82f6" strokeWidth="1.5" />
          <text x="125" y="4" className="fill-dim">flow sensor</text>
          <line x1="200" y1="0" x2="222" y2="0" stroke="#f87171" strokeWidth="4" />
          <text x="227" y="4" className="fill-dim">candidate #1–3</text>
          <circle cx="330" cy="0" r="6" fill="none" stroke="#22d3ee" strokeDasharray="3 3" />
          <text x="341" y="4" className="fill-dim">recommended</text>
          <circle cx="440" cy="0" r="6" fill="#e879f9" fillOpacity="0.35" />
          <text x="451" y="4" className="fill-dim">ground truth</text>
        </g>
      </svg>

      {/* Camera controls */}
      {cam.scale !== 1 || cam.tx !== 0 || cam.ty !== 0 ? (
        <button
          onClick={reset}
          className="absolute right-2 top-2 rounded border border-line bg-panel px-2 py-1 font-mono text-[10px] text-dim hover:text-fg transition-colors"
          title="Reset view"
        >
          reset view
        </button>
      ) : null}
      <div className="absolute left-2 top-2 font-mono text-[9px] text-dim/50 pointer-events-none select-none">
        scroll to zoom · drag to pan
      </div>
    </div>
  );
}

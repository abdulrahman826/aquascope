import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadGrotesk } from "@remotion/google-fonts/SpaceGrotesk";

export const body = loadInter("normal", { weights: ["400", "500", "700"], subsets: ["latin"] }).fontFamily;
export const display = loadGrotesk("normal", { weights: ["500", "700"], subsets: ["latin"] }).fontFamily;

export const C = {
  bg: "#050a14", panel: "#0c1526", line: "#1c2a45", text: "#e6edf7", dim: "#8ea0bd",
  cyan: "#22d3ee", blue: "#3b82f6", green: "#34d399", red: "#f87171", amber: "#fbbf24",
};

const ease = Easing.bezier(0.16, 1, 0.3, 1);
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** 0→1 progress starting at frame `from` over `dur` frames, eased. */
export const useIn = (from: number, dur = 24) => interpolate(useCurrentFrame(), [from, from + dur], [0, 1], { ...clamp, easing: ease });

/** Fades and slides children up when the scene reaches frame `at`. */
export const Reveal: React.FC<{ at: number; children: React.ReactNode; style?: React.CSSProperties; dy?: number }> = ({ at, children, style, dy = 40 }) => {
  const p = useIn(at);
  return <div style={{ opacity: p, translate: `0px ${(1 - p) * dy}px`, ...style }}>{children}</div>;
};

/** Animated dark background with slow water waves. */
export const Background: React.FC<{ hue?: string }> = ({ hue = C.cyan }) => {
  const f = useCurrentFrame();
  const wave = (amp: number, len: number, speed: number, y: number) => {
    let d = `M 0 ${y}`;
    for (let x = 0; x <= 1920; x += 20) d += ` L ${x} ${y + amp * Math.sin((x / len) * 2 * Math.PI + f * speed)}`;
    return d + " L 1920 1080 L 0 1080 Z";
  };
  return (
    <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% 0%, #0d2140 0%, ${C.bg} 60%)` }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <path d={wave(18, 900, 0.02, 900)} fill={hue} opacity={0.06} />
        <path d={wave(26, 1300, -0.015, 950)} fill={C.blue} opacity={0.07} />
        <path d={wave(14, 700, 0.03, 1010)} fill={hue} opacity={0.08} />
      </svg>
    </AbsoluteFill>
  );
};

export const Scene: React.FC<{ children: React.ReactNode; hue?: string }> = ({ children, hue }) => (
  <AbsoluteFill style={{ fontFamily: body, color: C.text }}>
    <Background hue={hue} />
    <AbsoluteFill style={{ padding: "100px 120px" }}>{children}</AbsoluteFill>
  </AbsoluteFill>
);

export const Kicker: React.FC<{ children: React.ReactNode; at?: number; color?: string }> = ({ children, at = 0, color = C.cyan }) => (
  <Reveal at={at}><div style={{ fontFamily: display, fontSize: 30, letterSpacing: 6, textTransform: "uppercase", color, fontWeight: 700 }}>{children}</div></Reveal>
);

export const Title: React.FC<{ children: React.ReactNode; at?: number; size?: number }> = ({ children, at = 0, size = 84 }) => (
  <Reveal at={at}><div style={{ fontFamily: display, fontSize: size, fontWeight: 700, lineHeight: 1.08, marginTop: 14 }}>{children}</div></Reveal>
);

export const Source: React.FC<{ children: React.ReactNode; at?: number }> = ({ children, at = 0 }) => (
  <Reveal at={at} style={{ position: "absolute", left: 120, right: 120, bottom: 60 }}>
    <div style={{ fontSize: 24, color: C.dim }}><span style={{ color: C.cyan }}>Source · </span>{children}</div>
  </Reveal>
);

/** Number that counts up from 0 to `to`. */
export const Counter: React.FC<{ to: number; at: number; dur?: number; decimals?: number }> = ({ to, at, dur = 60, decimals = 0 }) => {
  const v = interpolate(useCurrentFrame(), [at, at + dur], [0, to], { ...clamp, easing: Easing.out(Easing.cubic) });
  return <>{v.toFixed(decimals)}</>;
};

/** Horizontal bar chart; the highlighted row is AquaScope. */
export const Bars: React.FC<{ at: number; rows: { label: string; value: number; hi?: boolean }[]; max: number; unit: string; decimals?: number; goodLow?: boolean }> = ({ at, rows, max, unit, decimals = 1 }) => {
  const f = useCurrentFrame();
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
      {rows.map((r, i) => {
        const p = interpolate(f, [at + i * 10, at + i * 10 + 40], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
        const col = r.hi ? C.cyan : "#3a4a68";
        return (
          <div key={r.label} style={{ opacity: Math.min(1, p * 2) }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 28, marginBottom: 8, color: r.hi ? C.text : C.dim, fontWeight: r.hi ? 700 : 500 }}>
              <span>{r.label}</span>
              <span style={{ fontFamily: display, color: r.hi ? C.cyan : C.dim }}>{(r.value * p).toFixed(decimals)}{unit}</span>
            </div>
            <div style={{ height: 22, background: "#111c30", borderRadius: 11 }}>
              <div style={{ height: 22, width: `${Math.max(0.6, (r.value / max) * 100 * p)}%`, background: col, borderRadius: 11, boxShadow: r.hi ? `0 0 24px ${C.cyan}88` : undefined }} />
            </div>
          </div>
        );
      })}
    </div>
  );
};

export const Card: React.FC<{ children: React.ReactNode; style?: React.CSSProperties; glow?: string }> = ({ children, style, glow }) => (
  <div style={{ background: "rgba(12,21,38,0.82)", border: `2px solid ${glow ?? C.line}`, borderRadius: 24, padding: 36, boxShadow: glow ? `0 0 40px ${glow}33` : "0 20px 60px #0008", ...style }}>{children}</div>
);

export const Logo: React.FC<{ size?: number }> = ({ size = 120 }) => {
  const { fps } = useVideoConfig();
  const f = useCurrentFrame();
  return (
    <div style={{ display: "flex", alignItems: "center", gap: size * 0.25 }}>
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={C.cyan} strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round"
        style={{ filter: `drop-shadow(0 0 ${12 + 6 * Math.sin(f / fps * 3)}px ${C.cyan})` }}>
        <path d="M12 2.5c3.5 4.4 6.5 8 6.5 11.5a6.5 6.5 0 0 1-13 0c0-3.5 3-7.1 6.5-11.5z" />
        <path d="M8 14h2l1-2 2 4 1-2h2" />
      </svg>
      <span style={{ fontFamily: display, fontSize: size * 0.9, fontWeight: 700, letterSpacing: -1 }}>Aqua<span style={{ color: C.cyan }}>Scope</span></span>
    </div>
  );
};

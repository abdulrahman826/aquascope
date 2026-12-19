"use client";
import type { ReactNode } from "react";

export function Panel({ title, right, children, className = "" }: {
  title?: string; right?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`border border-line bg-panel/80 ${className}`}>
      {title && (
        <header className="flex items-center justify-between border-b border-line px-4 py-2.5">
          <h2 className="flex items-center gap-2.5 font-mono text-[9px] font-semibold uppercase tracking-[0.18em] text-dim">
            <span className="h-3 w-px bg-accent/60" aria-hidden />
            {title}
          </h2>
          {right}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Stat({ label, value, sub, tone = "text" }: {
  label: string; value: ReactNode; sub?: ReactNode; tone?: Tone;
}) {
  return (
    <div className="flex flex-col gap-1">
      <div className="font-mono text-[9px] uppercase tracking-[0.18em] text-dim">{label}</div>
      <div className={`font-mono text-2xl leading-none ${toneText[tone]}`}>{value}</div>
      {sub && <div className="font-mono text-[10px] text-dim">{sub}</div>}
    </div>
  );
}

export type Tone = "ok" | "warn" | "bad" | "info" | "text" | "dim";
export const toneText: Record<Tone, string> = {
  ok: "text-ok", warn: "text-warn", bad: "text-bad", info: "text-accent", text: "text-fg", dim: "text-dim",
};

const toneDot: Record<Tone, string> = {
  ok: "bg-ok", warn: "bg-warn", bad: "bg-bad", info: "bg-accent", text: "bg-fg", dim: "bg-dim",
};

export function Chip({ tone = "dim", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 border border-line px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-[0.12em]">
      <span className={`h-1 w-1 flex-shrink-0 ${toneDot[tone]}`} aria-hidden />
      <span className={toneText[tone]}>{children}</span>
    </span>
  );
}

export function Button({ children, onClick, disabled, variant = "primary", type = "button" }: {
  children: ReactNode; onClick?: () => void; disabled?: boolean; variant?: "primary" | "ghost"; type?: "button" | "submit";
}) {
  const v = variant === "primary"
    ? "bg-accent text-ink hover:bg-accent/85 disabled:bg-line disabled:text-dim"
    : "border border-line text-dim hover:border-accent/50 hover:text-accent disabled:text-dim/40 disabled:hover:border-line";
  return (
    <button type={type} onClick={onClick} disabled={disabled}
      className={`px-3 py-1 font-mono text-[10px] uppercase tracking-[0.12em] transition-colors disabled:cursor-not-allowed ${v}`}>
      {children}
    </button>
  );
}

export function ErrorBox({ error }: { error: string | null }) {
  if (!error) return null;
  return (
    <div role="alert" className="border-l-2 border-bad bg-bad/5 px-3 py-2.5 font-mono text-xs text-bad">
      {error}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="py-8 text-center font-mono text-[10px] uppercase tracking-[0.14em] text-dim/60">
      {children}
    </div>
  );
}

export function ProbBar({ value, tone = "info" }: { value: number; tone?: Tone }) {
  const bg = { ok: "bg-ok", warn: "bg-warn", bad: "bg-bad", info: "bg-accent", text: "bg-fg", dim: "bg-dim" }[tone];
  return (
    <div className="h-px w-full bg-line">
      <div className={`h-px ${bg} transition-[width]`} style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} />
    </div>
  );
}

export const STATUS: Record<string, { tone: Tone; label: string }> = {
  CONFIDENT: { tone: "ok", label: "Confident diagnosis" },
  AMBIGUOUS_DIAGNOSIS: { tone: "warn", label: "Ambiguous — competing explanations" },
  INSUFFICIENT_EVIDENCE: { tone: "bad", label: "Abstained — insufficient evidence" },
};

export function Spinner({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.1em] text-dim">
      <span className="h-3 w-3 animate-spin border border-accent border-t-transparent" />
      {label}
    </span>
  );
}

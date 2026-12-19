"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import Onboarding, { useOnboarding } from "@/components/Onboarding";
import { useVoiceAlert } from "@/hooks/useVoiceAlert";
import { useI18n } from "@/lib/i18n";
import { Chip } from "@/components/ui";
import { CityProvider, STATUS, clock, useCity } from "@/lib/CityContext";
import { SessionProvider, useSession } from "@/lib/useSession";

const NAV = [
  { href: "/", label: "overview", group: "" },
  { href: "/network", label: "network", group: "R1" },
  { href: "/telemetry", label: "telemetry", group: "R1" },
  { href: "/scenario", label: "scenario", group: "R1" },
  { href: "/diagnosis", label: "diagnosis", group: "R2" },
  { href: "/benchmark", label: "benchmark", group: "R2" },
  { href: "/alerts", label: "alerts", group: "R3" },
  { href: "/workorders", label: "workorders", group: "R3" },
  { href: "/reports", label: "reports", group: "R3" },
  { href: "/admin", label: "admin", group: "R4", perm: "audit:read" },
] as readonly { href: string; label: string; group: string; perm?: string }[];

function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { net, live, boot, sid, diag } = useCity();
  const { t, lang, voiceEnabled } = useI18n();
  const { speak } = useVoiceAlert(lang, voiceEnabled);
  const onboard = useOnboarding();
  // Voice alert (R5): speak once per new diagnosis that finds a fault. speak() beeps when voice is off, so only call it when enabled.
  const spoken = useRef<unknown>(null);
  useEffect(() => {
    if (!diag || !voiceEnabled || spoken.current === diag) return;
    spoken.current = diag;
    const k = { leak: "leakDetected", pump: "pumpFault", sensor: "sensorFault", demand: "demandChange" }[diag.family];
    if (k) speak(t(`voice.${k}`));
  }, [diag, voiceEnabled, speak, t]);
  const { ready, authEnabled, user, can, logout } = useSession();
  const cur = NAV.find((n) => n.href === path) ?? NAV[0];
  const st = STATUS[live.status];
  const f = live.frame;
  if (!ready) return <div role="status" className="grid min-h-dvh place-items-center text-sm text-dim">{t("dash.checking")}</div>;
  if (authEnabled && !user && typeof window !== "undefined") { window.location.assign(`/login?next=${encodeURIComponent(path)}`); return null; }
  return (
    <div className="flex min-h-dvh flex-col max-sm:pb-14 lg:h-dvh lg:flex-row">
      {onboard.show && <Onboarding onDone={onboard.dismiss} />}
      <nav aria-label={t("dash.tagline")} className="flex shrink-0 max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:z-40 max-sm:border-b-0 max-sm:border-t gap-1 overflow-x-auto border-b border-line bg-panel px-2 py-2 lg:w-52 lg:flex-col lg:overflow-visible lg:border-b-0 lg:border-r lg:px-3 lg:py-4">
        <div className="hidden px-2 pb-3 lg:block">
          <div className="text-base font-semibold tracking-wide text-accent">AquaScope</div>
          <div className="text-[11px] text-dim">{t("dash.tagline")}</div>
        </div>
        {NAV.filter((n) => !n.perm || can(n.perm)).map((n, i, arr) => (
          <span key={n.href} className="flex lg:block">
            {n.group && arr[i - 1]?.group !== n.group && <span className="hidden px-2 pb-1 pt-3 text-[10px] uppercase tracking-wider text-dim lg:block">{t(`dash.s${n.group.slice(1)}`)}</span>}
            <Link href={n.href} aria-current={n.href === path ? "page" : undefined}
              className={`whitespace-nowrap rounded-md px-3 py-1.5 text-sm transition-colors lg:block ${n.href === path ? "bg-accent/15 text-accent" : "text-dim hover:text-fg"}`}>{t(`dash.nav.${n.label}`)}</Link>
          </span>
        ))}
        <Link href="/net1" className="ml-auto whitespace-nowrap rounded-md px-3 py-1.5 text-xs text-dim hover:text-fg lg:ml-0 lg:mt-auto lg:block">{t("dash.legacy")}</Link>
      </nav>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-panel px-4 py-1 text-sm">
          <span className="text-dim">AquaScope</span><span className="text-dim">/</span><h1 className="font-medium">{cur.group ? `${cur.group} · ` : ""}{t(`dash.nav.${cur.label}`)}</h1>
          {net && <span className="hidden md:inline"><Chip tone="info">{net.model_id} · {net.summary.counts.junctions} {t("dash.junctions")}</Chip></span>}
          <span className="ml-auto flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="hidden text-xs text-dim md:inline">
              {f ? <>{t("dash.lastUpdate")} <span className="font-mono text-fg">{clock(live.lastOk)}</span> · {t("dash.simulatedTime")} <span className="font-mono text-fg">{f.simulated_label}</span> · {t("dash.refresh")} {f.refresh_interval_s} s · {t("dash.step")} {f.sample_interval_s} s</> : sid ? t("dash.waiting") : t("dash.noLive")}
            </span>
            <LanguageSwitcher />
            <button onClick={onboard.replay} aria-label={t("settings.replayOnboarding")} title={t("settings.replayOnboarding")} className="flex h-7 w-7 items-center justify-center rounded border border-line text-xs text-dim hover:text-fg">?</button>
            <Chip tone="warn">{t("dash.simulated")}</Chip>
            <Chip tone={st.tone}>{t(`status.${live.status}`)}</Chip>
            {user && <span className="flex items-center gap-2 text-xs"><span className="text-dim">{user.username} · {t(`role.${user.role}`)}</span><button onClick={logout} className="rounded border border-line px-2 py-0.5 text-accent hover:border-accent/60">{t("dash.signOut")}</button></span>}
          </span>
        </header>
        {(live.status === "stale" || live.status === "disconnected") && (
          <div role="alert" className={`shrink-0 px-4 py-1.5 text-xs ${live.status === "stale" ? "bg-warn/10 text-warn" : "bg-bad/10 text-bad"}`}>
            {live.status === "stale" ? t("dash.stale", { s: Math.round((live.now - (live.lastOk ?? live.now)) / 1000) })
              : t("dash.down", { e: String(live.error) })}
          </div>)}
        {boot && <div role="status" className="shrink-0 bg-bad/10 px-4 py-1.5 text-xs text-bad">{boot}</div>}
        <main className="min-h-0 flex-1 overflow-auto">{children}</main>
      </div>
    </div>
  );
}

export default function DashLayout({ children }: { children: ReactNode }) {
  return <SessionProvider><CityProvider><Shell>{children}</Shell></CityProvider></SessionProvider>;
}

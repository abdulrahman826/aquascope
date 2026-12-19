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

// 5 key destinations for the mobile bottom bar — operator critical path
const MOBILE_NAV = [
  {
    href: "/",
    label: "overview",
    paths: [
      "M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
      "M9 22V12h6v10",
    ],
  },
  {
    href: "/network",
    label: "network",
    paths: [
      "M12 2a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
      "M4 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
      "M20 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
      "M12 18a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
      "M12 6v4M5.5 13.5l5 3.5M18.5 13.5l-5 3.5",
    ],
  },
  {
    href: "/diagnosis",
    label: "diagnosis",
    paths: [
      "M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z",
      "M12 9v4",
      "M12 17h.01",
    ],
  },
  {
    href: "/scenario",
    label: "scenario",
    paths: ["M5 3l14 9-14 9V3z"],
  },
  {
    href: "/alerts",
    label: "alerts",
    paths: [
      "M22 17H2a3 3 0 0 0 3-3V9a7 7 0 0 1 14 0v5a3 3 0 0 0 3 3z",
      "M13.73 21a2 2 0 0 1-3.46 0",
    ],
  },
] as const;

function MobileBottomNav({ path }: { path: string }) {
  const { t } = useI18n();
  return (
    <nav
      aria-label={t("dash.tagline")}
      className="fixed inset-x-0 bottom-0 z-40 flex border-t border-line bg-panel/95 backdrop-blur-sm lg:hidden"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      {MOBILE_NAV.map((item) => {
        const active = item.href === "/" ? path === "/" : path.startsWith(item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            aria-label={t(`dash.nav.${item.label}`)}
            className={`relative flex flex-1 flex-col items-center justify-center gap-1 py-2.5 transition-colors ${
              active ? "text-accent" : "text-dim hover:text-fg"
            }`}
          >
            {active && (
              <span className="absolute top-0 left-1/2 h-0.5 w-6 -translate-x-1/2 bg-accent" />
            )}
            <svg
              width="22"
              height="22"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden
            >
              {item.paths.map((d, i) => <path key={i} d={d} />)}
            </svg>
            <span className="max-w-full truncate px-0.5 font-mono text-[9px] leading-none tracking-[0.03em]">
              {t(`dash.nav.${item.label}`)}
            </span>
          </Link>
        );
      })}
    </nav>
  );
}

function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { net, live, boot, sid, diag } = useCity();
  const { t, lang, voiceEnabled } = useI18n();
  const { speak } = useVoiceAlert(lang, voiceEnabled);
  const onboard = useOnboarding();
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
    <div className="flex min-h-dvh flex-col lg:h-dvh lg:flex-row">
      {onboard.show && <Onboarding onDone={onboard.dismiss} />}

      {/* Sidebar — desktop only */}
      <nav aria-label={t("dash.tagline")} className="hidden shrink-0 flex-col border-r border-line bg-panel lg:flex lg:w-52 lg:px-3 lg:py-4">
        <div className="px-2 pb-3">
          <div className="text-base font-semibold tracking-wide text-accent">AquaScope</div>
          <div className="text-[11px] text-dim">{t("dash.tagline")}</div>
        </div>
        {NAV.filter((n) => !n.perm || can(n.perm)).map((n, i, arr) => (
          <span key={n.href} className="block">
            {n.group && arr[i - 1]?.group !== n.group && (
              <span className="block px-2 pb-1 pt-3 text-[10px] uppercase tracking-wider text-dim">
                {t(`dash.s${n.group.slice(1)}`)}
              </span>
            )}
            <Link
              href={n.href}
              aria-current={n.href === path ? "page" : undefined}
              className={`block whitespace-nowrap rounded-md px-3 py-1.5 text-sm transition-colors ${n.href === path ? "bg-accent/15 text-accent" : "text-dim hover:text-fg"}`}
            >
              {t(`dash.nav.${n.label}`)}
            </Link>
          </span>
        ))}
        <Link href="/net1" className="mt-auto block whitespace-nowrap rounded-md px-3 py-1.5 text-xs text-dim hover:text-fg">{t("dash.legacy")}</Link>
      </nav>

      {/* Main column */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-panel px-4 py-1 text-sm">
          {/* Mobile: show logo mark */}
          <svg width="18" height="18" viewBox="0 0 26 26" aria-hidden className="shrink-0 text-accent lg:hidden">
            <path d="M13 2C13 2 4 12 4 17a9 9 0 0 0 18 0C22 12 13 2 13 2Z" fill="none" stroke="currentColor" strokeWidth="1.75" />
            <path d="M8 17h3l2-4 2 7 2-3h2" fill="none" stroke="currentColor" strokeWidth="1.5" />
          </svg>
          <span className="hidden text-dim lg:inline">AquaScope</span>
          <span className="hidden text-dim lg:inline">/</span>
          <h1 className="min-w-0 truncate font-medium">
            {cur.group ? `${cur.group} · ` : ""}{t(`dash.nav.${cur.label}`)}
          </h1>
          {net && <span className="hidden md:inline"><Chip tone="info">{net.model_id} · {net.summary.counts.junctions} {t("dash.junctions")}</Chip></span>}
          <span className="ml-auto flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="hidden text-xs text-dim md:inline">
              {f ? <>{t("dash.lastUpdate")} <span className="font-mono text-fg">{clock(live.lastOk)}</span> · {t("dash.simulatedTime")} <span className="font-mono text-fg">{f.simulated_label}</span> · {t("dash.refresh")} {f.refresh_interval_s} s</> : sid ? t("dash.waiting") : t("dash.noLive")}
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

        {/* pb-16 reserves space for mobile bottom nav */}
        <main className="min-h-0 flex-1 overflow-auto pb-16 lg:pb-0">{children}</main>
      </div>

      {/* Mobile bottom nav */}
      <MobileBottomNav path={path} />
    </div>
  );
}

export default function DashLayout({ children }: { children: ReactNode }) {
  return <SessionProvider><CityProvider><Shell>{children}</Shell></CityProvider></SessionProvider>;
}

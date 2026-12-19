"use client";
import type { ReactNode } from "react";
import { useI18n } from "@/lib/i18n";

type Page =
  | "overview" | "telemetry" | "network" | "diagnosis" | "investigation"
  | "simulation" | "intervention" | "benchmark" | "reports" | "settings"
  | "city";

function Icon({ d, className }: { d: string | string[]; className?: string }) {
  const paths = Array.isArray(d) ? d : [d];
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"
      aria-hidden className={className}>
      {paths.map((p, i) => <path key={i} d={p} />)}
    </svg>
  );
}

type NavTab = { id: Page; icon: ReactNode; labelKey: string };

const TABS: NavTab[] = [
  {
    id: "city",
    labelKey: "nav.city",
    icon: <Icon d={["M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z", "M9 22V12h6v10"]} />,
  },
  {
    id: "overview",
    labelKey: "nav.overview",
    icon: <Icon d={["M3 3h8v8H3V3z", "M13 3h8v8h-8V3z", "M3 13h8v8H3v-8z", "M13 13h8v8h-8v-8z"]} />,
  },
  {
    id: "diagnosis",
    labelKey: "nav.diagnosis",
    icon: <Icon d={[
      "M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z",
      "M12 9v4", "M12 17h.01",
    ]} />,
  },
  {
    id: "simulation",
    labelKey: "nav.scenario",
    icon: <Icon d="M5 3l14 9-14 9V3z" />,
  },
  {
    id: "settings",
    labelKey: "nav.settings",
    icon: <Icon d={[
      "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
      "M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z",
    ]} />,
  },
];

export function MobileNav({
  page,
  setPage,
  alertCount,
}: {
  page: Page;
  setPage: (p: Page) => void;
  alertCount: number;
}) {
  const { t } = useI18n();

  return (
    <nav
      aria-label={t("nav.overview")}
      className="fixed bottom-0 left-0 right-0 z-40 flex border-t border-line bg-panel/95 backdrop-blur-sm sm:hidden"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      {TABS.map((tab) => {
        const active = page === tab.id;
        // First word, max 8 chars — enough for "Diagnose" on 360px with 5 tabs
        const label = t(tab.labelKey).split(" ")[0].slice(0, 8);
        return (
          <button
            key={tab.id}
            onClick={() => setPage(tab.id)}
            aria-label={t(tab.labelKey)}
            aria-current={active ? "page" : undefined}
            className={`relative flex flex-1 flex-col items-center justify-center gap-1 py-2.5 transition-colors min-h-[52px] ${
              active ? "text-accent" : "text-dim hover:text-fg"
            }`}
          >
            {/* Alert badge on diagnosis tab */}
            {tab.id === "diagnosis" && alertCount > 0 && (
              <span className="absolute right-[calc(50%-16px)] top-1 flex h-4 min-w-4 items-center justify-center bg-bad px-1 font-mono text-[8px] font-bold text-ink">
                {alertCount}
              </span>
            )}
            {active && <span className="absolute top-0 left-1/2 h-0.5 w-6 -translate-x-1/2 bg-accent" />}
            {tab.icon}
            <span className="font-mono text-[9px] leading-none tracking-[0.03em]">{label}</span>
          </button>
        );
      })}
    </nav>
  );
}

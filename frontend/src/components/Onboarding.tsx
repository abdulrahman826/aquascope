"use client";
import { useEffect, useState } from "react";
import { useI18n, LANGS, type Lang } from "@/lib/i18n";

const STORAGE_KEY = "aquascope.onboarded";

const STEP_ICONS = ["💧", "🗺️", "▶️", "🧠", "🔔"] as const;

function Dot({ active }: { active: boolean }) {
  return (
    <span
      className={`inline-block h-1.5 w-1.5 rounded-full transition-all ${
        active ? "w-4 bg-accent" : "bg-line"
      }`}
    />
  );
}

export function useOnboarding() {
  const [show, setShow] = useState(false);

  useEffect(() => {
    try {
      const done = localStorage.getItem(STORAGE_KEY);
      if (!done) setShow(true);
    } catch { setShow(true); }
  }, []);

  const replay = () => setShow(true);
  const dismiss = () => {
    try { localStorage.setItem(STORAGE_KEY, "1"); } catch { /* ignore */ }
    setShow(false);
  };

  return { show, replay, dismiss };
}

export default function Onboarding({ onDone }: { onDone: () => void }) {
  const { t, lang, setLang } = useI18n();
  const [step, setStep] = useState(0);

  const TOTAL = 5;

  const steps = [
    {
      icon: STEP_ICONS[0],
      title: t("onboard.step1_title"),
      body: t("onboard.step1_body"),
      extra: (
        // Language picker on step 1
        <div className="mt-4">
          <div className="mb-2 font-mono text-[9px] uppercase tracking-[0.14em] text-dim">
            {t("settings.chooseLanguage")}
          </div>
          <div className="flex gap-2">
            {LANGS.map((l) => (
              <button
                key={l.code}
                onClick={() => setLang(l.code as Lang)}
                className={`flex-1 rounded border py-2 font-mono text-xs transition-colors ${
                  lang === l.code
                    ? "border-accent bg-accent/10 text-accent"
                    : "border-line text-dim hover:border-accent/40 hover:text-fg"
                }`}
              >
                <span className="block text-sm">{l.native}</span>
              </button>
            ))}
          </div>
        </div>
      ),
    },
    {
      icon: STEP_ICONS[1],
      title: t("onboard.step2_title"),
      body: t("onboard.step2_body"),
      extra: (
        <div className="mt-4 rounded border border-line bg-ink/50 p-3">
          <div className="mb-1 font-mono text-[9px] uppercase tracking-[0.14em] text-dim">{t("nav.city")}</div>
          <div className="flex items-center gap-2 text-xs text-fg">
            <span className="h-2 w-2 rounded-full bg-bad" />
            <span>{t("diag.leak")}</span>
            <span className="h-2 w-2 ml-2 rounded-full bg-warn" />
            <span>{t("diag.sensor")}</span>
            <span className="h-2 w-2 ml-2 rounded-full bg-ok" />
            <span>{t("common.normal")}</span>
          </div>
        </div>
      ),
    },
    {
      icon: STEP_ICONS[2],
      title: t("onboard.step3_title"),
      body: t("onboard.step3_body"),
      extra: (
        <div className="mt-4 rounded border border-line bg-ink/50 p-3 font-mono text-xs">
          <div className="mb-2 text-[9px] uppercase tracking-[0.14em] text-dim">{t("scenario.faultFamily")}</div>
          <div className="flex flex-wrap gap-1.5">
            {["leak","sensor","pump","demand","noFault"].map((k) => (
              <span key={k} className="rounded border border-line px-2 py-0.5 text-dim">
                {t(`scenario.${k}`)}
              </span>
            ))}
          </div>
        </div>
      ),
    },
    {
      icon: STEP_ICONS[3],
      title: t("onboard.step4_title"),
      body: t("onboard.step4_body"),
      extra: (
        <div className="mt-4 rounded border border-line bg-ink/50 p-3">
          <div className="mb-2 font-mono text-[9px] uppercase tracking-[0.14em] text-dim">{t("diag.fusedConf")}</div>
          <div className="flex items-center gap-2 text-xs">
            <div className="flex-1 h-1.5 rounded-full bg-line overflow-hidden">
              <div className="h-full w-[87%] bg-ok" />
            </div>
            <span className="font-mono text-ok">87%</span>
          </div>
          <div className="mt-2 flex gap-2 text-[10px]">
            {["GNN","GRU","PHY"].map((m) => (
              <span key={m} className="rounded border border-ok/40 bg-ok/10 px-2 py-0.5 font-mono text-ok">{m} ✓</span>
            ))}
          </div>
        </div>
      ),
    },
    {
      icon: STEP_ICONS[4],
      title: t("onboard.step5_title"),
      body: t("onboard.step5_body"),
      extra: (
        <div className="mt-4 space-y-2">
          <div className="flex items-center gap-3 rounded border border-line bg-ink/50 p-3 text-xs">
            <span className="text-xl">🔔</span>
            <div>
              <div className="font-mono text-fg">{t("settings.voice")}</div>
              <div className="text-dim">{t("settings.voiceOn")}</div>
            </div>
          </div>
          <div className="flex items-center gap-3 rounded border border-line bg-ink/50 p-3 text-xs">
            <span className="text-xl">🌐</span>
            <div>
              <div className="font-mono text-fg">{t("settings.language")}</div>
              <div className="text-dim">{LANGS.map(l => l.native).join(" · ")}</div>
            </div>
          </div>
        </div>
      ),
    },
  ];

  const cur = steps[step];
  const isLast = step === TOTAL - 1;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={cur.title}
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/80 backdrop-blur-sm p-4"
    >
      <div className="relative w-full max-w-sm rounded-lg border border-line bg-panel shadow-2xl">
        {/* Skip */}
        <button
          onClick={onDone}
          className="absolute right-3 top-3 font-mono text-[10px] uppercase tracking-[0.12em] text-dim hover:text-fg"
          aria-label={t("onboard.skip")}
        >
          {t("onboard.skip")}
        </button>

        {/* Content */}
        <div className="p-6 pt-8">
          <div className="mb-3 text-4xl" aria-hidden>{cur.icon}</div>
          <h2 className="mb-2 font-mono text-sm font-semibold text-fg">{cur.title}</h2>
          <p className="text-sm leading-relaxed text-dim">{cur.body}</p>
          {cur.extra}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-line px-4 py-3">
          {/* Step dots */}
          <div className="flex items-center gap-1.5">
            {Array.from({ length: TOTAL }).map((_, i) => (
              <Dot key={i} active={i === step} />
            ))}
          </div>

          {/* Step counter */}
          <span className="font-mono text-[9px] text-dim">
            {step + 1} {t("onboard.of")} {TOTAL}
          </span>

          {/* Buttons */}
          <div className="flex gap-2">
            {step > 0 && (
              <button
                onClick={() => setStep((s) => s - 1)}
                className="px-3 py-1 font-mono text-[10px] uppercase tracking-[0.1em] text-dim hover:text-fg border border-line"
              >
                {t("onboard.back")}
              </button>
            )}
            <button
              onClick={() => {
                if (isLast) onDone();
                else setStep((s) => s + 1);
              }}
              className="bg-accent px-4 py-1 font-mono text-[10px] uppercase tracking-[0.1em] text-ink hover:bg-accent/85"
            >
              {isLast ? t("onboard.done") : t("onboard.next")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

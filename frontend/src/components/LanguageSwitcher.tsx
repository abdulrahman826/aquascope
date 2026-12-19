"use client";
import { useEffect, useRef, useState } from "react";
import { useI18n, LANGS, type Lang } from "@/lib/i18n";
import { useVoiceAlert } from "@/hooks/useVoiceAlert";

export function LanguageSwitcher() {
  const { lang, setLang, t, voiceEnabled, setVoiceEnabled } = useI18n();
  const { speak } = useVoiceAlert(lang, voiceEnabled);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  // Close on outside click
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const current = LANGS.find((l) => l.code === lang)!;

  return (
    <div className="flex items-center gap-1.5">
      {/* Voice toggle */}
      <button
        onClick={() => {
          const next = !voiceEnabled;
          setVoiceEnabled(next);
          if (next) speak(t("voice.normal"), 0);
        }}
        aria-label={voiceEnabled ? t("settings.voiceOn") : t("settings.voiceOff")}
        title={voiceEnabled ? t("settings.voiceOn") : t("settings.voiceOff")}
        className={`flex h-7 w-7 items-center justify-center border transition-colors ${
          voiceEnabled
            ? "border-accent/60 bg-accent/10 text-accent"
            : "border-line text-dim hover:text-fg"
        }`}
      >
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          {voiceEnabled
            ? <><path d="M11 5L6 9H2v6h4l5 4V5z" /><path d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07" /></>
            : <><path d="M11 5L6 9H2v6h4l5 4V5z" /><line x1="23" y1="9" x2="17" y2="15" /><line x1="17" y1="9" x2="23" y2="15" /></>
          }
        </svg>
      </button>

      {/* Language dropdown */}
      <div className="relative" ref={ref}>
        <button
          onClick={() => setOpen((o) => !o)}
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-label={`${t("header.language")}: ${current.native}`}
          className="flex h-7 items-center gap-1.5 border border-line px-2 font-mono text-[10px] text-dim hover:border-accent/40 hover:text-fg transition-colors"
        >
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <circle cx="12" cy="12" r="10" />
            <line x1="2" y1="12" x2="22" y2="12" />
            <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
          </svg>
          <span>{current.code.toUpperCase()}</span>
        </button>

        {open && (
          <ul
            role="listbox"
            aria-label={t("settings.chooseLanguage")}
            className="absolute right-0 top-full z-50 mt-1 min-w-[120px] border border-line bg-panel shadow-lg"
          >
            {LANGS.map((l) => (
              <li key={l.code} role="option" aria-selected={lang === l.code}>
                <button
                  onClick={() => { setLang(l.code as Lang); setOpen(false); }}
                  className={`flex w-full items-center gap-2 px-3 py-2 font-mono text-[11px] transition-colors ${
                    lang === l.code
                      ? "bg-accent/10 text-accent"
                      : "text-dim hover:bg-line/30 hover:text-fg"
                  }`}
                >
                  {lang === l.code && <span className="h-1 w-1 bg-accent" aria-hidden />}
                  {lang !== l.code && <span className="h-1 w-1" aria-hidden />}
                  <span>{l.native}</span>
                  {l.code !== "en" && (
                    <span className="ml-auto text-[9px] text-dim/60">{l.label}</span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

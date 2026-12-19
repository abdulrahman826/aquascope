"use client";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { en, type Translations } from "./en";
import { te } from "./te";
import { hi } from "./hi";

export type Lang = "en" | "te" | "hi";

const dicts: Record<Lang, Translations> = { en, te, hi };

const LANG_KEY  = "aquascope.lang";
const VOICE_KEY = "aquascope.voiceEnabled";

function getStored<T>(key: string, fallback: T): T {
  try { const v = localStorage.getItem(key); return v !== null ? (JSON.parse(v) as T) : fallback; }
  catch { return fallback; }
}
function setStored(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* ignore */ }
}

// ── Context ───────────────────────────────────────────────────────────────────

interface I18nCtx {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
  voiceEnabled: boolean;
  setVoiceEnabled: (v: boolean) => void;
}

const Ctx = createContext<I18nCtx>({
  lang: "en",
  setLang: () => {},
  t: (k) => k,
  voiceEnabled: false,
  setVoiceEnabled: () => {},
});

function resolve(obj: unknown, keys: string[]): string {
  let cur: unknown = obj;
  for (const k of keys) {
    if (cur && typeof cur === "object") cur = (cur as Record<string, unknown>)[k];
    else return "";
  }
  return typeof cur === "string" ? cur : "";
}

function interpolate(str: string, vars?: Record<string, string | number>): string {
  if (!vars) return str;
  return str.replace(/\{\{(\w+)\}\}/g, (_, k) => (vars[k] !== undefined ? String(vars[k]) : `{{${k}}}`));
}

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState]       = useState<Lang>("en");
  const [voiceEnabled, setVoiceState] = useState(false);

  // Hydrate from localStorage once mounted
  useEffect(() => {
    setLangState(getStored<Lang>(LANG_KEY, "en"));
    setVoiceState(getStored<boolean>(VOICE_KEY, false));
  }, []);

  // Keep <html lang> in sync
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    setStored(LANG_KEY, l);
  }, []);

  const setVoiceEnabled = useCallback((v: boolean) => {
    setVoiceState(v);
    setStored(VOICE_KEY, v);
  }, []);

  const t = useCallback((key: string, vars?: Record<string, string | number>): string => {
    const dict = dicts[lang];
    const val  = resolve(dict, key.split(".")) || resolve(en, key.split(".")) || key;
    return interpolate(val, vars);
  }, [lang]);

  return <Ctx.Provider value={{ lang, setLang, t, voiceEnabled, setVoiceEnabled }}>{children}</Ctx.Provider>;
}

export function useI18n() { return useContext(Ctx); }

// Language metadata
export const LANGS: { code: Lang; label: string; native: string }[] = [
  { code: "en", label: "English",  native: "English" },
  { code: "te", label: "Telugu",   native: "తెలుగు"  },
  { code: "hi", label: "Hindi",    native: "हिंदी"   },
];

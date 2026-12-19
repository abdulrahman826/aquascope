"use client";
import { useCallback, useEffect, useRef } from "react";
import type { Lang } from "@/lib/i18n";

const LANG_BCP: Record<Lang, string> = { en: "en-US", te: "te-IN", hi: "hi-IN" };

// Fallback beep via AudioContext when speech isn't available
function beep() {
  try {
    const ctx = new (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.frequency.value = 880;
    gain.gain.setValueAtTime(0.3, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.4);
    osc.start(ctx.currentTime);
    osc.stop(ctx.currentTime + 0.4);
  } catch { /* ignore — audio not available */ }
}

export function useVoiceAlert(lang: Lang, enabled: boolean) {
  const voicesRef  = useRef<SpeechSynthesisVoice[]>([]);
  const cooldowns  = useRef<Map<string, number>>(new Map());

  // Load voices asynchronously (browser fires voiceschanged when ready)
  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const load = () => { voicesRef.current = window.speechSynthesis.getVoices(); };
    load();
    window.speechSynthesis.addEventListener("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", load);
  }, []);

  const speak = useCallback((text: string, cooldownMs = 60_000) => {
    if (!enabled) { beep(); return; }
    if (typeof window === "undefined") return;

    const now = Date.now();
    const last = cooldowns.current.get(text) ?? 0;
    if (now - last < cooldownMs) return;
    cooldowns.current.set(text, now);

    if (!("speechSynthesis" in window)) { beep(); return; }

    window.speechSynthesis.cancel();
    const utter  = new SpeechSynthesisUtterance(text);
    const target = LANG_BCP[lang];
    const voices = voicesRef.current;

    // Try exact match, then language prefix, then any available
    const voice = voices.find((v) => v.lang === target)
               || voices.find((v) => v.lang.startsWith(lang))
               || voices[0];
    if (voice) utter.voice = voice;
    utter.lang   = target;
    utter.rate   = 0.92;
    utter.pitch  = 1;
    utter.volume = 1;

    window.speechSynthesis.speak(utter);
  }, [lang, enabled]);

  const cancel = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }, []);

  return { speak, cancel };
}

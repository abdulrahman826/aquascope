"use client";
import { useI18n } from "@/lib/i18n";

/** Translate a value that comes from Core (sensor status, node kind, link role, fault subtype...). Unknown values are shown as received. */
export function useVal() {
  const { t } = useI18n();
  return (v: string | null | undefined) => {
    if (!v) return "";
    const k = `val.${v}`; const r = t(k);
    return r === k ? v.replace(/_/g, " ") : r;
  };
}

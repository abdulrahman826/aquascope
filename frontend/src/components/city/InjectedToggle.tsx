"use client";
import { useCity } from "@/lib/CityContext";
import { useSession } from "@/lib/useSession";
import { useI18n } from "@/lib/i18n";

/** The red 'injected fault' marker is the facilitator's own Scenario-lab input. Turning it off gives the blinded operator view. */
export default function InjectedToggle() {
  const { injected, showInjected, setShowInjected, sid } = useCity();
  const { can } = useSession(); const { t } = useI18n();
  if (!sid || !can("scenario:create")) return null;
  return (
    <label className="flex items-start gap-2 text-xs text-dim">
      <input type="checkbox" className="mt-0.5 accent-red-400" checked={showInjected} onChange={(e) => setShowInjected(e.target.checked)} />
      <span>{t("pg.map.toggle")}{injected.label ? <>: <span className="text-bad">{injected.label}</span></> : ""}. {t("pg.map.toggleNote")}</span>
    </label>
  );
}

"use client";
import Link from "next/link";
import CityMap, { suspectProps } from "@/components/city/CityMap";
import DiagnosisPanel from "@/components/city/DiagnosisPanel";
import InjectedToggle from "@/components/city/InjectedToggle";
import TruthCheck from "@/components/city/TruthCheck";
import { useCity } from "@/lib/CityContext";
import { useI18n } from "@/lib/i18n";

export default function DiagnosisPage() {
  const { net, cfg, sid, live, diag, setDiag, sel, setSel, suspects, injected } = useCity();
  const f = live.frame;
  const { t } = useI18n();
  return (
    <div className="grid gap-3 p-3 pb-4 lg:h-full lg:grid-cols-[minmax(0,1fr)_420px]">
      <section aria-label={t("pg.dg.suspected")} className="relative h-[45vh] min-h-[260px] overflow-hidden rounded-lg border border-line bg-panel p-2 lg:h-full">
        {net ? <CityMap net={net} readings={f?.sensors ?? []} configured={cfg} selection={sel} onSelect={setSel} {...suspectProps(net, suspects)} injected={injected} />
          : <div className="grid h-full place-items-center text-sm text-dim">{t("pg.ov.loadingNet")}</div>}
        {!diag && <div className="absolute inset-x-0 top-4 mx-auto w-fit rounded-md border border-line bg-panel/95 px-4 py-2 text-sm text-dim">{t("pg.dg.appears")}</div>}
      </section>
      <aside className="flex flex-col gap-3 lg:min-h-0 lg:overflow-y-auto">
        {!sid && <p className="rounded-md border border-line bg-panel px-3 py-2 text-sm text-dim">{t("pg.dg.noLive")} <Link href="/scenario" className="text-accent underline">{t("pg.dg.startOne")}</Link>{t("pg.dg.thenDiag")}</p>}
        <InjectedToggle />
        <TruthCheck />
        <DiagnosisPanel key={sid ?? "none"} sessionId={sid} available={!!f?.diagnosis_available} hours={f ? f.simulated_time_s / 3600 : 0} onResult={setDiag} initial={diag} />
        <p className="text-[11px] text-dim">{t("pg.dg.note1")} <Link href="/benchmark" className="text-accent underline">{t("dash.nav.benchmark")}</Link> {t("pg.dg.note2")}</p>
      </aside>
    </div>
  );
}

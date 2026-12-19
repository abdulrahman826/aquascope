"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import ScenarioPanel from "@/components/city/ScenarioPanel";
import { Panel } from "@/components/ui";
import { useCity } from "@/lib/CityContext";
import { useI18n } from "@/lib/i18n";

export default function ScenarioPage() {
  const { sid, setSid, setInjected, live } = useCity();
  const router = useRouter();
  const { t } = useI18n();
  return (
    <div className="mx-auto grid max-w-5xl gap-3 p-4 lg:grid-cols-[minmax(0,420px)_1fr]">
      <ScenarioPanel active={!!sid} onStarted={(s, inj) => { setSid(s); setInjected(inj); router.push("/network"); }} />
      <Panel title={t("pg.scn.how")}>
        <ul className="list-disc space-y-1 pl-4 text-xs text-dim">
          <li>{t("pg.scn.b1")}</li>
          <li>{t("pg.scn.b2")}</li>
          <li>{sid ? <>{t("pg.scn.running", { s: t(`status.${live.status}`) })} <Link href="/network" className="text-accent underline">{t("pg.scn.openNet")}</Link> {t("pg.scn.or")} <Link href="/diagnosis" className="text-accent underline">{t("pg.scn.runDiag")}</Link>.</> : t("pg.scn.none")}</li>
        </ul>
      </Panel>
    </div>
  );
}

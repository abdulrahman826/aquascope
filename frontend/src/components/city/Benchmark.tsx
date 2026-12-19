"use client";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { city } from "@/lib/city";
import { Chip, Empty, ErrorBox, Panel, Spinner, Stat, type Tone } from "@/components/ui";
import { useI18n } from "@/lib/i18n";
import { useVal } from "@/lib/i18n/useVal";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Ev = Record<string, any>;
const pct = (x: number | null | undefined, d = 1) => (x == null ? "—" : `${(100 * x).toFixed(d)}%`);
const NAMES: Record<string, string> = { physics: "Physics (digital-twin fit)", random_forest: "Random Forest", hybrid: "Hybrid stacker", gnn_gru: "GNN + GRU", gnn_only: "GNN only", gru_only: "GRU only", fused: "Fused diagnosis", fused_physics_x_gnn_gru: "Physics × GNN+GRU (tested, not used)" };

function Ratio({ r }: { r?: { numerator: number; denominator: number; rate: number } }) {
  return r ? <span>{pct(r.rate)} <span className="text-dim">({r.numerator}/{r.denominator})</span></span> : <>—</>;
}

function Confusion({ m, labels }: { m: number[][]; labels: string[] }) {
  const { t } = useI18n(); const vv = useVal();
  const max = Math.max(...m.flat(), 1);
  return (
    <div className="overflow-x-auto">
      <table className="text-[11px] border-collapse">
        <thead><tr><th className="p-1 text-dim text-left">{t("pg.bm.axes")}</th>{labels.map((l) => <th key={l} className="p-1 text-dim font-normal [writing-mode:vertical-rl] rotate-180">{vv(l)}</th>)}</tr></thead>
        <tbody>{m.map((row, i) => (
          <tr key={i}><td className="p-1 pr-2 text-dim whitespace-nowrap">{vv(labels[i])}</td>
            {row.map((v, j) => (
              <td key={j} title={t("pg.bm.tip", { a: vv(labels[i]), b: vv(labels[j]), v })} className="w-8 h-6 text-center border border-line"
                style={{ background: v ? `rgba(34,211,238,${(0.12 + 0.7 * v / max).toFixed(2)})` : "transparent", color: i === j ? "var(--fg)" : v ? "var(--bad)" : "var(--dim)" }}>{v || ""}</td>))}
          </tr>))}</tbody>
      </table>
    </div>
  );
}

export default function Benchmark() {
  const { t } = useI18n(); const vv = useVal();
  const [split, setSplit] = useState<"test" | "val">("test");
  const [res, setRes] = useState<{ split: string; ev: Ev | null; err: string | null; missing: boolean } | null>(null);

  useEffect(() => {
    let live = true;
    city.evaluation(split).then((ev) => live && setRes({ split, ev, err: null, missing: false })).catch((e) => {
      if (live) setRes({ split, ev: null, err: e instanceof ApiError && e.status === 404 ? null : e instanceof Error ? e.message : String(e), missing: e instanceof ApiError && e.status === 404 });
    });
    return () => { live = false; };
  }, [split]);
  const cur = res?.split === split ? res : null;          // a result for the other split is never shown
  const ev = cur?.ev ?? null, err = cur?.err ?? null, missing = !!cur?.missing;

  const fused = ev?.approaches?.fused;
  const fam = fused?.family_4_faults_only, loc = ev?.leak_localisation?.methods;
  const locBest = loc ? loc[ev.leak_localisation.used_in_diagnosis ?? "physics"] : null;   // the ranking the diagnosis actually uses
  const ok = (v: boolean | undefined): Tone => (v === undefined ? "dim" : v ? "ok" : "bad");

  return (
    <div className="text-fg">
      <div className="flex items-center gap-1 border-b border-line bg-panel px-4 py-2">
        <span className="mr-2 text-xs text-dim">{t("pg.bm.split")}</span>
        {(["test", "val"] as const).map((s) => (
          <button key={s} onClick={() => setSplit(s)} className={`px-2 py-1 text-xs rounded border ${split === s ? "border-accent text-accent" : "border-line text-dim"}`}>
            {s === "test" ? t("pg.bm.test") : t("pg.bm.val")}</button>))}
      </div>
      <div className="p-4 space-y-4 max-w-6xl mx-auto">
        <div className="rounded border border-line bg-panel p-3 text-xs text-dim">
          <b className="text-fg">{t("pg.bm.what")}</b> {t("pg.bm.d1")} <Chip tone="info">{t("pg.bm.chip")}</Chip> {t("pg.bm.d2")} <b className="text-fg">{t("pg.bm.not")}</b> {t("pg.bm.d3")}
        </div>
        {err && <ErrorBox error={err} />}
        {!ev && !err && !missing && <Spinner label={t("pg.bm.loading")} />}
        {missing && <Empty>{t("pg.bm.missing", { what: split === "test" ? t("pg.bm.whatTest") : t("pg.bm.whatVal") })} <code>python -m aquascope.city.evaluate --split {split}</code>.</Empty>}
        {ev && (<>
          <div className="text-xs text-dim">{t("pg.bm.evaluated", { t: ev.evaluated_utc })} <b className="text-fg">{ev.split}</b>{ev.split === "val" && t("pg.bm.optimistic")}</div>

          <Panel title={t("pg.bm.accept")}>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <Stat label={t("pg.bm.fam4")} tone={ok(fam && fam.accuracy >= 0.85)} value={pct(fam?.accuracy)} sub={t("pg.ov.faultsTarget", { c: fam?.correct ?? "—", n: fam?.n ?? "—" })} />
              <Stat label={t("pg.ov.leak2")} tone={ok(locBest && locBest.within_2_hops.rate >= 0.7)} value={<Ratio r={locBest?.within_2_hops} />} sub={`${t("pg.ov.target70")} · ${t("pg.bm.ranking")}: ${ev.leak_localisation.used_in_diagnosis ?? "physics"} · ${t("pg.bm.random")} ≈ ${pct(ev.leak_localisation.random_within_2 ?? null, 0)}`} />
              <Stat label={t("pg.ov.heldOut")} tone={ok(ev.counts.evaluated_n >= 50)} value={ev.counts.evaluated_n} sub={t("pg.bm.target50i")} />
              <Stat label={t("pg.bm.sub12")} value={pct(fused?.subtype_12class?.accuracy)} sub={`macro-F1 ${fused?.subtype_12class?.macro_f1?.toFixed(3)}`} />
            </div>
          </Panel>

          <Panel title={t("pg.bm.counts")}>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
              <Stat label={t("pg.bm.tvt")} value={`${ev.counts.train} / ${ev.counts.validation} / ${ev.counts.test}`} sub={t("pg.bm.total", { n: ev.counts.scenarios_total })} />
              <Stat label={t("pg.bm.perFam")} value={Object.entries(ev.counts.evaluated_per_family).map(([k, v]) => `${k} ${v}`).join(" · ")} />
              <Stat label={t("pg.bm.uniq")} value={`${ev.counts.unique_leak_locations[ev.split]} / ${ev.counts.unique_sensor_fault_locations[ev.split]}`} sub={t("pg.bm.inSplit")} />
              <Stat label={t("pg.bm.pd")} value={`${ev.counts.pump_scenarios[ev.split]} / ${ev.counts.demand_scenarios[ev.split]}`} sub={t("pg.bm.inSplit")} />
            </div>
            <div className="text-[11px] text-dim mt-2">
              {t("pg.bm.shared", { a: ev.counts.leak_test_pipes_in_train.length, b: ev.counts.seed_overlap_between_splits })}
            </div>
          </Panel>

          <Panel title={t("pg.bm.compare")}>
            <div className="overflow-x-auto"><table className="w-full text-xs">
              <thead className="text-dim text-left"><tr><th className="py-1">{t("pg.bm.approach")}</th><th>{t("pg.bm.acc12")}</th><th>macro-F1</th><th>ECE</th><th>{t("pg.bm.acc4")}</th><th>{t("pg.bm.abst")}</th><th>{t("pg.bm.wwc")}</th><th>{t("pg.bm.auroc")}</th></tr></thead>
              <tbody>{Object.entries(ev.approaches).map(([k, a]: [string, any]) => (
                <tr key={k} className="border-t border-line"><td className="py-1">{NAMES[k] ?? k}</td>
                  <td>{pct(a.subtype_12class.accuracy)}</td><td>{a.subtype_12class.macro_f1.toFixed(3)}</td><td>{a.subtype_12class.ece.toFixed(3)}</td>
                  <td>{pct(a.family_4_faults_only.accuracy)}</td><td>{pct(a.subtype_12class.abstention_rate)}</td>
                  <td>{pct(a.subtype_12class.wrong_when_confident)}</td><td>{ev.detection?.[k]?.auroc?.toFixed(3) ?? "—"}</td></tr>))}</tbody>
            </table></div>
            {ev.approaches && Object.keys(ev.approaches).some((k) => ev.approaches[k]?.error) && <div className="text-xs text-bad mt-2">{t("pg.bm.failed")}</div>}
          </Panel>

          <Panel title={t("pg.bm.loc")}>
            <div className="text-[11px] text-dim mb-2">{ev.leak_localisation.tolerance_definition} {t("pg.bm.randTop1")} {pct(ev.leak_localisation.random_top1)}.</div>
            <div className="overflow-x-auto"><table className="w-full text-xs">
              <thead className="text-dim text-left"><tr><th className="py-1">{t("pg.bm.method")}</th><th>{t("pg.bm.top1")}</th><th>{t("pg.bm.top3")}</th><th>{t("pg.bm.hop1")}</th><th>{t("pg.bm.hop2")}</th><th>{t("pg.bm.meanHops")}</th></tr></thead>
              <tbody>{Object.entries(loc ?? {}).map(([k, m]: [string, any]) => (
                <tr key={k} className="border-t border-line"><td className="py-1">{NAMES[k] ?? k.replaceAll("_", " ")}</td>
                  <td><Ratio r={m.top1} /></td><td><Ratio r={m.top3} /></td><td><Ratio r={m.within_1_hop} /></td><td><Ratio r={m.within_2_hops} /></td><td>{m.mean_hop_distance.toFixed(2)}</td></tr>))}</tbody>
            </table></div>
          </Panel>

          <Panel title={t("pg.bm.conf")}>
            <Confusion m={fused.subtype_12class.confusion_matrix} labels={fused.subtype_12class.labels} />
          </Panel>

          <Panel title={t("pg.bm.prf")}>
            <div className="overflow-x-auto"><table className="w-full text-xs">
              <thead className="text-dim text-left"><tr><th className="py-1">{t("pg.bm.class")}</th><th>n</th><th>{t("pg.bm.precision")}</th><th>{t("pg.bm.recall")}</th><th>F1</th></tr></thead>
              <tbody>{Object.entries(fused.subtype_12class.per_class).map(([k, v]: [string, any]) => (
                <tr key={k} className="border-t border-line"><td className="py-1">{vv(k)}</td><td>{v.n}</td><td>{pct(v.precision)}</td><td>{pct(v.recall)}</td><td>{v.f1.toFixed(3)}</td></tr>))}</tbody>
            </table></div>
          </Panel>

          <Panel title={t("pg.bm.runtime")}>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <Stat label={t("pg.bm.p50p95")} value={`${ev.latency.full_diagnosis_with_gnn_gru_and_explanation.p50_ms.toFixed(0)} / ${ev.latency.full_diagnosis_with_gnn_gru_and_explanation.p95_ms.toFixed(0)} ms`} sub={t("pg.bm.incl")} />
              <Stat label={t("pg.bm.classical")} value={`${ev.latency.classical_only.p50_ms.toFixed(0)} ms`} />
              <Stat label={t("pg.bm.mem")} value={typeof ev.latency.process_rss_mb === "number" ? `${ev.latency.process_rss_mb.toFixed(0)} MB` : String(ev.latency.process_rss_mb)} />
              <Stat label={t("pg.bm.hw")} value={ev.latency.hardware} />
            </div>
          </Panel>

          {ev.robustness_missing_sensors && (
            <Panel title={t("pg.bm.robust")}>
              <div className="overflow-x-auto"><table className="w-full text-xs">
                <thead className="text-dim text-left"><tr><th className="py-1">{t("pg.bm.removed")}</th>{Object.keys(Object.values(ev.robustness_missing_sensors)[0] as object).filter((k) => k !== "n").map((k) => <th key={k}>{NAMES[k] ?? k}</th>)}<th>n</th></tr></thead>
                <tbody>{Object.entries(ev.robustness_missing_sensors).map(([k, v]: [string, any]) => (
                  <tr key={k} className="border-t border-line"><td className="py-1">{k}</td>{Object.entries(v).filter(([a]) => a !== "n").map(([a, x]) => <td key={a}>{pct(x as number)}</td>)}<td>{v.n}</td></tr>))}</tbody>
              </table></div>
            </Panel>)}
        </>)}
      </div>
    </div>
  );
}

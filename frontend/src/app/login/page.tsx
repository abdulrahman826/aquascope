"use client";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ApiError } from "@/lib/api";
import { setToken } from "@/lib/auth";
import { ops } from "@/lib/ops";
import { useI18n } from "@/lib/i18n";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";

function Form() {
  const { t } = useI18n();
  const next = useSearchParams().get("next") || "/";
  const [u, setU] = useState(""); const [p, setP] = useState(""); const [err, setErr] = useState<string | null>(null); const [busy, setBusy] = useState(false);
  const go = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null);
    try { const r = await ops.login(u, p); setToken(r.access_token); window.location.assign(next.startsWith("/") ? next : "/"); }
    catch (x) { setErr(x instanceof ApiError && x.status === 429 ? t("login.tooMany") : x instanceof ApiError && x.status === 401 ? t("login.invalid") : (x as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <main className="grid min-h-dvh place-items-center bg-bg p-4">
      <form onSubmit={go} className="w-full max-w-sm space-y-3 rounded-lg border border-line bg-panel p-6" aria-label={t("login.signIn")}>
        <div className="flex items-start justify-between"><div><div className="text-lg font-semibold text-accent">AquaScope</div><div className="text-xs text-dim">{t("login.subtitle")}</div></div><LanguageSwitcher /></div>
        <label className="block text-xs text-dim">{t("login.username")}<input autoFocus autoComplete="username" value={u} onChange={(e) => setU(e.target.value)} required className="mt-1 w-full rounded border border-line bg-bg px-2 py-1.5 text-sm text-fg" /></label>
        <label className="block text-xs text-dim">{t("login.password")}<input type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} required className="mt-1 w-full rounded border border-line bg-bg px-2 py-1.5 text-sm text-fg" /></label>
        {err && <p role="alert" className="text-xs text-bad">{err}</p>}
        <button disabled={busy} className="w-full rounded bg-accent px-3 py-2 text-sm font-medium text-white disabled:opacity-50">{busy ? t("login.signingIn") : t("login.signIn")}</button>
        <p className="text-[11px] text-dim">{t("login.note")}</p>
      </form>
    </main>
  );
}
export default function LoginPage() { return <Suspense><Form /></Suspense>; }

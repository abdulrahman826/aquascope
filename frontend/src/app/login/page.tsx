"use client";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ApiError } from "@/lib/api";
import { setToken } from "@/lib/auth";
import { ops } from "@/lib/ops";

function Form() {
  const next = useSearchParams().get("next") || "/";
  const [u, setU] = useState(""); const [p, setP] = useState(""); const [err, setErr] = useState<string | null>(null); const [busy, setBusy] = useState(false);
  const go = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null);
    try { const r = await ops.login(u, p); setToken(r.access_token); window.location.assign(next.startsWith("/") ? next : "/"); }
    catch (x) { setErr(x instanceof ApiError && x.status === 429 ? "Too many attempts. Wait a minute and try again." : x instanceof ApiError && x.status === 401 ? "Invalid username or password." : (x as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <main className="grid min-h-dvh place-items-center bg-bg p-4">
      <form onSubmit={go} className="w-full max-w-sm space-y-3 rounded-lg border border-line bg-panel p-6" aria-label="Sign in">
        <div><div className="text-lg font-semibold text-accent">AquaScope</div><div className="text-xs text-dim">Water network operations · sign in</div></div>
        <label className="block text-xs text-dim">Username<input autoFocus autoComplete="username" value={u} onChange={(e) => setU(e.target.value)} required className="mt-1 w-full rounded border border-line bg-bg px-2 py-1.5 text-sm text-fg" /></label>
        <label className="block text-xs text-dim">Password<input type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} required className="mt-1 w-full rounded border border-line bg-bg px-2 py-1.5 text-sm text-fg" /></label>
        {err && <p role="alert" className="text-xs text-bad">{err}</p>}
        <button disabled={busy} className="w-full rounded bg-accent px-3 py-2 text-sm font-medium text-white disabled:opacity-50">{busy ? "Signing in…" : "Sign in"}</button>
        <p className="text-[11px] text-dim">Accounts are created by an administrator. Data shown in this application is simulated.</p>
      </form>
    </main>
  );
}
export default function LoginPage() { return <Suspense><Form /></Suspense>; }

"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { clearToken, getToken, type Session } from "./auth";
import { ops } from "./ops";

type S = { ready: boolean; authEnabled: boolean; user: Session | null; can: (p: string) => boolean; logout: () => Promise<void> };
const Ctx = createContext<S>({ ready: false, authEnabled: true, user: null, can: () => false, logout: async () => {} });
export const useSession = () => useContext(Ctx);

/** Asks Core who the caller is. Core decides what is allowed (403); `can()` only hides controls the server would refuse. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const [st, setSt] = useState<{ ready: boolean; authEnabled: boolean; user: Session | null }>({ ready: false, authEnabled: true, user: null });
  useEffect(() => {
    let alive = true;
    ops.me().then((m) => {
      if (!alive) return;
      if (m.authenticated && m.username && m.role) setSt({ ready: true, authEnabled: true, user: { username: m.username, role: m.role, permissions: m.permissions ?? [] } });
      else if (!m.auth_enabled) setSt({ ready: true, authEnabled: false, user: null });
      else setSt({ ready: true, authEnabled: true, user: null });
    }).catch(() => alive && setSt({ ready: true, authEnabled: !!getToken(), user: null }));
    return () => { alive = false; };
  }, []);
  const logout = async () => { try { await ops.logout(); } catch { /* already ended */ } clearToken(); window.location.assign("/login"); };
  const can = (p: string) => !st.authEnabled || !!st.user?.permissions.includes(p);
  return <Ctx.Provider value={{ ...st, can, logout }}>{children}</Ctx.Provider>;
}

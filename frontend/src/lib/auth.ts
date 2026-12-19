const KEY = "aquascope.token";
export type Session = { username: string; role: "operator" | "engineer" | "admin"; permissions: string[] };

export const getToken = (): string | null => { try { return sessionStorage.getItem(KEY); } catch { return null; } };
export const setToken = (t: string) => { try { sessionStorage.setItem(KEY, t); } catch { /* storage unavailable */ } };
export const clearToken = () => { try { sessionStorage.removeItem(KEY); } catch { /* storage unavailable */ } };
export const authHeaders = (): Record<string, string> => { const t = getToken(); return t ? { authorization: `Bearer ${t}` } : {}; };

/** A 401 means the session ended (expiry, logout elsewhere, disabled user) or login is required: drop the token and go to /login. */
export function onUnauthorized() {
  clearToken();
  if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login"))
    window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
}

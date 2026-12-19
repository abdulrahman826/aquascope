"use client";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "./api";
import { city, type Frame, REFRESH_MS, STALE_AFTER_MS } from "./city";

export type LiveStatus = "idle" | "connecting" | "live" | "stale" | "disconnected" | "finished";
export type Point = { i: number; h: number; v: number | null; e: number | null };

/**
 * One 10-second poll of the live frame endpoint. A single interval per session (cleaned up on unmount or session change),
 * no overlapping requests, and only the samples newer than the last cursor are downloaded. Nothing is invented while the
 * backend is unreachable: the last real frame stays on screen and the status says so.
 */
type Data = { sid: string | null; frame: Frame | null; series: Record<string, Point[]>; lastOk: number | null; error: string | null; failed: boolean };
const EMPTY: Data = { sid: null, frame: null, series: {}, lastOk: null, error: null, failed: false };

export function useLive(sessionId: string | null) {
  const [data, setData] = useState<Data>(EMPTY);
  const [now, setNow] = useState(0);          // wall clock, set by the 1 s timer (Date.now() must not run during prerender)
  const since = useRef<number | undefined>(undefined);
  const inflight = useRef(false);
  const store = useRef<Record<string, Record<number, Point>>>({});

  useEffect(() => {
    since.current = undefined; store.current = {}; inflight.current = false;     // a new session starts from scratch
    if (!sessionId) return;
    const ctl = new AbortController();
    const tick = async () => {
      if (inflight.current) return;
      inflight.current = true;
      try {
        const f = await city.frame(sessionId, since.current, ctl.signal);
        const t0 = f.series.since;
        for (const kind of ["pressure", "flow"] as const) {
          for (const [id, vals] of Object.entries(f.series[kind])) {
            const exp = (kind === "pressure" ? f.series.expected_pressure : f.series.expected_flow)[id] ?? [];
            const m = (store.current[id] ??= {});
            vals.forEach((v, k) => { const i = t0 + k; m[i] = { i, h: (f.series.time_s[k] ?? i * f.sample_interval_s) / 3600, v, e: exp[k] ?? null }; });
          }
        }
        since.current = f.cursor;
        const series = Object.fromEntries(Object.entries(store.current).map(([id, m]) => [id, Object.values(m).sort((a, b) => a.i - b.i).slice(-192)]));
        if (!ctl.signal.aborted) setData({ sid: sessionId, frame: f, series, lastOk: Date.now(), error: null, failed: false });
      } catch (e) {
        if (ctl.signal.aborted) return;
        setData((d) => ({ ...(d.sid === sessionId ? d : { ...EMPTY, sid: sessionId }), failed: true, error: e instanceof ApiError ? e.message : String(e) }));
      } finally { inflight.current = false; }
    };
    tick();
    const poll = setInterval(tick, REFRESH_MS);
    const clock = setInterval(() => setNow(Date.now()), 1000);
    return () => { ctl.abort(); clearInterval(poll); clearInterval(clock); };
  }, [sessionId]);

  const cur = data.sid === sessionId ? data : EMPTY;       // data of another (or no) session is never shown
  const { frame, series, lastOk, error, failed } = cur;
  let status: LiveStatus = "idle";
  if (sessionId) {
    if (!frame && !failed) status = "connecting";
    else if (failed) status = "disconnected";
    else if (frame?.finished) status = "finished";
    else if (lastOk !== null && now - lastOk > STALE_AFTER_MS) status = "stale";
    else status = "live";
  }
  return { frame, series, status, lastOk, error, now };
}

import { useCallback, useEffect, useRef, useState } from "react";
import { STATIC, fetchSnapshot, postRefresh } from "./api";
import { LIVE_URL, applyLive, fetchLive, type LiveQuote } from "./live";
import type { Snapshot } from "./types";

const RETRY_SECONDS = 15;
const LIVE_SECONDS = 15;

/** Loads the snapshot and polls at the pace the server asks for. Stops while the tab is hidden. */
export function useSnapshot() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const quote = useRef<LiveQuote | null>(null);

  /** The published page is minutes old, so in static mode the browser fetches the Nifty price itself. */
  const live = useCallback(async () => {
    if (!STATIC || !LIVE_URL) return null;
    try {
      quote.current = await fetchLive();
      setSnap((s) => (s && quote.current ? applyLive(s, quote.current) : s));
      return quote.current;
    } catch {
      return null; // the published price stays on the page
    }
  }, []);

  const poll = useCallback(async () => {
    clearTimeout(timer.current);
    let wait = RETRY_SECONDS;
    try {
      const next = await fetchSnapshot();
      wait = next.next_poll_seconds;
      setSnap(quote.current ? applyLive(next, quote.current) : next);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not reach the server");
    }
    clearTimeout(timer.current);
    if (!document.hidden) timer.current = setTimeout(poll, wait * 1000);
  }, []);

  const open = snap?.market_status === "open" || snap?.market_status === "pre_open";
  useEffect(() => {
    if (!STATIC || !LIVE_URL || !open) return;
    void live();
    const t = setInterval(() => { if (!document.hidden) void live(); }, LIVE_SECONDS * 1000);
    return () => clearInterval(t);
  }, [open, live]);

  useEffect(() => {
    const onVisibility = () => (document.hidden ? clearTimeout(timer.current) : void poll());
    void poll();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      clearTimeout(timer.current);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [poll]);

  const busy = useRef(false);
  const refresh = useCallback(async (): Promise<string | null> => {
    if (busy.current) return null;
    busy.current = true;
    setRefreshing(true);
    try {
      const [{ ok, message }, q] = await Promise.all([postRefresh(), live()]);
      if (ok) await poll();
      return q ? `Nifty ${q.ltp.toFixed(2)} live as of ${q.at.slice(11, 19)} IST. ${message}` : message;
    } catch {
      return "Refresh failed: the server did not answer";
    } finally {
      busy.current = false;
      setRefreshing(false);
    }
  }, [poll, live]);

  return { snap, error, refreshing, refresh };
}

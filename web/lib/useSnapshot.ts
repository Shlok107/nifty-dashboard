import { useCallback, useEffect, useRef, useState } from "react";
import { fetchSnapshot, postRefresh } from "./api";
import type { Snapshot } from "./types";

const RETRY_SECONDS = 15;

/** Loads the snapshot and polls at the pace the server asks for. Stops while the tab is hidden. */
export function useSnapshot() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const poll = useCallback(async () => {
    clearTimeout(timer.current);
    let wait = RETRY_SECONDS;
    try {
      const next = await fetchSnapshot();
      wait = next.next_poll_seconds;
      setSnap(next);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not reach the server");
    }
    clearTimeout(timer.current);
    if (!document.hidden) timer.current = setTimeout(poll, wait * 1000);
  }, []);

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
      const { ok, message } = await postRefresh();
      if (ok) await poll();
      return message;
    } catch {
      return "Refresh failed: the server did not answer";
    } finally {
      busy.current = false;
      setRefreshing(false);
    }
  }, [poll]);

  return { snap, error, refreshing, refresh };
}

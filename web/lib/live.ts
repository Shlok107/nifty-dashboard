import type { Snapshot } from "./types";

/** The free Cloudflare relay in relay/ (NSE lets only its own sites read its data from a browser). Unset: no live price. */
export const LIVE_URL = process.env.NEXT_PUBLIC_LIVE_URL ?? "";

export type LiveQuote = { ltp: number; change: number; change_pct: number; prev_close: number; at: string };

/** Checks the relay's answer; throws on anything that is not a plausible Nifty quote. */
export function parseQuote(body: unknown): LiveQuote {
  const d = (body ?? {}) as Record<string, unknown>;
  const n = (k: string) => (typeof d[k] === "number" ? (d[k] as number) : NaN);
  const q = { ltp: n("ltp"), change: n("change"), change_pct: n("change_pct"), prev_close: n("prev_close"), at: String(d.at ?? "") };
  if (![q.ltp, q.change, q.change_pct, q.prev_close].every(Number.isFinite) || q.ltp <= 0 || Number.isNaN(Date.parse(q.at)))
    throw new Error("The live price relay sent an unexpected answer");
  return q;
}

export async function fetchLive(): Promise<LiveQuote> {
  const r = await fetch(LIVE_URL, { cache: "no-store" });
  if (!r.ok) throw new Error(`The live price relay answered ${r.status}`);
  return parseQuote(await r.json());
}

// NSE stamps the minute and runs 1-3 minutes behind; older than this means NSE has stopped updating.
const MAX_AGE_MS = 5 * 60_000;

/** Puts a newer, fresh live price into the index module (header, watchlist and tiles read it). */
export function applyLive(snap: Snapshot, q: LiveQuote, now = Date.now()): Snapshot {
  if (now - Date.parse(q.at) > MAX_AGE_MS) return snap;
  return {
    ...snap,
    modules: snap.modules.map((m) => {
      if (m.key !== "index_stats" || Date.parse(q.at) <= Date.parse(m.meta.as_of_ist)) return m;
      const low = Math.min(m.data.day.low, q.ltp), high = Math.max(m.data.day.high, q.ltp); // NSE sends no high/low
      const day = { low, high, position: high > low ? (q.ltp - low) / (high - low) : 0.5 };
      return {
        ...m,
        data: { ...m.data, ltp: q.ltp, change: q.change, change_pct: q.change_pct, prev_close: q.prev_close, day },
        meta: { ...m.meta, source: "NSE (live price)", as_of_ist: q.at, mode: "live", is_stale: false, note: null },
      };
    }) as Snapshot["modules"],
  };
}

import type { Snapshot } from "./types";

// shortcut: Moneycontrol's unofficial price feed (the only free Nifty source that lets a browser call it); swap for a paid feed if it breaks.
const URL = "https://priceapi.moneycontrol.com/pricefeed/notapplicable/inidicesindia/in%3BNSX";

export type LiveQuote = { ltp: number; change: number; change_pct: number; low: number; high: number; prev_close: number; at: string };

/** Parses the feed; throws on anything that is not a plausible Nifty quote. */
export function parseQuote(body: unknown): LiveQuote {
  const d = (body as { data?: Record<string, string | number> })?.data ?? {};
  const n = (k: string) => Number(d[k]);
  const q = {
    ltp: n("pricecurrent"), change: n("pricechange"), change_pct: n("pricepercentchange"),
    low: n("LOW"), high: n("HIGH"), prev_close: n("priceprevclose"),
    at: `${String(d.lastupd ?? "").replace(" ", "T")}+05:30`,
  };
  if (![q.ltp, q.change, q.change_pct, q.low, q.high, q.prev_close].every(Number.isFinite) || q.ltp <= 0 || Number.isNaN(Date.parse(q.at)))
    throw new Error("The live price feed sent an unexpected answer");
  return q;
}

export async function fetchLive(): Promise<LiveQuote> {
  const r = await fetch(URL, { cache: "no-store" });
  if (!r.ok) throw new Error(`The live price feed answered ${r.status}`);
  return parseQuote(await r.json());
}

// The feed sometimes freezes for minutes while the market moves; an older quote is not live.
const MAX_AGE_MS = 90_000;

/** Puts a newer, fresh live price into the index module (header, watchlist and tiles read it). */
export function applyLive(snap: Snapshot, q: LiveQuote, now = Date.now()): Snapshot {
  if (now - Date.parse(q.at) > MAX_AGE_MS) return snap;
  return {
    ...snap,
    modules: snap.modules.map((m) => {
      if (m.key !== "index_stats" || Date.parse(q.at) <= Date.parse(m.meta.as_of_ist)) return m;
      const low = Math.min(q.low, q.ltp), high = Math.max(q.high, q.ltp);
      const day = { low, high, position: high > low ? (q.ltp - low) / (high - low) : 0.5 };
      return {
        ...m,
        data: { ...m.data, ltp: q.ltp, change: q.change, change_pct: q.change_pct, prev_close: q.prev_close, day },
        meta: { ...m.meta, source: "Moneycontrol (live price)", as_of_ist: q.at, mode: "live", is_stale: false, note: null },
      };
    }) as Snapshot["modules"],
  };
}

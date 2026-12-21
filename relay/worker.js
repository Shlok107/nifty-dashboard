// Free Cloudflare Worker that relays NSE's Nifty 50 price to the dashboard page.
// NSE only lets its own sites read its data from a browser, so the page asks this instead.
const NSE = "https://www.nseindia.in/api/marketStatus"; // 2 KB, and fresher than allIndices when measured
const ALLOWED = ["https://shloksharma.app", "http://localhost:3000"];
const CACHE_SECONDS = 15; // NSE moves its price about once a minute; this keeps NSE requests rare
const MONTHS = { Jan: 0, Feb: 1, Mar: 2, Apr: 3, May: 4, Jun: 5, Jul: 6, Aug: 7, Sep: 8, Oct: 9, Nov: 10, Dec: 11 };

/** "21-Dec-2026 12:00" in IST, to epoch milliseconds. */
export function nseTime(s) {
  const m = /^(\d{2})-([A-Za-z]{3})-(\d{4}) (\d{2}):(\d{2})/.exec(s ?? "");
  if (!m || !(m[2] in MONTHS)) return NaN;
  return Date.UTC(+m[3], MONTHS[m[2]], +m[1], +m[4], +m[5]) - 5.5 * 3600_000;
}

/** NSE's answer to the quote the page reads. `at` is NSE's own minute stamp, never fresher than NSE says. */
export function toQuote(body) {
  const x = body?.marketState?.find((m) => m.market === "Capital Market" && m.index === "NIFTY 50");
  const at = nseTime(x?.tradeDate);
  if (!x || !Number.isFinite(at) || !(x.last > 0) || !Number.isFinite(x.variation)) throw new Error("NSE sent an unexpected answer");
  const round = (v) => Math.round(v * 100) / 100;
  return {
    ltp: x.last, change: round(x.variation), change_pct: x.percentChange, prev_close: round(x.last - x.variation),
    at: new Date(at + 5.5 * 3600_000).toISOString().slice(0, 19) + "+05:30", source: "NSE",
  };
}

const cors = (origin) => ({ "access-control-allow-origin": ALLOWED.includes(origin) ? origin : ALLOWED[0], vary: "origin" });

export default {
  async fetch(request, env, ctx) {
    const origin = request.headers.get("origin") ?? "";
    if (request.method === "OPTIONS") return new Response(null, { headers: { ...cors(origin), "access-control-allow-methods": "GET" } });
    if (request.method !== "GET") return new Response("Only GET", { status: 405 });

    const key = new Request("https://relay.cache/nifty");
    let res = await caches.default.match(key);
    if (!res) {
      try {
        const r = await fetch(NSE, { headers: { "user-agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36", accept: "application/json" } });
        if (!r.ok) throw new Error(`NSE answered ${r.status}`);
        res = new Response(JSON.stringify(toQuote(await r.json())), { headers: { "content-type": "application/json", "cache-control": `max-age=${CACHE_SECONDS}` } });
        ctx.waitUntil(caches.default.put(key, res.clone()));
      } catch (e) {
        return new Response(JSON.stringify({ error: String(e.message ?? e) }), { status: 502, headers: { "content-type": "application/json", ...cors(origin) } });
      }
    }
    const out = new Response(res.body, res);
    for (const [k, v] of Object.entries(cors(origin))) out.headers.set(k, v);
    out.headers.set("cache-control", "no-store"); // browsers always ask; the edge cache above protects NSE
    return out;
  },
};

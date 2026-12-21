import { asOf } from "./format";
import type { ChartData, Meta, OptionsModule, Snapshot, Timeframe } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";
const MODE = process.env.NEXT_PUBLIC_DATA_MODE;
/** Published as plain files by a schedule (python -m app.publish), with no server behind the page. */
export const STATIC = MODE === "static";
const DEV = process.env.NODE_ENV === "development";

let offline = MODE === "fixtures";
/** True while the UI shows the bundled simulated snapshot instead of a backend. */
export const isOffline = () => offline;

let overdue = false;

/** With no server to update the labels, the page itself must stop calling old data live. */
const relabel = (m: Meta): Meta =>
  overdue && m.mode === "live" ? { ...m, mode: "cached", is_stale: true, note: "The scheduled update is late" } : m;

export function freshen(snap: Snapshot, now = Date.now()): Snapshot {
  const age = (now - new Date(snap.generated_at_ist).getTime()) / 1000;
  overdue = age > 3 * snap.next_poll_seconds;
  const ist = new Date(now + 5.5 * 3600_000);
  const minute = ist.getUTCHours() * 60 + ist.getUTCMinutes();
  let market_status = snap.market_status;
  if (ist.getUTCDay() % 6 === 0) market_status = "weekend";
  else if (market_status !== "holiday" || ist.toISOString().slice(0, 10) !== snap.generated_at_ist.slice(0, 10)) {
    market_status = minute >= 555 && minute < 930 ? "open" : minute >= 540 && minute < 555 ? "pre_open" : "closed";
  }
  return {
    ...snap,
    market_status,
    next_poll_seconds: 60, // a cheap look for a newer file
    modules: snap.modules.map((m) => ({ ...m, meta: relabel(m.meta) })) as Snapshot["modules"],
  };
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(API_BASE + path, { cache: "no-cache" });
  if (!r.ok) throw new Error(`The server answered ${r.status}`);
  return (await r.json()) as T;
}

async function fixtureSnapshot(): Promise<Snapshot> {
  return (await import("../fixtures/snapshot.json")).default as unknown as Snapshot;
}

export async function fetchSnapshot(): Promise<Snapshot> {
  if (STATIC) return freshen(await get<Snapshot>("/api/snapshot.json"));
  if (MODE === "fixtures") return fixtureSnapshot();
  try {
    const snap = await get<Snapshot>("/api/snapshot");
    offline = false;
    return snap;
  } catch (e) {
    // only the dev server falls back to simulated data; the real app reports the problem
    if (!DEV || MODE === "api") throw e;
    offline = true;
    return fixtureSnapshot();
  }
}

export async function fetchChart(tf: Timeframe): Promise<ChartData> {
  if (STATIC) {
    const c = await get<ChartData>(`/api/chart-${tf}.json`);
    return { ...c, meta: relabel(c.meta) };
  }
  if (!offline) return get<ChartData>(`/api/chart?tf=${tf}`);
  const all = (await import("../fixtures/charts.json")).default as unknown as Record<Timeframe, ChartData>;
  return all[tf];
}

export async function fetchOptions(expiry: string): Promise<OptionsModule> {
  if (!STATIC) return get<OptionsModule>(`/api/options?expiry=${expiry}`);
  const m = await get<OptionsModule>(`/api/options-${expiry}.json`);
  return { ...m, meta: relabel(m.meta) };
}

export async function postRefresh(): Promise<{ ok: boolean; message: string }> {
  if (STATIC) {
    const published = (await get<Snapshot>("/api/snapshot.json")).generated_at_ist;
    return { ok: true, message: `The other figures were published ${asOf(published)} and update about every 5 minutes in market hours` };
  }
  if (offline) return { ok: false, message: "No backend is running, so there is nothing to refresh" };
  const r = await fetch(`${API_BASE}/api/refresh`, { method: "POST" });
  if (r.status === 429) {
    const { retry_after } = (await r.json()) as { retry_after: number };
    return { ok: false, message: `Refreshed a moment ago. Try again in ${retry_after} s` };
  }
  return r.ok ? { ok: true, message: "Snapshot refreshed" } : { ok: false, message: `Refresh failed (${r.status})` };
}

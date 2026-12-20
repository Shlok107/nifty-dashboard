import { getModule, type Snapshot } from "./types";

export interface Quote {
  key: string;
  name: string;
  value: number;
  change: number | null;
}

export interface Alert {
  id: string;
  key: string;
  op: "above" | "below";
  value: number;
  armed: boolean;
}

/** Everything that can be watched or alerted on, read from one snapshot. */
export function quotes(snap: Snapshot): Quote[] {
  const idx = getModule(snap, "index_stats").data;
  const vix = getModule(snap, "metrics").data;
  const pcr = getModule(snap, "options").data.pcr_oi;
  const sec = getModule(snap, "sectors").data;
  const out: Quote[] = [{ key: "nifty", name: "Nifty 50", value: idx.ltp, change: idx.change_pct }];
  if (vix.vix != null) out.push({ key: "vix", name: "India VIX", value: vix.vix, change: vix.vix_change_pct });
  if (pcr != null) out.push({ key: "pcr", name: "Put/call ratio", value: pcr, change: null });
  for (const s of sec.sectors) out.push({ key: s.key, name: s.name, value: s.last, change: s.change_1d });
  for (const h of sec.heavyweights) out.push({ key: h.symbol, name: h.name, value: h.last, change: h.change_1d });
  return out;
}

/** Alerts whose condition holds now. Each fires once and stays quiet until the user re-arms it. */
export function triggered(alerts: Alert[], list: Quote[]): Alert[] {
  return alerts.filter((a) => {
    const q = list.find((x) => x.key === a.key);
    return a.armed && q !== undefined && (a.op === "above" ? q.value > a.value : q.value < a.value);
  });
}

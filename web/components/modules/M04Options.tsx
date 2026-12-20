import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fetchOptions, isOffline } from "@/lib/api";
import { day, lakh, num } from "@/lib/format";
import type { ModuleOf, OptionsModule } from "@/lib/types";
import { TabRow, Tile } from "../shell/bits";
import { Payoff } from "./Payoff";

const VIEWS = ["Open interest", "OI change", "Table", "Payoff simulator"] as const;
export const TIP = {
  contentStyle: { background: "var(--raise)", border: "1px solid var(--line)", borderRadius: 3, fontSize: 13 },
  labelStyle: { color: "var(--ink)" },
  itemStyle: { color: "var(--ink)" },
};
export const TICK = { fill: "var(--ink-2)", fontSize: 11, fontFamily: "var(--mono)" };

/** The expiry picker swaps in another contract. The nearest one always follows the snapshot. */
export function useExpiry(base: ModuleOf<"options">, stamp: string) {
  const [pick, setPick] = useState<string | null>(null);
  const [other, setOther] = useState<OptionsModule | null>(null);
  const [failed, setFailed] = useState(false);
  const listed = pick !== null && pick !== base.data.expiry && base.data.expiries.some((e) => e.date === pick);
  useEffect(() => {
    if (!listed || pick === null) return;
    let current = true;
    fetchOptions(pick).then(
      (m) => { if (current) { setOther(m); setFailed(false); } },
      () => { if (current) setFailed(true); },
    );
    return () => { current = false; };
  }, [pick, listed, stamp]);
  const shown = listed && other?.data.expiry === pick ? other : base;
  return { module: shown, wanted: listed ? pick! : base.data.expiry, setPick, failed: listed && failed };
}

export function M04Options({ module, wanted, setPick, failed }: {
  module: OptionsModule; wanted: string; setPick: (d: string) => void; failed: boolean;
}) {
  const d = module.data;
  const [view, setView] = useState<(typeof VIEWS)[number]>("Open interest");
  const centre = d.strikes.findIndex((s) => s.strike === d.atm_strike);
  const near = d.strikes.slice(Math.max(0, centre - 20), centre + 21);
  const change = view === "OI change";
  const nearest = (p: number) => near.reduce((a, b) => (Math.abs(b.strike - p) < Math.abs(a.strike - p) ? b : a), near[0]).strike;
  const walls = (list: typeof d.call_walls) => list.map((w) => `${num(w.strike, 0)} (${lakh(w.oi)})`).join(", ") || "–";
  const n = (v: number | null, digits = 2) => <span className="n">{num(v, digits)}</span>;
  return (
    <>
      <div className="row mb-3">
        <label className="small dim" htmlFor="expiry">Expiry</label>
        <select id="expiry" className="field" value={wanted} disabled={isOffline()} onChange={(e) => setPick(e.target.value)}>
          {d.expiries.map((e) => <option key={e.date} value={e.date}>{day(e.date)}{e.monthly ? " (monthly)" : ""}</option>)}
        </select>
        <span className="small dim">{d.days_to_expiry} day{d.days_to_expiry === 1 ? "" : "s"} left</span>
        {wanted !== d.expiry && !failed && <span className="small dim">Loading…</span>}
        {failed && <span className="flag">That expiry did not load. Showing {day(d.expiry)}.</span>}
      </div>
      <div className="tiles">
        <Tile k="PCR (open interest)" sub={<>volume {num(d.pcr_volume)}{d.pcr_oi_change != null && `, new OI ${num(d.pcr_oi_change)}`}</>}>{n(d.pcr_oi)}</Tile>
        <Tile k="Max pain">{n(d.max_pain, 0)}</Tile>
        <Tile k={`IV at ${num(d.atm_strike, 0)}`}>{n(d.atm_iv)}%</Tile>
        <Tile k="Expected move" sub={`from the straddle: ±${num(d.move_straddle, 0)}`}><span className="n">±{num(d.move_iv, 0)}</span></Tile>
        <Tile k="Expected band"><span className="n">{num(d.band_low, 0)}–{num(d.band_high, 0)}</span></Tile>
      </div>
      <p className="small my-2">
        <span className="dim">Call walls (resistance):</span> <span className="n">{walls(d.call_walls)}</span><br />
        <span className="dim">Put walls (support):</span> <span className="n">{walls(d.put_walls)}</span>
      </p>
      <TabRow label="Options view" tabs={VIEWS} value={view} onChange={setView} />
      {(view === "Open interest" || change) && (
        <>
          <div className="legend mt-2">
            <span><i style={{ background: "var(--ce)" }} />Calls (CE)</span>
            <span><i style={{ background: "var(--pe)" }} />Puts (PE)</span>
            <span>Contracts, 20 strikes each side</span>
          </div>
          <div style={{ height: 290 }}>
            <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 290 }}>
              <BarChart data={near} margin={{ top: 22, right: 24, left: 0, bottom: 0 }} barGap={1} barCategoryGap="18%">
                <CartesianGrid vertical={false} stroke="var(--raise)" />
                <XAxis dataKey="strike" tick={TICK} stroke="var(--line)" tickFormatter={(v: number) => num(v, 0)} minTickGap={18} />
                <YAxis tick={TICK} stroke="var(--line)" width={52} tickFormatter={lakh} />
                <Tooltip {...TIP} cursor={{ fill: "var(--raise)" }} labelFormatter={(v) => `Strike ${num(Number(v), 0)}`}
                  formatter={(v, name) => [num(Number(v), 0), name]} />
                <ReferenceLine x={nearest(d.spot)} stroke="var(--spot)" strokeWidth={1.5} strokeDasharray="6 4"
                  label={{ value: `Spot ${num(d.spot, 0)}`, position: "top", fill: "var(--ink)", fontSize: 12 }} />
                {d.max_pain != null && nearest(d.max_pain) !== nearest(d.spot) && (
                  <ReferenceLine x={nearest(d.max_pain)} stroke="var(--ink-2)" strokeWidth={1.5} strokeDasharray="6 4"
                    label={{ value: `Max pain ${num(d.max_pain, 0)}`, position: "insideTop", fill: "var(--ink)", fontSize: 12 }} />
                )}
                <Bar name="Calls" dataKey={change ? "ce_oi_change" : "ce_oi"} fill="var(--ce)" radius={[3, 3, 0, 0]} maxBarSize={24} isAnimationActive={false} />
                <Bar name="Puts" dataKey={change ? "pe_oi_change" : "pe_oi"} fill="var(--pe)" radius={[3, 3, 0, 0]} maxBarSize={24} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
      {view === "Table" && (
        <div className="scroll tall mt-2" tabIndex={0}>
          <table>
            <thead><tr><th>Strike</th><th>Call OI</th><th>Change</th><th>IV</th><th>Price</th><th>Put OI</th><th>Change</th><th>IV</th><th>Price</th></tr></thead>
            <tbody>
              {near.map((s) => (
                <tr key={s.strike}>
                  <td className="n">{s.strike === d.atm_strike ? <strong>{num(s.strike, 0)}</strong> : num(s.strike, 0)}</td>
                  <td className="n">{num(s.ce_oi, 0)}</td><td className="n">{num(s.ce_oi_change, 0)}</td><td className="n">{num(s.ce_iv)}</td><td className="n">{num(s.ce_ltp)}</td>
                  <td className="n">{num(s.pe_oi, 0)}</td><td className="n">{num(s.pe_oi_change, 0)}</td><td className="n">{num(s.pe_iv)}</td><td className="n">{num(s.pe_ltp)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {view === "Payoff simulator" && <Payoff key={d.expiry} d={d} />}
    </>
  );
}

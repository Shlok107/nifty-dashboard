import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { num } from "@/lib/format";
import { payoffAt, premiumFor, presetLegs, PRESETS, summarise, type Leg } from "@/lib/payoff";
import type { ModuleOf } from "@/lib/types";
import { Tile } from "../shell/bits";
import { TICK, TIP } from "./M04Options";

const rupees = (v: number | null, none: string) => (v == null ? none : `₹${num(v, 0)}`);

export function Payoff({ d }: { d: ModuleOf<"options">["data"] }) {
  const [legs, setLegs] = useState<Leg[]>(() => presetLegs("Iron condor", d));
  const strikes = d.strikes.map((s) => s.strike);
  const edit = (i: number, change: Partial<Leg>) =>
    setLegs((prev) => prev.map((g, j) => {
      if (j !== i) return g;
      const next = { ...g, ...change };
      // a different contract has a different price, so prefill it again
      if ("strike" in change || "kind" in change) next.premium = premiumFor(d, next.strike, next.kind);
      return next;
    }));

  const lo = strikes[0];
  const hi = strikes[strikes.length - 1];
  const total = summarise(legs, d.lot_size);
  const xs = [...new Set([
    ...Array.from({ length: 81 }, (_, i) => Math.round(lo + ((hi - lo) * i) / 80)),
    ...legs.map((g) => g.strike), ...total.breakevens.filter((b) => b > lo && b < hi),
  ])].sort((a, b) => a - b);
  const data = xs.map((x) => ({ x, pnl: payoffAt(legs, x, d.lot_size) }));

  return (
    <div className="mt-2">
      <div className="row">
        {PRESETS.map((p) => <button key={p} type="button" className="btn tiny" onClick={() => setLegs(presetLegs(p, d))}>{p}</button>)}
        <button type="button" className="btn tiny" disabled={legs.length >= 8}
          onClick={() => setLegs((p) => [...p, { strike: d.atm_strike, kind: "CE", side: 1, lots: 1, premium: premiumFor(d, d.atm_strike, "CE") }])}>Add leg</button>
      </div>
      <div className="scroll my-2">
        <table>
          <thead><tr><th>Side</th><th>Strike</th><th>Type</th><th>Lots</th><th>Premium</th><th></th></tr></thead>
          <tbody>
            {legs.map((g, i) => (
              <tr key={i}>
                <td>
                  <select className="field" aria-label={`Leg ${i + 1} side`} value={g.side} onChange={(e) => edit(i, { side: Number(e.target.value) as 1 | -1 })}>
                    <option value={1}>Buy</option><option value={-1}>Sell</option>
                  </select>
                </td>
                <td>
                  <select className="field n" aria-label={`Leg ${i + 1} strike`} value={g.strike} onChange={(e) => edit(i, { strike: Number(e.target.value) })}>
                    {strikes.map((s) => <option key={s} value={s}>{num(s, 0)}</option>)}
                  </select>
                </td>
                <td>
                  <select className="field" aria-label={`Leg ${i + 1} type`} value={g.kind} onChange={(e) => edit(i, { kind: e.target.value as Leg["kind"] })}>
                    <option>CE</option><option>PE</option>
                  </select>
                </td>
                <td><input className="field n" type="number" min={1} max={500} aria-label={`Leg ${i + 1} lots`} style={{ width: "4.5rem" }} value={g.lots}
                  onChange={(e) => edit(i, { lots: Math.min(500, Math.max(1, Math.round(Number(e.target.value)) || 1)) })} /></td>
                <td><input className="field n" type="number" min={0} step={0.05} aria-label={`Leg ${i + 1} premium`} style={{ width: "6rem" }} value={g.premium}
                  onChange={(e) => edit(i, { premium: Math.max(0, Number(e.target.value) || 0) })} /></td>
                <td><button type="button" className="btn tiny" aria-label={`Remove leg ${i + 1}`} onClick={() => setLegs((p) => p.filter((_, j) => j !== i))}>Remove</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {legs.length === 0 ? <p className="dim">Add a leg or pick a strategy to see its payoff.</p> : (
        <>
          <div className="tiles">
            <Tile k="Max profit"><span className="n">{rupees(total.maxProfit, "Unlimited")}</span></Tile>
            <Tile k="Max loss"><span className="n">{rupees(total.maxLoss, "Unlimited")}</span></Tile>
            <Tile k="Breakeven at expiry"><span className="n">{total.breakevens.map((b) => num(b, 0)).join(", ") || "None"}</span></Tile>
          </div>
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 240 }}>
              <LineChart data={data} margin={{ top: 20, right: 24, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="var(--raise)" />
                <XAxis dataKey="x" type="number" domain={[lo, hi]} tick={TICK} stroke="var(--line)" tickFormatter={(v: number) => num(v, 0)} />
                <YAxis tick={TICK} stroke="var(--line)" width={64} tickFormatter={(v: number) => num(v, 0)} />
                <Tooltip {...TIP} labelFormatter={(v) => `Nifty at ${num(Number(v), 0)}`} formatter={(v) => [`₹${num(Number(v), 0)}`, "Profit or loss"]} />
                <ReferenceLine y={0} stroke="var(--ink-3)" />
                <ReferenceLine x={d.spot} stroke="var(--spot)" strokeWidth={1.5} strokeDasharray="6 4"
                  label={{ value: `Spot ${num(d.spot, 0)}`, position: "top", fill: "var(--ink)", fontSize: 12 }} />
                <Line dataKey="pnl" stroke="var(--ce)" strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="small dim">Payoff at expiry for a lot size of {d.lot_size}, before brokerage and taxes.</p>
        </>
      )}
    </div>
  );
}

import { useState } from "react";
import { day, num, signed } from "@/lib/format";
import type { ModuleOf, Zone } from "@/lib/types";
import { TabRow } from "../shell/bits";

const HEIGHT = 432; // matches .ladder in globals.css
const GAP = 19;

/** Zones closest to spot win the space; the rest stay in the "All levels" list. The nearest support and
 * resistance always show, moved just clear of the spot line when they are too close to it. */
export function place(zones: Zone[], spot: number, reach: number, isNear: (z: Zone) => boolean) {
  const y = (p: number) => HEIGHT / 2 - ((p - spot) / (spot * reach)) * (HEIGHT / 2 - 12);
  const used = [y(spot)];
  const out: { zone: Zone; top: number }[] = [];
  const order = [...zones].sort((a, b) => Number(isNear(b)) - Number(isNear(a)) || Math.abs(a.distance_pct) - Math.abs(b.distance_pct));
  for (const zone of order) {
    const top = isNear(zone)
      ? Math.max(8, Math.min(HEIGHT - 8, zone.mid > spot ? Math.min(y(zone.mid), y(spot) - GAP) : Math.max(y(zone.mid), y(spot) + GAP)))
      : y(zone.mid);
    if (top < 8 || top > HEIGHT - 8 || used.some((u) => Math.abs(u - top) < GAP)) continue;
    used.push(top);
    out.push({ zone, top });
  }
  return out;
}

function Ladder({ d }: { d: ModuleOf<"levels">["data"] }) {
  const strong = d.zones.filter((z) => z.significant);
  const isNear = (z: Zone) => z.mid === d.nearest_support?.mid || z.mid === d.nearest_resistance?.mid;
  const rungs = place(strong, d.spot, 0.025, isNear);
  return (
    <div className="ladder" role="img" aria-label={`Price ladder. Spot ${num(d.spot)}. Nearest support ${num(d.nearest_support?.mid)}, nearest resistance ${num(d.nearest_resistance?.mid)}.`}>
      <div className="rail" />
      {rungs.map(({ zone, top }) => (
        <div key={zone.mid} className={`rung ${isNear(zone) ? "near" : ""}`} style={{ top }} title={zone.labels.join(", ")}>
          <span className="n price">{num(zone.mid, 0)}</span>
          <span className="bar" style={{ width: 8 + Math.min(zone.strength, 12) * 7, background: zone.mid > d.spot ? "var(--down)" : "var(--up)" }} />
          <span className="what">{zone.mid > d.spot ? "R" : "S"} {signed(zone.distance_pct)}% {zone.labels[0]}{zone.strength > 1 ? ` +${zone.strength - 1}` : ""}</span>
        </div>
      ))}
      <div className="rung spot" style={{ top: HEIGHT / 2 }}><span className="n price">{num(d.spot, 0)}</span>Spot</div>
    </div>
  );
}

const SETS = [["classic", "Classic"], ["fibonacci", "Fibonacci"], ["camarilla", "Camarilla"]] as const;
const ORDER = ["R4", "R3", "R2", "R1", "P", "S1", "S2", "S3", "S4"];
const VIEWS = ["Ladder", "Pivots", "Swings", "All levels"] as const;

export function M02Levels({ module }: { module: ModuleOf<"levels"> }) {
  const d = module.data;
  const [view, setView] = useState<(typeof VIEWS)[number]>("Ladder");
  return (
    <>
      <div className="row">
        <TabRow label="Levels view" tabs={VIEWS} value={view} onChange={setView} />
        <span className="small dim">for {day(d.for_session)}</span>
      </div>
      {view === "Ladder" && (
        <>
          <Ladder d={d} />
          <p className="small dim">A longer bar means more methods agree on that price.</p>
        </>
      )}
      {view === "Pivots" && d.pivots.map((p) => (
        <div key={p.timeframe} className="scroll">
          <h3>{p.timeframe[0].toUpperCase() + p.timeframe.slice(1)} <span className="small dim">from {p.period}</span></h3>
          <table>
            <thead><tr><th>Level</th>{SETS.map(([, n]) => <th key={n}>{n}</th>)}</tr></thead>
            <tbody>
              {ORDER.map((k) => (
                <tr key={k}><td>{k}</td>{SETS.map(([s]) => <td key={s} className="n">{num(p[s][k])}</td>)}</tr>
              ))}
            </tbody>
          </table>
          <p className="small">
            CPR <span className="n">{num(p.cpr.bc)} – {num(p.cpr.tc)}</span>, width <span className="n">{num(p.cpr.width_pct)}%</span>
            {p.cpr.narrow && ". Narrow, which often comes before a trending session"}
          </p>
        </div>
      ))}
      {view === "Swings" && (
        <table>
          <thead><tr><th>Date</th><th>Type</th><th>Price</th></tr></thead>
          <tbody>
            {[...d.swings].sort((a, b) => b.date.localeCompare(a.date)).map((s) => (
              <tr key={s.kind + s.date}><td>{day(s.date)}</td><td>Swing {s.kind}</td><td className="n">{num(s.price)}</td></tr>
            ))}
          </tbody>
        </table>
      )}
      {view === "All levels" && (
        <div className="scroll tall" tabIndex={0}>
          <table>
            <thead><tr><th>Level</th><th>From</th><th>Price</th><th>Distance</th></tr></thead>
            <tbody>
              {d.ladder.map((l, i) => (
                <tr key={i}><td>{l.type}</td><td>{l.timeframe || "–"}</td><td className="n">{num(l.price)}</td><td className="n">{signed(l.distance_pct)}%</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

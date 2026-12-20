import { useState } from "react";
import { day, num, signed } from "@/lib/format";
import type { ModuleOf } from "@/lib/types";
import { Delta, ModeBadge } from "../shell/bits";
import { tint } from "./M05Macro";

type Row = ModuleOf<"sectors">["data"]["sectors"][number];
const COLS: [keyof Row, string][] = [["name", "Index"], ["last", "Last"], ["change_1d", "1 day"], ["change_1w", "1 week"],
  ["change_1m", "1 month"], ["rs_1m", "RS vs Nifty"], ["above_50dma", "50-day avg"]];

export function M10Sectors({ module, onHeavy }: { module: ModuleOf<"sectors">; onHeavy: () => void }) {
  const [sort, setSort] = useState<{ key: keyof Row; down: boolean }>({ key: "change_1d", down: true });
  const rows = [...module.data.sectors].sort((a, b) => {
    const [x, y] = [a[sort.key], b[sort.key]];
    if (x == null || y == null) return Number(x == null) - Number(y == null);
    const order = typeof x === "string" ? x.localeCompare(String(y)) : Number(x) - Number(y);
    return sort.down ? -order : order;
  });
  return (
    <>
      <div className="heat">
        {module.data.sectors.map((s) => (
          <button key={s.key} type="button" style={{ background: tint(s.change_1d, 2) || "var(--raise)" }} onClick={onHeavy} title={`${s.name}: open the heavyweights table`}>
            <span className="block">{s.name}</span>
            <span className="n">{s.change_1d > 0 ? "▲ " : s.change_1d < 0 ? "▼ " : ""}{signed(s.change_1d)}%</span>
          </button>
        ))}
      </div>
      <div className="scroll" tabIndex={0}>
        <table>
          <thead>
            <tr>
              {COLS.map(([k, label]) => (
                <th key={k} aria-sort={sort.key === k ? (sort.down ? "descending" : "ascending") : "none"}>
                  <button type="button" onClick={() => setSort({ key: k, down: sort.key === k ? !sort.down : k !== "name" })}>
                    {label}{sort.key === k ? (sort.down ? " ↓" : " ↑") : ""}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.key} onClick={onHeavy} style={{ cursor: "pointer" }}>
                <td>{s.name} {s.mode !== module.meta.mode && <ModeBadge mode={s.mode} />}</td>
                <td className="n">{num(s.last)}</td>
                <td><Delta v={s.change_1d} /></td><td><Delta v={s.change_1w} /></td><td><Delta v={s.change_1m} /></td><td><Delta v={s.rs_1m} /></td>
                <td>{s.above_50dma == null ? "–" : s.above_50dma ? "above" : "below"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button type="button" className="btn mt-3 self-start" onClick={onHeavy}>Show Nifty heavyweights</button>
    </>
  );
}

export function Heavyweights({ module }: { module: ModuleOf<"sectors"> }) {
  const d = module.data;
  return (
    <>
      <p className="my-2">
        These stocks moved Nifty by <Delta v={d.points_sum} digits={1} suffix=" points" />. The whole index moved <Delta v={d.nifty_change} digits={1} suffix=" points" />.
      </p>
      <div className="scroll" tabIndex={0}>
        <table>
          <thead><tr><th>Stock</th><th>Weight</th><th>Last</th><th>1 day</th><th>Points</th><th>RS vs Nifty</th><th>S1</th><th>Pivot</th><th>R1</th><th>52-week range</th></tr></thead>
          <tbody>
            {d.heavyweights.map((h) => (
              <tr key={h.symbol}>
                <td>{h.name}</td><td className="n">{num(h.weight)}%</td><td className="n">{num(h.last)}</td><td><Delta v={h.change_1d} /></td>
                <td><Delta v={h.points} digits={1} suffix="" /></td><td><Delta v={h.rs_1m} /></td>
                <td className="n">{num(h.s1)}</td><td className="n">{num(h.pivot)}</td><td className="n">{num(h.r1)}</td>
                <td className="n" title={`${num(h.year.low)} to ${num(h.year.high)}`}>{num(h.year.position * 100, 0)}% up</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small dim mt-2">Weights are from {day(d.weights_as_of)}. Relative strength (RS) compares the 1-month return with Nifty.</p>
    </>
  );
}

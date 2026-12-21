import { asOf, num, signed } from "@/lib/format";
import type { ModuleOf } from "@/lib/types";
import { Delta, ModeBadge, Spark, Tile } from "../shell/bits";

const NAMES: Record<string, string> = {
  bank: "Bank", finnifty: "Fin", midcap: "Mid", smallcap: "Small", it: "IT", auto: "Auto", pharma: "Pharma", fmcg: "FMCG",
  metal: "Metals", energy: "Energy", defence: "Defence",
};

export function tint(v: number, max: number): string {
  if (!v) return "transparent";
  const share = Math.round(14 + Math.min(1, Math.abs(v) / max) * 40);
  return `color-mix(in srgb, var(${v > 0 ? "--up" : "--down"}) ${share}%, var(--panel))`;
}

export function M05Macro({ module }: { module: ModuleOf<"macro"> }) {
  const d = module.data;
  return (
    <>
      <div className="tiles">
        {d.gift && (
          <Tile k="GIFT Nifty gap" sub={<>{d.gift.label}, {num(d.gift.last)}<br />{asOf(d.gift.traded_at)}</>}><Delta v={d.gift.gap_pct} /></Tile>
        )}
        {d.tiles.map((t) => (
          <Tile key={t.key} k={t.name} sub={
            <>
              {t.change_bp != null ? <Delta v={t.change_bp} digits={1} suffix=" bp" /> : t.change_pct != null && <Delta v={t.change_pct} />}
              {t.mode !== module.meta.mode && <ModeBadge mode={t.mode} />}
              <Spark data={t.spark} label={t.name} />
            </>
          }>
            <span className="n">{t.unit === "₹" ? "₹" : ""}{num(t.value)}{t.unit === "%" ? "%" : ""}</span>{" "}
            {t.unit.startsWith("USD") && <span className="small dim">{t.unit}</span>}
          </Tile>
        ))}
      </div>
      <details className="fold">
      <summary>If this happens, who gains and who loses</summary>
      <div className="scroll" tabIndex={0}>
        <table>
          <thead><tr><th>Shock</th><th>Today</th>{d.sectors.map((s) => <th key={s}>{NAMES[s] ?? s}</th>)}</tr></thead>
          <tbody>
            {d.shocks.map((r) => (
              <tr key={r.key}>
                <td className="whitespace-nowrap">{r.active ? <strong>{r.label} (active)</strong> : r.label}</td>
                <td className="n">{r.move == null ? "–" : signed(r.move, r.unit === "bp" ? 1 : 2, r.unit === "bp" ? " bp" : "%")}</td>
                {r.cells.map((c) => (
                  <td key={c.sector} className="n" title={c.why} style={{ background: tint(c.score, 2) }}>{c.score === 0 ? "0" : signed(c.score, 0)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small dim">Rule of thumb from −2 (hurts most) to +2 (helps most). Hover a cell for the reason. A row turns active at half the shock size.</p>
      </details>
    </>
  );
}

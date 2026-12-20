import { day, num, signed } from "@/lib/format";
import type { ModuleOf } from "@/lib/types";
import { Delta, Spark, Tile } from "../shell/bits";

export function M03Metrics({ module }: { module: ModuleOf<"metrics"> }) {
  const d = module.data;
  const s = d.sparklines;
  const n = (v: number | null, digits = 2) => <span className="n">{num(v, digits)}</span>;
  const rsiNote = d.rsi14 == null ? undefined : d.rsi14 >= 70 ? "overbought" : d.rsi14 <= 30 ? "oversold" : "neutral";
  const span = d.flow_days < 5 ? `last ${d.flow_days} session${d.flow_days === 1 ? "" : "s"}` : "5 sessions";
  return (
    <>
      <div className="tiles">
        <Tile k="P/E">{n(d.pe)}</Tile>
        <Tile k="P/B">{n(d.pb)}</Tile>
        <Tile k="Dividend yield">{n(d.div_yield)}%</Tile>
        <Tile k="India VIX" sub={<><Delta v={d.vix_change_pct} /><Spark data={s.vix} label="India VIX" /></>}>{n(d.vix)}</Tile>
        <Tile k="RSI (14)" sub={<>{rsiNote}<Spark data={s.rsi} label="RSI" /></>}>{n(d.rsi14, 1)}</Tile>
        <Tile k="MACD histogram" sub={<>{num(d.macd, 1)} / {num(d.macd_signal, 1)}<Spark data={s.macd} label="MACD histogram" /></>}><Delta v={d.macd_hist} digits={1} suffix="" /></Tile>
        <Tile k="ADX (14)" sub={<>+DI {num(d.plus_di, 0)}, −DI {num(d.minus_di, 0)}<Spark data={s.adx} label="ADX" /></>}>{n(d.adx14, 1)}</Tile>
        <Tile k="ATR (14)" sub={<>{num(d.atr_pct)}% of price<Spark data={s.atr} label="ATR" /></>}>{n(d.atr14, 1)}</Tile>
        <Tile k={`FII cash${d.flows_date ? `, ${day(d.flows_date)}` : ""}`} sub={<>{signed(d.fii_5d, 0)} over {span}<Spark data={s.fii} label="FII net" /></>}><Delta v={d.fii_net} digits={0} suffix=" cr" /></Tile>
        <Tile k={`DII cash${d.flows_date ? `, ${day(d.flows_date)}` : ""}`} sub={<>{signed(d.dii_5d, 0)} over {span}<Spark data={s.dii} label="DII net" /></>}><Delta v={d.dii_net} digits={0} suffix=" cr" /></Tile>
        <Tile k="FII index futures" sub={<>{num(d.fii_fut_long, 0)} long, {num(d.fii_fut_short, 0)} short</>}>{n(d.fii_fut_ratio)} <span className="small dim">long/short</span></Tile>
      </div>
      <div className="scroll mt-3">
        <table>
          <thead><tr><th>Average</th>{d.moving_averages.map((m) => <th key={m.period}>{m.period}-day</th>)}</tr></thead>
          <tbody>
            {(["sma", "ema"] as const).map((kind) => (
              <tr key={kind}>
                <td>{kind.toUpperCase()}</td>
                {d.moving_averages.map((m) => {
                  const above = kind === "sma" ? m.above_sma : m.above_ema;
                  return (
                    <td key={m.period}>
                      <span className="n">{num(m[kind])}</span>{" "}
                      {above != null && <span className={`small ${above ? "up" : "down"}`}>{above ? "▲ above" : "▼ below"}</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

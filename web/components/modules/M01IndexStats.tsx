import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { fetchChart } from "@/lib/api";
import { day, num, signed } from "@/lib/format";
import { useStored } from "@/lib/storage";
import type { ChartData, ModuleOf, Timeframe } from "@/lib/types";
import { Delta, MODE_LABEL, RangeBar, TabRow, Tile } from "../shell/bits";
import type { Overlays } from "./PriceChart";

const PriceChart = dynamic(() => import("./PriceChart"), { ssr: false });
const FRAMES: Timeframe[] = ["1D", "1W", "1M", "6M", "1Y", "MAX"];
const TOGGLES: [keyof Overlays, string][] = [["ema", "EMA 20/50/200"], ["bands", "Bollinger"], ["cone", "Probability cone"]];

export function M01IndexStats({ module, stamp, look }: { module: ModuleOf<"index_stats">; stamp: string; look: string }) {
  const d = module.data;
  const [tf, setTf] = useStored<Timeframe>("tf", "6M");
  const [overlays, setOverlays] = useStored<Overlays>("overlays", { ema: true, bands: false, cone: true });
  const [chart, setChart] = useState<ChartData | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    fetchChart(tf).then(
      (c) => { if (current) { setChart(c); setFailed(false); } },
      () => { if (current) setFailed(true); },
    );
    return () => { current = false; };
  }, [tf, stamp]);

  const ratio = (v: number | null) => (v == null ? "no average yet" : `${num(v)}× the 20-day average`);
  return (
    <>
      <div className="tiles">
        <Tile k="Change" sub={<>from {num(d.prev_close)}</>}><Delta v={d.change} suffix="" /></Tile>
        <Tile k={`Futures ${day(d.futures_expiry)}`} sub={`${signed(d.futures_basis)} basis${d.futures_estimated ? ", estimated" : ""}`}>
          <span className="n">{num(d.futures_ltp)}</span>
        </Tile>
        <Tile k="Advances / declines" sub={d.ad_ratio == null ? undefined : `ratio ${num(d.ad_ratio)}`}>
          <span className="n">{d.advances ?? "–"} / {d.declines ?? "–"}</span>
        </Tile>
        <Tile k="Turnover" sub={ratio(d.turnover_ratio)}><span className="n">₹{num(d.turnover_cr, 0)} cr</span></Tile>
        <Tile k="Volume, last full day" sub="vs the 20-day average"><span className="n">{d.volume_ratio == null ? "–" : `${num(d.volume_ratio)}×`}</span></Tile>
      </div>
      <div className="grid gap-4 my-3 sm:grid-cols-3">
        <RangeBar label="Day" range={d.day} />
        <RangeBar label="Week" range={d.week} />
        <RangeBar label="52 weeks" range={d.year} />
      </div>
      <div className="row mb-1">
        <TabRow label="Chart period" tabs={FRAMES} value={tf} onChange={setTf} />
        {TOGGLES.map(([k, label]) => (
          <button key={k} type="button" className="btn tiny" aria-pressed={overlays[k]}
            onClick={() => setOverlays((o) => ({ ...o, [k]: !o[k] }))}>{label}</button>
        ))}
        {chart && chart.meta.mode !== module.meta.mode && <span className="flag">Chart: {MODE_LABEL[chart.meta.mode]}</span>}
      </div>
      {failed && <p className="flag">The chart did not load. It will retry on the next update.</p>}
      {chart ? <PriceChart data={chart} overlays={overlays} look={look} /> : <div style={{ height: 400 }} />}
      {overlays.ema && (
        <div className="legend">
          <span><i style={{ background: "var(--ce)" }} />EMA 20</span>
          <span><i style={{ background: "var(--pe)" }} />EMA 50</span>
          <span><i style={{ background: "var(--ink-2)" }} />EMA 200</span>
        </div>
      )}
    </>
  );
}

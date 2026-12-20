import { useEffect, useRef } from "react";
import {
  CandlestickSeries, createChart, HistogramSeries, LineSeries, LineStyle, type IChartApi, type IPrimitivePaneRenderer,
  type ISeriesApi, type ISeriesPrimitive, type SeriesAttachedParameter, type Time, type UTCTimestamp,
} from "lightweight-charts";
import { num } from "@/lib/format";
import type { ChartData } from "@/lib/types";

export interface Overlays {
  ema: boolean;
  bands: boolean;
  cone: boolean;
}

// The library has no time zones. Shifting by the IST offset makes its UTC labels read as IST.
const ist = (t: number) => (t + 19800) as UTCTimestamp;

interface ConeShape {
  time: UTCTimestamp;
  low1: number;
  high1: number;
  low2: number;
  high2: number;
}

/** Shades the 1 and 2 sigma bands to the right of the last bar. */
class ConeBand implements ISeriesPrimitive<Time> {
  private host: SeriesAttachedParameter<Time> | null = null;
  constructor(private points: ConeShape[], private color: string) {}
  attached(p: SeriesAttachedParameter<Time>) {
    this.host = p;
  }
  detached() {
    this.host = null;
  }
  autoscaleInfo() {
    if (!this.points.length) return null;
    const last = this.points[this.points.length - 1];
    return { priceRange: { minValue: last.low2, maxValue: last.high2 } };
  }
  paneViews() {
    const renderer: IPrimitivePaneRenderer = {
      draw: (target) =>
        target.useMediaCoordinateSpace(({ context: ctx }) => {
          if (!this.host) return;
          const { chart, series } = this.host;
          const band = (lo: "low1" | "low2", hi: "high1" | "high2", alpha: number) => {
            const pts = this.points.map((p) => ({
              x: chart.timeScale().timeToCoordinate(p.time), a: series.priceToCoordinate(p[hi]), b: series.priceToCoordinate(p[lo]),
            })).filter((p) => p.x !== null && p.a !== null && p.b !== null) as { x: number; a: number; b: number }[];
            if (pts.length < 2) return;
            ctx.beginPath();
            pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.a) : ctx.moveTo(p.x, p.a)));
            [...pts].reverse().forEach((p) => ctx.lineTo(p.x, p.b));
            ctx.closePath();
            ctx.globalAlpha = alpha;
            ctx.fillStyle = this.color;
            ctx.fill();
            ctx.globalAlpha = 1;
          };
          band("low2", "high2", 0.14);
          band("low1", "high1", 0.2);
        }),
    };
    return [{ renderer: () => renderer }];
  }
}

export default function PriceChart({ data, overlays, look }: { data: ChartData; overlays: Overlays; look: string }) {
  const box = useRef<HTMLDivElement>(null);
  const tip = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = box.current;
    if (!el || !data.candles.length) return;
    const css = getComputedStyle(document.documentElement);
    const c = (name: string) => css.getPropertyValue(name).trim();
    const intraday = data.timeframe === "1D" || data.timeframe === "1W";
    const chart: IChartApi = createChart(el, {
      autoSize: true,
      layout: { background: { color: c("--panel") }, textColor: c("--ink-2"), fontFamily: c("--mono"), fontSize: 11, panes: { separatorColor: c("--line") } },
      grid: { vertLines: { visible: false }, horzLines: { color: c("--raise") } },
      rightPriceScale: { borderColor: c("--line") },
      timeScale: { borderColor: c("--line"), timeVisible: intraday, secondsVisible: false },
      localization: { locale: "en-IN", priceFormatter: (p: number) => num(p, 0) },
    });
    const price: ISeriesApi<"Candlestick"> = chart.addSeries(CandlestickSeries, {
      upColor: c("--up"), downColor: c("--down"), wickUpColor: c("--up"), wickDownColor: c("--down"), borderVisible: false,
      priceLineColor: c("--spot"),
    });
    const bars = data.candles.map((k) => ({ ...k, time: ist(k.time) }));
    const last = bars[bars.length - 1];
    const cone: ConeShape[] = overlays.cone && data.timeframe !== "MAX" && data.cone.length
      ? [{ time: last.time, low1: last.close, high1: last.close, low2: last.close, high2: last.close },
        ...data.cone.map((p) => ({ ...p, time: (Date.parse(`${p.date}T00:00:00Z`) / 1000) as UTCTimestamp }))
          .filter((p) => p.time > last.time)]
      : [];
    // bars without prices reserve room on the time axis for the cone
    price.setData([...bars.map(({ time, open, high, low, close }) => ({ time, open, high, low, close })), ...cone.slice(1).map(({ time }) => ({ time }))]);
    if (cone.length) price.attachPrimitive(new ConeBand(cone, c("--spot")));

    const line = (key: "ema20" | "ema50" | "ema200" | "bb_upper" | "bb_mid" | "bb_lower", color: string, dashed = false) =>
      chart.addSeries(LineSeries, {
        color, lineWidth: 2, lineStyle: dashed ? LineStyle.Dotted : LineStyle.Solid, priceLineVisible: false,
        lastValueVisible: false, crosshairMarkerVisible: false,
      }).setData(bars.filter((k) => k[key] != null).map((k) => ({ time: k.time, value: k[key] as number })));
    if (overlays.ema) {
      line("ema20", c("--ce"));
      line("ema50", c("--pe"));
      line("ema200", c("--ink-2"));
    }
    if (overlays.bands) (["bb_upper", "bb_mid", "bb_lower"] as const).forEach((k) => line(k, c("--ink-3"), true));

    if (bars.some((k) => k.volume > 0)) {
      chart.addSeries(HistogramSeries, { color: c("--line"), priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false }, 1)
        .setData(bars.map((k) => ({ time: k.time, value: k.volume })));
      chart.panes()[1].setStretchFactor(0.18);
    }
    chart.subscribeCrosshairMove((p) => {
      if (!tip.current) return;
      const k = bars.find((b) => b.time === p.time) ?? last;
      tip.current.textContent = `O ${num(k.open)}  H ${num(k.high)}  L ${num(k.low)}  C ${num(k.close)}`;
    });
    if (tip.current) tip.current.textContent = `O ${num(last.open)}  H ${num(last.high)}  L ${num(last.low)}  C ${num(last.close)}`;
    // fitContent stops at the last real bar and would push the cone off the right edge
    chart.timeScale().setVisibleLogicalRange({ from: -0.5, to: bars.length + Math.max(0, cone.length - 1) });
    return () => chart.remove();
  }, [data, overlays, look]);

  return (
    <>
      <div ref={tip} className="n small dim" style={{ whiteSpace: "pre-wrap", minHeight: "1.3em" }} />
      <div ref={box} style={{ flex: "1 1 380px", minHeight: 380 }} role="img" aria-label={`Nifty 50 candlestick chart, ${data.timeframe}`} />
    </>
  );
}

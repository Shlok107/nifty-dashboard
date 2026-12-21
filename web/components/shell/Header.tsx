import { useEffect, useState, type RefObject } from "react";
import { ago, asOf, num } from "@/lib/format";
import { getModule, type Mode, type Snapshot } from "@/lib/types";
import { Delta, MODE_LABEL, ModeBadge } from "./bits";

const STATUS: Record<Snapshot["market_status"], string> = {
  open: "NSE Open", pre_open: "NSE Pre-open", closed: "NSE Closed", holiday: "NSE Holiday", weekend: "NSE Closed",
};
const BRIEF: Record<Snapshot["brief"]["state"], [string, string]> = {
  sent: ["live", "Brief sent today"],
  pending: ["cached", "Brief scheduled"],
  failed: ["failed", "Brief failed"],
  not_configured: ["", "Brief email not set up"],
  disabled: ["", "Brief off"],
};

export function Header({ snap, error, refreshing, onRefresh, onTheme, cvd, onCvd, onWatch, onHelp, query, setQuery, searchRef }: {
  snap: Snapshot; error: string | null; refreshing: boolean; onRefresh: () => void; onTheme: () => void; cvd: boolean;
  onCvd: () => void; onWatch: () => void; onHelp: () => void; query: string; setQuery: (q: string) => void;
  searchRef: RefObject<HTMLInputElement | null>;
}) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    setNow(Date.now());
    const t = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(t);
  }, [snap]);
  const idx = getModule(snap, "index_stats").data;
  const order: Mode[] = ["live", "cached", "seeded"];
  const worst = order[Math.max(...snap.modules.map((m) => order.indexOf(m.meta.mode)))];
  const [dot, brief] = BRIEF[snap.brief.state];
  const next = snap.brief.next_run_ist;
  return (
    <header className="top">
      {error && <div className="banner" role="alert">Not updating: {error}. Showing the last data received.</div>}
      {snap.brief.state === "failed" && <div className="banner" role="alert">Morning brief failed: {snap.brief.error}</div>}
      <div className="top-row">
        <h1 className="ticker">
          <span>Nifty 50</span>
          <strong className="n">{num(idx.ltp)}</strong>
          <Delta v={idx.change_pct} />
        </h1>
        <span className={`pill ${snap.market_status}`}>{STATUS[snap.market_status]}</span>
        <span className="small faint" title={`${MODE_LABEL[worst]} (the least fresh of the ten modules). Published ${asOf(snap.generated_at_ist)}`}>
          {worst === "live" ? <span className="sr-only">{MODE_LABEL.live}. </span> : <><ModeBadge mode={worst} />{" "}</>}
          Updated {ago(snap.generated_at_ist, now)}
        </span>
        {dot && <span className={`pill ${dot}`} title={next ? `Next: ${asOf(next)}` : undefined}>{brief}</span>}
        <div className="search">
          <input ref={searchRef} className="field" type="search" placeholder="Search news, watchlist"
            aria-label="Search news, watchlist" value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
        <div className="tools">
          <button type="button" className="btn main" onClick={onRefresh} disabled={refreshing}>
            {refreshing ? <><span className="spin" aria-hidden>↻</span> Refreshing</> : "Refresh"}
          </button>
          <button type="button" className="btn" onClick={onWatch}>Watchlist</button>
          <details className="menu">
            <summary className="btn">Display</summary>
            <div>
              <button type="button" className="link" onClick={onTheme}>Switch light or dark theme</button>
              <button type="button" className="link" aria-pressed={cvd} onClick={onCvd} title="Blue and orange instead of green and red">
                Colour-blind colours: {cvd ? "on" : "off"}
              </button>
              <button type="button" className="link" onClick={onHelp}>Keyboard shortcuts</button>
            </div>
          </details>
        </div>
      </div>
    </header>
  );
}

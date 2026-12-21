"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { API_BASE, STATIC, isOffline } from "@/lib/api";
import { num } from "@/lib/format";
import { SHORTCUTS, useShortcuts } from "@/lib/shortcuts";
import { load, save, useStored } from "@/lib/storage";
import { getModule, type Snapshot } from "@/lib/types";
import { useSnapshot } from "@/lib/useSnapshot";
import { quotes, triggered, type Alert } from "@/lib/watch";
import { M01IndexStats } from "./modules/M01IndexStats";
import { M02Levels } from "./modules/M02Levels";
import { M03Metrics } from "./modules/M03Metrics";
import { M04Options, useExpiry } from "./modules/M04Options";
import { M05Macro } from "./modules/M05Macro";
import { M06Projections } from "./modules/M06Projections";
import { M07Summary } from "./modules/M07Summary";
import { M08International } from "./modules/M08International";
import { M09Domestic } from "./modules/M09Domestic";
import { Heavyweights, M10Sectors } from "./modules/M10Sectors";
import { Drawer } from "./shell/bits";
import { Card } from "./shell/Card";
import { Header } from "./shell/Header";
import { Watchlist } from "./shell/Watchlist";

const TABS: [number, string][] = [[7, "Summary"], [1, "Index"], [3, "Metrics"], [2, "Levels"], [4, "Options"], [6, "Scenarios"],
  [5, "Macro"], [10, "Sectors"], [9, "India news"], [8, "World news"]];
/** Short card titles; the full module title stays in the tooltip and the exports. */
const LABEL: Record<number, string> = { 1: "Nifty 50", 2: "Support and resistance", 3: "Key metrics", 4: "Options", 5: "Macro",
  6: "Scenarios", 7: "Summary", 8: "World news", 9: "India news", 10: "Sectors and stocks" };
type Panel = "watch" | "heavy" | "help" | null;

export function Dashboard() {
  const { snap, error, refreshing, refresh } = useSnapshot();
  if (snap) return <Loaded snap={snap} error={error} refreshing={refreshing} refresh={refresh} />;
  return (
    <main className="grid-main" aria-busy={!error}>
      {error ? (
        <p className="mod active" role="alert" style={{ gridColumn: "1 / -1" }}>
          The dashboard data did not load ({error}). {!STATIC && "Start the server with run.sh or run.bat. "}This page retries every 15 seconds.
        </p>
      ) : TABS.map(([id]) => <div key={id} className="skeleton" style={{ gridColumn: "span 4" }} />)}
    </main>
  );
}

function Loaded({ snap, error, refreshing, refresh }: {
  snap: Snapshot; error: string | null; refreshing: boolean; refresh: () => Promise<string | null>;
}) {
  const [active, setActive] = useState(7);
  const [panel, setPanel] = useState<Panel>(null);
  const [query, setQuery] = useState("");
  const [look, setLook] = useState("");
  const [cvd, setCvd] = useStored("cvd", false);
  const [watched, setWatched] = useStored<string[]>("watchlist", ["nifty", "vix", "bank"]);
  const [alerts, setAlerts] = useStored<Alert[]>("alerts", []);
  const [toasts, setToasts] = useState<{ id: number; text: string }[]>([]);
  const search = useRef<HTMLInputElement>(null);
  const stamp = snap.generated_at_ist;
  const list = useMemo(() => quotes(snap), [snap]);
  const options = useExpiry(getModule(snap, "options"), stamp);

  const toastId = useRef(0);
  const toast = useCallback((text: string) => {
    const id = ++toastId.current;
    setToasts((t) => [...t, { id, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 6000);
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    if (cvd) root.dataset.cvd = "on";
    else delete root.dataset.cvd;
    setLook(`${root.dataset.theme}-${cvd}`);
  }, [cvd]);

  useEffect(() => {
    const hits = triggered(alerts, list);
    if (!hits.length) return;
    for (const a of hits) {
      const q = list.find((x) => x.key === a.key)!;
      const text = `${q.name} is ${a.op} ${num(a.value)}: now ${num(q.value)}`;
      toast(text);
      if ("Notification" in window && Notification.permission === "granted") {
        try {
          new Notification("Nifty dashboard", { body: text, tag: a.id });
        } catch {
          // Android Chrome only allows notifications from a service worker; the toast still shows
        }
      }
    }
    setAlerts((prev) => prev.map((a) => (hits.some((h) => h.id === a.id) ? { ...a, armed: false } : a)));
  }, [alerts, list, setAlerts, toast]);

  const toggleTheme = () => {
    const root = document.documentElement;
    const next = root.dataset.theme === "light" ? "dark" : "light";
    root.dataset.theme = next;
    save("theme", next);
    setLook(`${next}-${load("cvd", false)}`);
  };
  const onRefresh = async () => {
    const message = await refresh();
    if (message) toast(message);
  };
  const jump = (id: number) => {
    setActive(id);
    // after the tab switch on phones, where hidden modules cannot be scrolled to
    requestAnimationFrame(() => {
      const el = document.getElementById(`m${id}`);
      el?.scrollIntoView({ block: "start" });
      el?.focus({ preventScroll: true });
    });
  };

  useShortcuts((key) => {
    if (panel) {
      // Esc belongs to the open dialog; its own letter also closes it
      if ((key === "w" && panel === "watch") || (key === "h" && panel === "heavy") || (key === "?" && panel === "help")) setPanel(null);
      return false;
    }
    if (/^\d$/.test(key)) jump(key === "0" ? 10 : Number(key));
    else if (key === "r") void onRefresh();
    else if (key === "/") search.current?.focus();
    else if (key === "t") toggleTheme();
    else if (key === "w") setPanel("watch");
    else if (key === "h") setPanel("heavy");
    else if (key === "?") setPanel("help");
    else return false;
    return true;
  });

  const card = (id: number, body: React.ReactNode, meta?: Snapshot["modules"][number]["meta"]) => (
    <Card key={id} module={snap.modules[id - 1]} label={LABEL[id]} meta={meta} active={active === id}>{body}</Card>
  );
  const sectors = getModule(snap, "sectors");
  return (
    <>
      <Header snap={snap} error={error} refreshing={refreshing} onRefresh={onRefresh} onTheme={toggleTheme} cvd={cvd}
        onCvd={() => setCvd(!cvd)} onWatch={() => setPanel("watch")} onHelp={() => setPanel("help")} query={query}
        setQuery={setQuery} searchRef={search} />
      <main className="grid-main">
        {card(1, <M01IndexStats module={getModule(snap, "index_stats")} stamp={stamp} look={look} />)}
        {card(7, <M07Summary module={getModule(snap, "summary")} />)}
        {card(3, <M03Metrics module={getModule(snap, "metrics")} />)}
        {card(2, <M02Levels module={getModule(snap, "levels")} />)}
        {card(4, <M04Options {...options} />, options.module.meta)}
        {card(6, <M06Projections module={getModule(snap, "projections")} />)}
        {card(5, <M05Macro module={getModule(snap, "macro")} />)}
        {card(10, <M10Sectors module={sectors} onHeavy={() => setPanel("heavy")} />)}
        {card(9, <M09Domestic module={getModule(snap, "domestic")} query={query} />)}
        {card(8, <M08International module={getModule(snap, "international")} query={query} />)}
      </main>
      <footer className="small dim p-3 mx-auto" style={{ maxWidth: 1840 }}>
        <p>{getModule(snap, "summary").data.disclaimer}</p>
        <p>
          NSE and Yahoo data are for personal, non-commercial use, and may be delayed, change or stop without notice. Version {snap.app_version}.{" "}
          {!isOffline() && <a href={`${API_BASE}/api/health${STATIC ? ".json" : ""}`}>Data source health</a>}
        </p>
      </footer>
      <nav className="tabs" aria-label="Modules">
        {TABS.map(([id, name]) => (
          <button key={id} type="button" className="btn" aria-current={active === id} aria-pressed={active === id} onClick={() => jump(id)}>{name}</button>
        ))}
      </nav>
      <Drawer open={panel === "watch"} onClose={() => setPanel(null)} title="Watchlist and alerts">
        <Watchlist list={list} watched={watched} alerts={alerts} setAlerts={setAlerts} query={query}
          toggle={(key) => setWatched((w) => (w.includes(key) ? w.filter((k) => k !== key) : [...w, key]))} />
      </Drawer>
      <Drawer open={panel === "heavy"} onClose={() => setPanel(null)} title="Nifty heavyweights"><Heavyweights module={sectors} /></Drawer>
      <Drawer open={panel === "help"} onClose={() => setPanel(null)} title="Keyboard shortcuts">
        <table><tbody>{SHORTCUTS.map(([k, what]) => <tr key={k}><td className="n">{k}</td><td style={{ textAlign: "left" }}>{what}</td></tr>)}</tbody></table>
      </Drawer>
      <div className="toasts" role="status" aria-live="polite">{toasts.map((t) => <div key={t.id} className="toast">{t.text}</div>)}</div>
    </>
  );
}

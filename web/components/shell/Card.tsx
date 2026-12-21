import { Component, type ReactNode } from "react";
import { API_BASE, isOffline } from "@/lib/api";
import { asOf } from "@/lib/format";
import { useStored } from "@/lib/storage";
import type { AnyModule, Meta } from "@/lib/types";
import { MODE_LABEL } from "./bits";

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <p>
        This module could not be drawn. The others still work.{" "}
        <button type="button" className="btn tiny" onClick={() => this.setState({ failed: false })}>Try again</button>
      </p>
    );
  }
}

/** Frame shared by all modules: number, title, data mode and time, then export and collapse in one menu. */
export function Card({ module, label, meta = module.meta, active, children }: {
  module: AnyModule; label: string; meta?: Meta; active: boolean; children: ReactNode;
}) {
  const [closed, setClosed] = useStored(`closed:${module.key}`, false);
  const time = asOf(meta.as_of_ist);
  return (
    <section id={`m${module.id}`} tabIndex={-1} aria-labelledby={`t${module.id}`}
      className={`mod m-${module.key} ${active ? "active lit" : ""}`}>
      <header className="mod-head">
        <h2 id={`t${module.id}`} title={module.title}><kbd title="Keyboard shortcut">{module.id % 10}</kbd>{label}</h2>
        {/* live is the normal case, so only other modes spell out their name */}
        <span className={`stamp pill ${meta.mode}`} title={[`${MODE_LABEL[meta.mode]}, as of ${time}`, `Source: ${meta.source}`, meta.note].filter(Boolean).join(". ")}>
          <span className={meta.mode === "live" ? "sr-only" : undefined}>{MODE_LABEL[meta.mode]}</span>
          <span>
            {meta.mode === "live" ? <span className="sr-only">, as of </span> : ", as of "}
            <span className="n">{time}</span>
          </span>
        </span>
        <details className="menu end">
          <summary className="btn quiet" aria-label={`${label}: export or collapse`}>⋯</summary>
          <div>
            {!isOffline() && (
              <>
                <a href={`${API_BASE}/api/export/${module.id}.csv`} download>Export CSV</a>
                <a href={`${API_BASE}/api/export/${module.id}.json`} download>Export JSON</a>
              </>
            )}
            <button type="button" className="link" aria-expanded={!closed} onClick={() => setClosed(!closed)}>
              {closed ? "Expand" : "Collapse"}
            </button>
          </div>
        </details>
      </header>
      {closed ? (
        <button type="button" className="link small faint text-left" onClick={() => setClosed(false)}>Collapsed. Show it again</button>
      ) : (
        <>
          {meta.is_stale && <p className="stale">Stale: this data is older than expected.</p>}
          {(meta.partial ?? []).length > 0 && <p className="flag">{meta.partial!.join(". ")}</p>}
          <Boundary>{children}</Boundary>
        </>
      )}
    </section>
  );
}

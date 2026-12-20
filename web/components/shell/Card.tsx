import { Component, type ReactNode } from "react";
import { API_BASE, isOffline } from "@/lib/api";
import { asOf } from "@/lib/format";
import { useStored } from "@/lib/storage";
import type { AnyModule, Meta } from "@/lib/types";
import { ModeBadge } from "./bits";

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

/** Frame shared by all modules: title, data time, data mode, export and collapse. */
export function Card({ module, meta = module.meta, active, children }: {
  module: AnyModule; meta?: Meta; active: boolean; children: ReactNode;
}) {
  const [closed, setClosed] = useStored(`closed:${module.key}`, false);
  return (
    <section id={`m${module.id}`} tabIndex={-1} aria-labelledby={`t${module.id}`}
      className={`mod m-${module.key} ${active ? "active lit" : ""}`}>
      <header className="mod-head">
        <h2 id={`t${module.id}`}><kbd title="Keyboard shortcut">{module.id % 10}</kbd>{module.title}</h2>
        <ModeBadge mode={meta.mode} />
        <span className="small faint" title={[`Source: ${meta.source}`, meta.note].filter(Boolean).join(". ")}>
          as of <span className="n">{asOf(meta.as_of_ist)}</span>
        </span>
        <div className="end">
          {isOffline() ? null : (
            <details className="menu">
              <summary className="btn tiny">Export</summary>
              <div>
                <a href={`${API_BASE}/api/export/${module.id}.csv`} download>CSV</a>
                <a href={`${API_BASE}/api/export/${module.id}.json`} download>JSON</a>
              </div>
            </details>
          )}
          <button type="button" className="btn tiny" aria-expanded={!closed} onClick={() => setClosed(!closed)}>
            {closed ? "Expand" : "Collapse"}
          </button>
        </div>
      </header>
      {!closed && (
        <>
          {meta.is_stale && <p className="stale">Stale: this data is older than expected.</p>}
          {(meta.partial ?? []).length > 0 && <p className="flag">{meta.partial!.join(". ")}</p>}
          <Boundary>{children}</Boundary>
        </>
      )}
    </section>
  );
}

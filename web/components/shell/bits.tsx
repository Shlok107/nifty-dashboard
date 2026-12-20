import { useEffect, useRef, type ReactNode } from "react";
import { num, signed } from "@/lib/format";
import type { Mode, Range } from "@/lib/types";

export const MODE_LABEL: Record<Mode, string> = { live: "Live Feed", cached: "Cached", seeded: "Simulated/Seeded" };

export function ModeBadge({ mode }: { mode: Mode }) {
  return <span className={`pill ${mode}`}>{MODE_LABEL[mode]}</span>;
}

/** Signed change with a ▲/▼ glyph, so direction never depends on colour alone. */
export function Delta({ v, digits = 2, suffix = "%" }: { v: number | null | undefined; digits?: number; suffix?: string }) {
  if (v == null) return <span className="n faint">–</span>;
  const flat = Number(v.toFixed(digits)) === 0;
  return (
    <span className={`n ${flat ? "dim" : v > 0 ? "up" : "down"}`}>
      {flat ? "" : v > 0 ? "▲ " : "▼ "}
      {signed(v, digits, suffix)}
    </span>
  );
}

export function Spark({ data, label }: { data: number[] | undefined; label: string }) {
  if (!data || data.length < 2) return null;
  const lo = Math.min(...data);
  const span = Math.max(...data) - lo || 1;
  const pts = data.map((v, i) => [2 + (i / (data.length - 1)) * 76, 18 - ((v - lo) / span) * 16]);
  const [x, y] = pts[pts.length - 1];
  return (
    <svg width="84" height="20" role="img" aria-label={`${label}: last ${data.length} values, ${num(data[0])} to ${num(data[data.length - 1])}`}>
      <polyline points={pts.map((p) => p.join(",")).join(" ")} fill="none" stroke="var(--ink-3)" strokeWidth="1.5" strokeLinejoin="round" />
      <circle cx={x} cy={y} r="2.5" fill="var(--ink)" />
    </svg>
  );
}

export function Tile({ k, children, sub }: { k: string; children: ReactNode; sub?: ReactNode }) {
  return (
    <div className="tile">
      <span className="k">{k}</span>
      <span className="v">{children}</span>
      {sub && <div className="small dim">{sub}</div>}
    </div>
  );
}

export function RangeBar({ label, range }: { label: string; range: Range }) {
  return (
    <div className="small">
      <span className="dim">{label}</span>
      <div className="track" role="img" aria-label={`${Math.round(range.position * 100)}% of the way from low to high`}>
        <i style={{ left: `${range.position * 100}%` }} />
      </div>
      <div className="flex justify-between">
        <span className="n">{num(range.low)}</span>
        <span className="n">{num(range.high)}</span>
      </div>
    </div>
  );
}

export function TabRow<T extends string>({ tabs, value, onChange, label }: {
  tabs: readonly T[]; value: T; onChange: (t: T) => void; label: string;
}) {
  return (
    <div className="row" role="group" aria-label={label}>
      {tabs.map((t) => (
        <button key={t} type="button" className="btn tiny" aria-pressed={t === value} onClick={() => onChange(t)}>
          {t}
        </button>
      ))}
    </div>
  );
}

/** Side panel on the native dialog, which brings the focus trap and Esc. */
export function Drawer({ open, onClose, title, children }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} className="drawer" aria-label={title} onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()}>
      <div className="mod-head">
        <h2>{title}</h2>
        <div className="end"><button type="button" className="btn tiny" onClick={onClose}>Close</button></div>
      </div>
      {open && children}
    </dialog>
  );
}

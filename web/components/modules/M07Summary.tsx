import { num, signed } from "@/lib/format";
import type { ModuleOf } from "@/lib/types";

export function M07Summary({ module }: { module: ModuleOf<"summary"> }) {
  const d = module.data;
  const max = Math.max(5, ...d.components.map((c) => Math.abs(c.contribution)));
  return (
    <>
      <p className="flex flex-wrap items-baseline gap-x-4">
        <strong style={{ fontSize: "1.75rem", lineHeight: 1.1, fontStretch: "80%" }}>{d.regime}</strong>
        <span title="Weighted sum of the parts below, from −100 to +100">
          Bias <strong className="n" style={{ fontSize: "1.5rem" }}>{signed(d.bias, 0)}</strong>
        </span>
      </p>
      {d.synthesis.map((s) => <p key={s} className="mt-2" style={{ maxWidth: "65ch" }}>{s}</p>)}
      <h3>What to watch</h3>
      <ul className="news">
        {d.watchpoints.map((w) => <li key={w.title}><strong>{w.title}</strong><br /><span className="small dim">{w.detail}</span></li>)}
      </ul>
      <h3>What makes up the bias</h3>
      <div className="grid gap-1">
        {d.components.map((c) => (
          <div key={c.key} className="grid items-center gap-2 small" style={{ gridTemplateColumns: "5.2rem 1fr 3rem" }}
            title={`${c.detail}. Weight ${num(c.weight * 100, 0)}%, score ${signed(c.score)}`}>
            <span className="dim">{c.key[0].toUpperCase() + c.key.slice(1)}</span>
            <div className="relative" style={{ height: 10 }}>
              <div className="absolute" style={{ left: "50%", top: -2, bottom: -2, width: 1, background: "var(--ink-3)" }} />
              <div className="absolute h-full" style={{
                width: `${(Math.abs(c.contribution) / max) * 50}%`, background: c.contribution >= 0 ? "var(--up)" : "var(--down)",
                ...(c.contribution >= 0 ? { left: "50%", borderRadius: "0 3px 3px 0" } : { right: "50%", borderRadius: "3px 0 0 3px" }),
              }} />
            </div>
            <span className="n text-right">{signed(c.contribution, 0)}</span>
          </div>
        ))}
      </div>
      <p className="small faint mt-auto pt-3">{d.disclaimer}</p>
    </>
  );
}

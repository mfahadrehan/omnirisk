import type { ReactNode } from "react";
import { useMounted } from "./useMounted";

export function Section({ title, note, children, id }: { title: string; note?: string; children: ReactNode; id?: string }) {
  return (
    <section className="card" id={id}>
      <h2>{title}</h2>
      {note && <p className="muted small">{note}</p>}
      {children}
    </section>
  );
}

export type BadgeKind = "ok" | "warn" | "bad" | "info" | "neutral";
export function Badge({ kind = "neutral", children }: { kind?: BadgeKind; children: ReactNode }) {
  return <span className={`badge badge-${kind}`}>{children}</span>;
}

export function Bar({ value, max = 1 }: { value: number; max?: number }) {
  const mounted = useMounted();
  const w = Math.max(0, Math.min(100, (value / max) * 100));
  return <div className="bar"><div className="bar-fill" style={{ width: `${mounted ? w : 0}%` }} /></div>;
}

export function KV({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="kv">
      {rows.map(([k, v]) => (
        <div key={k}><dt>{k}</dt><dd>{v}</dd></div>
      ))}
    </dl>
  );
}

export function StageFailed({ stage, info }: { stage: string; info: any }) {
  const status = info?.status ?? "failed";
  return (
    <div className="state state-error">
      <strong>This stage {status === "skipped" ? "was skipped" : "failed"}.</strong>
      {info?.error && <div>{info.error.code}: {info.error.message} (after {info.attempts} attempt(s))</div>}
      {info?.note && <div>{info.note}</div>}
      <div className="hint">No result was invented. The case is escalated for human review.</div>
    </div>
  );
}

import type { CSSProperties, ReactNode } from "react";
import { Bar } from "./ui";
import { useCountUp } from "./useCountUp";
import { useMounted } from "./useMounted";

export function Skeleton({ h = 16, w = "100%" }: { h?: number; w?: string }) {
  return <div className="skeleton" style={{ height: h, width: w }} aria-hidden="true" />;
}

export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="card" role="status" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} style={{ marginBottom: 12 }}><Skeleton h={18} w={i % 2 ? "80%" : "100%"} /></div>
      ))}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      <strong>{title}</strong>
      {children && <p className="muted">{children}</p>}
      {action}
    </div>
  );
}

// Half-circle gauge for the risk score (0 to 100, higher is riskier). The arc colour follows the position on the
// scale (green to red) like a ruler. It is NOT a risk band: no threshold decides "low" or "high" here.
export function ScoreGauge({ value }: { value: number }) {
  const mounted = useMounted();
  const v = Math.max(0, Math.min(100, value));
  const d = "M10 95 A80 80 0 0 1 170 95";
  return (
    <svg className="gauge" viewBox="0 0 180 112" role="img" aria-label={`Risk score ${Math.round(v)} out of 100`}>
      <defs>
        <linearGradient id="risk-scale" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#22c55e" />
          <stop offset="0.5" stopColor="#f59e0b" />
          <stop offset="1" stopColor="#ef4444" />
        </linearGradient>
      </defs>
      <path d={d} pathLength={100} className="gauge-track" fill="none" />
      <path d={d} pathLength={100} className="gauge-fill" fill="none" stroke="url(#risk-scale)" strokeDasharray={100} strokeDashoffset={mounted ? 100 - v : 100} />
      <text x="90" y="86" textAnchor="middle" className="gauge-num">{Math.round(v)}</text>
      <text x="90" y="106" textAnchor="middle" className="gauge-sub">of 100</text>
    </svg>
  );
}

export function StatCard({ label, value, hint, index = 0, kind }: { label: string; value: ReactNode; hint?: string; index?: number; kind?: "bad" | "ok" | "warn" }) {
  const isNum = typeof value === "number";
  const counted = useCountUp(isNum ? value : 0);
  return (
    <div className={`stat ${kind ? `stat-${kind}` : ""}`} style={{ "--i": index } as CSSProperties}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{isNum ? counted : value}</div>
      {hint && <div className="muted small">{hint}</div>}
    </div>
  );
}

// Columns drawn with plain HTML so every number stays readable.
export function ColumnChart({ data, label }: { data: { label: string; value: number }[]; label: string }) {
  const mounted = useMounted();
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <div className="chart" role="img" aria-label={label}>
      {data.map((d) => (
        <div className="chart-col" key={d.label} title={`${d.label}: ${d.value}`}>
          <div className="chart-num">{d.value > 0 ? d.value : ""}</div>
          <div className="chart-bar" style={{ height: `${mounted ? (d.value / max) * 100 : 0}%` }} />
          <div className="chart-lab">{d.label}</div>
        </div>
      ))}
    </div>
  );
}

export function HBars({ rows, total }: { rows: { label: string; value: number }[]; total: number }) {
  return (
    <div>
      {rows.map((r) => (
        <div className="hbar" key={r.label}>
          <div className="hbar-top"><span>{r.label}</span><strong>{r.value}</strong></div>
          <Bar value={r.value} max={Math.max(1, total)} />
        </div>
      ))}
    </div>
  );
}

export type DonutKind = "ok" | "warn" | "bad" | "neutral";

// Ring chart of real counts. Percentages in the legend are computed from those counts, nothing is estimated.
export function DonutChart({ segments, label, unit = "cases" }: { segments: { label: string; value: number; kind: DonutKind }[]; label: string; unit?: string }) {
  const total = segments.reduce((sum, x) => sum + x.value, 0);
  let acc = 0;
  return (
    <div className="donut-wrap">
      <svg className="donut" viewBox="0 0 42 42" role="img" aria-label={`${label}: ${segments.map((x) => `${x.label} ${x.value}`).join(", ")}`}>
        <circle className="donut-track" cx="21" cy="21" r="15.915" fill="none" />
        {total > 0 && segments.map((x) => {
          if (x.value <= 0) return null;
          const pct = (x.value / total) * 100;
          const el = <circle key={x.label} className={`donut-seg donut-${x.kind}`} cx="21" cy="21" r="15.915" fill="none" strokeDasharray={`${pct} ${100 - pct}`} strokeDashoffset={25 - acc} />;
          acc += pct;
          return el;
        })}
        <text x="21" y="22.2" textAnchor="middle" className="donut-num">{total}</text>
        <text x="21" y="27.4" textAnchor="middle" className="donut-sub">{unit}</text>
      </svg>
      <ul className="legend">
        {segments.map((x) => (
          <li key={x.label}>
            <span className={`dot dot-${x.kind}`} aria-hidden="true" />
            <span className="legend-label">{x.label}</span>
            <strong>{x.value}</strong>
            <span className="muted small">{total > 0 ? Math.round((x.value / total) * 100) : 0}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// Line chart with a soft filled area (the "over time" chart). Real counts only; y axis starts at 0.
export function AreaChart({ data, label }: { data: { label: string; value: number }[]; label: string }) {
  const mounted = useMounted();
  const W = 600, H = 190, L = 30, R = 8, T = 12, B = 26;
  const max = Math.max(1, ...data.map((d) => d.value));
  const x = (i: number) => L + (data.length <= 1 ? 0 : (i / (data.length - 1)) * (W - L - R));
  const y = (v: number) => T + (1 - v / max) * (H - T - B);
  const pts = data.map((d, i) => `${x(i).toFixed(1)},${y(d.value).toFixed(1)}`);
  const line = pts.length ? `M${pts.join(" L")}` : "";
  const area = pts.length ? `${line} L${x(data.length - 1).toFixed(1)},${H - B} L${x(0).toFixed(1)},${H - B} Z` : "";
  const ticks = [0, max / 2, max];
  const shown = new Set([0, Math.floor((data.length - 1) / 2), data.length - 1]);
  return (
    <svg className="area-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} preserveAspectRatio="none">
      <defs>
        <linearGradient id="area-grad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" style={{ stopColor: "var(--accent)", stopOpacity: 0.35 }} />
          <stop offset="1" style={{ stopColor: "var(--accent)", stopOpacity: 0.02 }} />
        </linearGradient>
      </defs>
      {ticks.map((t, i) => (
        <g key={i}>
          <line className="area-grid" x1={L} x2={W - R} y1={y(t)} y2={y(t)} />
          <text className="area-lab" x={L - 6} y={y(t) + 4} textAnchor="end">{Number.isInteger(t) ? t : t.toFixed(1)}</text>
        </g>
      ))}
      {data.length > 0 && <path className="area-fill" d={area} style={{ opacity: mounted ? 1 : 0 }} />}
      {data.length > 0 && <path className="area-line" d={line} pathLength={1} strokeDasharray={1} strokeDashoffset={mounted ? 0 : 1} />}
      {data.map((d, i) => (
        <g key={d.label}>
          <circle className="area-dot" cx={x(i)} cy={y(d.value)} r={3}><title>{`${d.label}: ${d.value}`}</title></circle>
          {shown.has(i) && <text className="area-lab" x={x(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === data.length - 1 ? "end" : "middle"}>{d.label}</text>}
        </g>
      ))}
    </svg>
  );
}

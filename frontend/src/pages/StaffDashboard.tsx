import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type AdminStats } from "../api";
import { ErrorBox } from "../components/StateBox";
import { Badge } from "../components/ui";
import { AreaChart, DonutChart, EmptyState, HBars, SkeletonRows, StatCard } from "../components/viz";
import { fmtPKR, STATUS_KIND, STATUS_LABEL } from "../format";

const vehicle = (r: any) => [r.vehicle.make, r.vehicle.model, r.vehicle.year].filter(Boolean).join(" ");

// Used by ADMIN and UNDERWRITER. Every number comes from the database.
export default function StaffDashboard() {
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [rows, setRows] = useState<any[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    setError(null);
    setStats(null);
    setRows(null);
    Promise.all([api.stats(), api.listApplications()])
      .then(([s, l]) => {
        setStats(s);
        setRows(l.applications);
      })
      .catch(setError);
  }, []);
  useEffect(load, [load]);

  if (error != null) return <ErrorBox error={error} onRetry={load} />;
  if (!stats || !rows) return <SkeletonRows rows={6} />;

  const c = stats.counts;
  const recent = rows.slice(0, 7);
  const decidedCases = c.approved + c.rejected;
  const scored = rows.filter((r) => typeof r.assessment?.riskScore === "number");
  const avgRisk = scored.length ? Math.round(scored.reduce((sum, r) => sum + r.assessment.riskScore, 0) / scored.length) : null;
  const decided = stats.reviews.confirmed + stats.reviews.overridden + stats.reviews.decided;
  const assessed = stats.byRecommendation.APPROVE + stats.byRecommendation.REVIEW + stats.byRecommendation.REJECT + stats.byRecommendation.none;

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Executive dashboard</h1>
          <p className="muted">Live counts from the database. Updated {new Date(stats.generatedAt).toLocaleTimeString()}.</p>
        </div>
        <button type="button" className="secondary" onClick={load}>Refresh</button>
      </div>

      <div className="stats stagger">
        <StatCard index={0} label="Total applications" value={c.total} hint={`${c.pendingReview} waiting for review`} />
        <StatCard index={1} label="Approval rate" value={decidedCases > 0 ? `${Math.round((c.approved / decidedCases) * 100)}%` : "n/a"} kind="ok" hint={`${c.approved} approved of ${decidedCases} decided`} />
        <StatCard index={2} label="Avg. risk score" value={avgRisk ?? "n/a"} hint={`over ${scored.length} assessed application(s)`} />
        <StatCard index={3} label="Flagged cases" value={c.urgentPending} kind="bad" hint="urgent: failed stage, low confidence or REVIEW" />
      </div>

      <div className="exec-grid">
        <div className="exec-main">
          <section className="card">
            <h2>Applications over time</h2>
            <p className="muted small">Created per day, last 14 days (UTC dates).</p>
            <AreaChart label="Applications created per day" data={stats.perDay.map((d) => ({ label: d.date.slice(5), value: d.count }))} />
          </section>

          <section className="card">
            <h2>Application queue</h2>
            <p className="muted small">Most recent applications. <Link to="/applications">See all</Link></p>
            {recent.length === 0 ? <EmptyState title="No applications yet" /> : (
              <div className="table-wrap"><table>
                <thead><tr><th>Applicant</th><th className="hide-sm">Vehicle</th><th className="r">Risk score</th><th>Status</th><th></th></tr></thead>
                <tbody>
                  {recent.map((r) => (
                    <tr key={r.id}>
                      <td>{r.applicant?.name}<div className="muted small">{fmtPKR(r.loanAmount)}</div></td>
                      <td className="hide-sm">{vehicle(r)}</td>
                      <td className="r">{typeof r.assessment?.riskScore === "number" ? <span className="score-pill">{Math.round(r.assessment.riskScore)}<small>/100</small></span> : <span className="muted">-</span>}</td>
                      <td><Badge kind={STATUS_KIND[r.status] ?? "neutral"}>{STATUS_LABEL[r.status] ?? r.status}</Badge></td>
                      <td className="r"><Link to={`/applications/${r.id}`}>{r.status === "PENDING_REVIEW" ? "Review" : "View"}</Link></td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            )}
          </section>
        </div>

        <aside className="exec-side">
          <section className="card">
            <h2>Risk distribution</h2>
            <p className="muted small">What the system recommended, before the human check.</p>
            {assessed === 0 ? <EmptyState title="No assessments yet" /> : (
              <DonutChart label="System recommendations" unit="assessed" segments={[
                { label: "APPROVE", value: stats.byRecommendation.APPROVE, kind: "ok" },
                { label: "REVIEW", value: stats.byRecommendation.REVIEW, kind: "warn" },
                { label: "REJECT", value: stats.byRecommendation.REJECT, kind: "bad" },
                ...(stats.byRecommendation.none > 0 ? [{ label: "none (decision failed)", value: stats.byRecommendation.none, kind: "neutral" as const }] : []),
              ]} />
            )}
          </section>
          <section className="card">
            <h2>Human decisions</h2>
            {decided === 0 ? <p className="muted small">No human decisions yet.</p> : (
              <HBars total={decided} rows={[
                { label: "Confirmed the system", value: stats.reviews.confirmed },
                { label: "Overrode the system", value: stats.reviews.overridden },
                { label: "Decided a REVIEW case", value: stats.reviews.decided },
              ]} />
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}

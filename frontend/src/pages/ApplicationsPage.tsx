import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { ErrorBox } from "../components/StateBox";
import { Badge } from "../components/ui";
import { EmptyState, SkeletonRows } from "../components/viz";
import { fmtPKR, REC_KIND, STATUS_KIND, STATUS_LABEL } from "../format";

const FILTERS: [string, string | undefined][] = [
  ["All", undefined],
  ["Waiting for review", "PENDING_REVIEW"],
  ["Approved", "APPROVED"],
  ["Rejected", "REJECTED"],
];

// Staff page: every application, newest first, filtered by status and by the top-bar search (?q=).
// All values come from the same list endpoint the queue uses.
export default function ApplicationsPage() {
  const [params, setParams] = useSearchParams();
  const q = (params.get("q") ?? "").trim().toLowerCase();
  const [status, setStatus] = useState<string | undefined>(undefined);
  const [rows, setRows] = useState<any[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    setError(null);
    setRows(null);
    api.listApplications(status).then((r) => setRows(r.applications)).catch(setError);
  }, [status]);
  useEffect(load, [load]);

  const shown = rows?.filter((r) => !q || [r.id, r.applicant?.name, r.vehicle?.make, r.vehicle?.model, r.vehicle?.year].filter(Boolean).join(" ").toLowerCase().includes(q));

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Applications</h1>
          <p className="muted">All loan applications, newest first.{rows ? ` ${shown?.length ?? 0} shown.` : ""}</p>
        </div>
        <button type="button" className="secondary" onClick={load}>Refresh</button>
      </div>
      {q && <p className="small"><Badge kind="info">Search: {params.get("q")}</Badge> <button type="button" className="secondary" onClick={() => setParams({})}>Clear search</button></p>}
      <div className="actions" role="group" aria-label="Filter by status">
        {FILTERS.map(([label, value]) => (
          <button key={label} type="button" className={status === value ? "" : "secondary"} aria-pressed={status === value} onClick={() => setStatus(value)}>{label}</button>
        ))}
      </div>
      {error != null ? <ErrorBox error={error} onRetry={load} /> : !shown ? <SkeletonRows rows={5} /> : shown.length === 0 ? (
        <EmptyState title={q ? "No applications match your search." : "No applications here."} />
      ) : (
        <div className="table-wrap panel"><table>
          <thead><tr><th>Created</th><th>Applicant</th><th>Car</th><th className="r">Loan</th><th>Recommendation</th><th className="r">Risk score</th><th>Status</th><th></th></tr></thead>
          <tbody>
            {shown.map((r) => {
              const a = r.assessment;
              return (
                <tr key={r.id}>
                  <td>{new Date(r.createdAt).toLocaleString()}</td>
                  <td>{r.applicant?.name ?? ""}</td>
                  <td>{[r.vehicle.make, r.vehicle.model, r.vehicle.year].filter(Boolean).join(" ")}</td>
                  <td className="r">{fmtPKR(r.loanAmount)}</td>
                  <td>{a?.recommendation ? <Badge kind={REC_KIND[a.recommendation]}>{a.recommendation}</Badge> : <span className="muted">{a ? "none" : "not assessed"}</span>}</td>
                  <td className="r">{a && typeof a.riskScore === "number" ? <span className="score-pill">{Math.round(a.riskScore)}<small>/100</small></span> : <span className="muted">-</span>}</td>
                  <td><Badge kind={STATUS_KIND[r.status] ?? "neutral"}>{STATUS_LABEL[r.status] ?? r.status}</Badge></td>
                  <td><Link to={`/applications/${r.id}`}>{r.status === "PENDING_REVIEW" ? "Review" : "Open"}</Link></td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
      )}
    </div>
  );
}

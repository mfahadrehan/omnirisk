import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth/AuthContext";
import { ErrorBox } from "../components/StateBox";
import { Badge } from "../components/ui";
import { EmptyState, SkeletonRows, StatCard } from "../components/viz";
import { fmtPKR, STATUS_KIND, STATUS_LABEL } from "../format";

export default function UserDashboard() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const q = (params.get("q") ?? "").trim().toLowerCase();
  const [rows, setRows] = useState<any[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    setError(null);
    setRows(null);
    api.listApplications().then((r) => setRows(r.applications)).catch(setError);
  }, []);
  useEffect(load, [load]);

  const count = (s: string) => (rows ?? []).filter((r) => r.status === s).length;

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>My applications</h1>
          <p className="muted">Welcome, {user?.name}. Every decision is confirmed by a human reviewer.</p>
        </div>
        <Link className="btn" to="/applications/new">New application</Link>
      </div>

      {error != null ? <ErrorBox error={error} onRetry={load} /> : !rows ? <SkeletonRows rows={4} /> : (
        <>
          <div className="stats stagger">
            <StatCard index={0} label="Total" value={rows.length} />
            <StatCard index={1} label="Waiting for review" value={count("PENDING_REVIEW")} kind="warn" />
            <StatCard index={2} label="Approved" value={count("APPROVED")} kind="ok" />
            <StatCard index={3} label="Rejected" value={count("REJECTED")} kind="bad" />
          </div>

          {q && <p className="small"><Badge kind="info">Search: {params.get("q")}</Badge> <button type="button" className="secondary" onClick={() => setParams({})}>Clear search</button></p>}

          {rows.length === 0 ? (
            <EmptyState title="No applications yet" action={<Link className="btn" to="/applications/new">Start your first application</Link>}>
              Submit a loan application and follow its result here.
            </EmptyState>
          ) : (
            <div className="table-wrap panel"><table>
              <thead><tr><th>Created</th><th>Car</th><th className="r">Loan</th><th>Status</th><th></th></tr></thead>
              <tbody>
                {rows.filter((r) => !q || [r.id, r.vehicle?.make, r.vehicle?.model, r.vehicle?.year, STATUS_LABEL[r.status]].filter(Boolean).join(" ").toLowerCase().includes(q)).map((r) => (
                  <tr key={r.id}>
                    <td>{new Date(r.createdAt).toLocaleString()}</td>
                    <td>{[r.vehicle.make, r.vehicle.model, r.vehicle.year].filter(Boolean).join(" ")}</td>
                    <td className="r">{fmtPKR(r.loanAmount)}</td>
                    <td><Badge kind={STATUS_KIND[r.status] ?? "neutral"}>{STATUS_LABEL[r.status] ?? r.status}</Badge></td>
                    <td><Link to={`/applications/${r.id}`}>Open</Link></td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
        </>
      )}
    </div>
  );
}

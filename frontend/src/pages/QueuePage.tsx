import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { ErrorBox, Loading } from "../components/StateBox";
import { Badge, type BadgeKind } from "../components/ui";
import { fmtPKR, num, STATUS_LABEL } from "../format";

const REC_KIND: Record<string, BadgeKind> = { APPROVE: "ok", REVIEW: "warn", REJECT: "bad" };

export default function QueuePage() {
  const [tab, setTab] = useState<"waiting" | "all">("waiting");
  const [rows, setRows] = useState<any[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    setError(null);
    setRows(null);
    api.listApplications(tab === "waiting" ? "PENDING_REVIEW" : undefined)
      .then((r) => setRows(r.applications))
      .catch(setError);
  }, [tab]);
  useEffect(load, [load]);

  // Urgent cases first (a failed stage, low confidence, a REVIEW recommendation), then the routine checks; newest first within each.
  const sorted = rows ? [...rows].sort((x, y) => Number(!!y.assessment?.urgent) - Number(!!x.assessment?.urgent)) : null;

  return (
    <div>
      <h1>Reviewer queue</h1>
      <p className="muted">Every decision is checked by a human before it is final. Urgent cases are listed first.</p>
      <div className="actions">
        <button type="button" className={tab === "waiting" ? "" : "secondary"} onClick={() => setTab("waiting")}>Waiting for review</button>
        <button type="button" className={tab === "all" ? "" : "secondary"} onClick={() => setTab("all")}>All applications</button>
        <button type="button" className="secondary" onClick={load}>Refresh</button>
      </div>
      {error != null ? <ErrorBox error={error} onRetry={load} /> : !sorted ? <Loading /> : sorted.length === 0 ? (
        <div className="state">{tab === "waiting" ? "No cases are waiting for review." : "No applications yet."}</div>
      ) : (
        <table className="card-table">
          <thead><tr><th>Created</th><th>Car</th><th className="r">Loan</th><th>Recommendation</th><th className="r">Score</th><th>Why it is here</th><th>Status</th><th></th></tr></thead>
          <tbody>
            {sorted.map((r) => {
              const a = r.assessment;
              return (
                <tr key={r.id}>
                  <td>{new Date(r.createdAt).toLocaleString()}</td>
                  <td>{[r.vehicle.make, r.vehicle.model, r.vehicle.year].filter(Boolean).join(" ")}</td>
                  <td className="r">{fmtPKR(r.loanAmount)}</td>
                  <td>{a?.recommendation ? <Badge kind={REC_KIND[a.recommendation]}>{a.recommendation}</Badge> : <span className="muted">{a ? "none" : "not assessed"}</span>}</td>
                  <td className="r">{a && typeof a.riskScore === "number" ? Math.round(a.riskScore) : "-"}{a ? <span className="muted small"> (conf {num(a.confidence)})</span> : null}</td>
                  <td>{!a ? "" : a.urgent ? <Badge kind="bad">Urgent</Badge> : a.needsHumanReview ? <Badge>Routine check</Badge> : ""}</td>
                  <td>{STATUS_LABEL[r.status] ?? r.status}</td>
                  <td><Link to={`/applications/${r.id}`}>{r.status === "PENDING_REVIEW" ? "Review" : "Open"}</Link></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}

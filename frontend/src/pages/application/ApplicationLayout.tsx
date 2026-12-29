import { useCallback, useEffect, useState } from "react";
import { IconPrinter } from "../../components/Icons";
import { Link, NavLink, Outlet, useLocation, useParams } from "react-router-dom";
import { api } from "../../api";
import { useAuth } from "../../auth/AuthContext";
import { isStaff } from "../../auth/roles";
import { ErrorBox } from "../../components/StateBox";
import { SkeletonRows } from "../../components/viz";
import { fmtPKR, STATUS_LABEL } from "../../format";
import { derive, type AppCtx } from "./shared";

// Loads one application and shows the header and the result tabs. The tab pages read it through the outlet context.
export default function ApplicationLayout() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const location = useLocation();
  const staff = isStaff(user?.role);
  const [app, setApp] = useState<any>(null);
  const [error, setError] = useState<unknown>(null);
  const [running, setRunning] = useState(false);

  const load = useCallback(() => {
    setError(null);
    api.getApplication(id).then(setApp).catch(setError);
  }, [id]);
  useEffect(() => {
    setApp(null);
    load();
  }, [load]);

  async function runAssessment() {
    setRunning(true);
    setError(null);
    try {
      await api.assess(id);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setRunning(false);
    }
  }

  if (error && !app) return <ErrorBox error={error} onRetry={load} />;
  if (!app) return <SkeletonRows rows={5} />;

  const base = `/applications/${app.id}`;
  const vehicle = `${app.vehicle.make ?? ""} ${app.vehicle.model ?? ""} ${app.vehicle.year ?? ""}`.trim();
  const header = (
    <>
      <p className="small no-print"><Link to={staff ? "/queue" : "/dashboard"}>{staff ? "Back to the review queue" : "Back to my dashboard"}</Link></p>
      <div className="page-head">
        <h1>{vehicle || "Application"}</h1>
        {app.assessment && <button type="button" className="secondary no-print" onClick={() => window.print()}><IconPrinter />Export report</button>}
      </div>
      <p className="print-only small">OmniRisk assessment report | printed {new Date().toLocaleString()} | University prototype, not a lending decision</p>
      <p className="muted small">
        {staff && app.applicant && <>Applicant {app.applicant.name} ({app.applicant.email}) | </>}
        Application {app.id} | loan {fmtPKR(app.loanAmount)} | created {new Date(app.createdAt).toLocaleString()}
      </p>
    </>
  );

  if (!app.assessment) {
    return (
      <div>
        {header}
        <div className="state">
          <strong>No assessment yet.</strong> Status: {STATUS_LABEL[app.status] ?? app.status}.
          {error != null && <ErrorBox error={error} />}
          {!staff && <div><button type="button" onClick={runAssessment} disabled={running}>{running ? "Running..." : "Run assessment"}</button></div>}
        </div>
      </div>
    );
  }

  const tabs: [string, string][] = [
    ["Overview", base],
    ["Documents", `${base}/documents`],
    ["Damage", `${base}/damage`],
    ["Valuation", `${base}/valuation`],
    ["Decision", `${base}/decision`],
  ];
  const ctx: AppCtx = { app, view: derive(app), staff, reload: load };

  return (
    <div>
      {header}
      {error != null && <ErrorBox error={error} />}
      <nav className="tabs" aria-label="Result pages">
        {tabs.map(([label, to]) => <NavLink key={to} to={to} end={to === base}>{label}</NavLink>)}
      </nav>
      <div className="fade-in" key={location.pathname}>
        <Outlet context={ctx} />
      </div>
    </div>
  );
}

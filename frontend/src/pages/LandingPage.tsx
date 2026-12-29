import { useEffect } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { homeFor } from "../auth/roles";

const STEPS = [
  { t: "Documents", d: "Salary slips, bank statements and income letters are read with OCR and rules. Income, employer and name come back with a confidence for each field." },
  { t: "Car damage", d: "A YOLO11n model finds dents, scratches, cracks, broken glass, broken lamps and flat tyres in the car photos and grades each one minor, moderate or severe." },
  { t: "Market value", d: "Asking prices of comparable cars give a baseline. Estimated repair costs for the damage found are subtracted to give an adjusted value." },
  { t: "Default risk", d: "A Random Forest model estimates default probability from the loan and applicant details. SHAP shows which inputs pushed the estimate up or down." },
  { t: "Decision and human check", d: "The system combines everything into a risk score, a recommendation and written reasons. An underwriter then confirms or overrides it." },
];

const FEATURES = [
  { t: "Explained decisions", d: "Every result lists its reasons and the factors behind the default estimate. Nothing is a black-box verdict." },
  { t: "Confidence and warnings", d: "Each stage reports how well its input supports its output, and any warnings, such as illustrative repair costs." },
  { t: "Human final check", d: "Every application ends with an underwriter's decision. A recorded note is required whenever the person overrides the system." },
  { t: "Fails safe", d: "If a stage fails or times out, the other results are kept and the case goes to human review." },
  { t: "Three roles", d: "Applicants submit and follow their own cases, underwriters review, and admins oversee the whole queue and manage accounts." },
];

const LIMITS = [
  "This is a prototype built for a university project, not a production lending system.",
  "The default model was trained on a different market's approved vehicle loans. Its test ROC-AUC is about 0.62, so it is a weak signal and not an approve or reject gate.",
  "The damage detector was tested on one public photo set. On its test split, recall was about 0.61, so roughly four in ten annotated damage boxes were missed. Crack detection is the weakest.",
  "Document reading was checked on synthetic documents only. Real bank statements and slips are untested.",
  "Market prices are asking prices from one source on one scrape date, not sale prices. Repair costs are unverified estimates.",
  "Every decision gets a human final check.",
];

const STACK = ["React", "Vite", "TypeScript", "Node.js", "Express", "PostgreSQL", "Prisma", "Python", "FastAPI", "YOLO11n (Ultralytics)", "Tesseract OCR", "Random Forest", "SHAP"];

const DATA = [
  { s: "CarDD damage photos", u: "Trains and tests the damage detector", l: "Non-commercial research and education use only (Wang, Li and Wu, IEEE T-ITS, 2023)" },
  { s: "L&T Vehicle Loan Default (Kaggle)", u: "Trains the default-risk model", l: "Public dataset from another market. See its Kaggle page for terms." },
  { s: "PakWheels used-car listings", u: "Market price baseline (358 listings, scraped 2026-10-29)", l: "Third-party data. Not redistributed. Check the site's terms before reuse." },
  { s: "Synthetic documents", u: "Tests document extraction", l: "Generated for this project with invented data." },
  { s: "Ultralytics YOLO", u: "Detection framework", l: "AGPL-3.0" },
];

export default function LandingPage() {
  const { user } = useAuth();
  const { hash } = useLocation();

  // Links like /#how arrive from other public pages; scroll to the section once it exists.
  useEffect(() => {
    if (!hash) return;
    document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash]);

  if (user) return <Navigate to={homeFor(user.role)} replace />;

  return (
    <main>
      <div className="wrap hero reveal">
        <span className="pill">University prototype</span>
        <h1>AI-assisted underwriting for auto finance</h1>
        <p className="lead">
          OmniRisk reads the applicant's documents, inspects the car photos, checks the market price and estimates default risk.
          It then hands a clear, explained recommendation to a human underwriter.
        </p>
        <div className="hero-cta">
          <Link className="btn" to="/signup">Create an applicant account</Link>
          <Link className="btn secondary" to="/login">Log in</Link>
        </div>
      </div>

      <section className="wrap section" id="problem">
        <h2>The problem</h2>
        <p className="sub">
          Manual underwriting is a bottleneck. People review credit and documents by hand and technicians inspect the car in person,
          one step after another. That causes delayed approvals, human error and high operating cost.
        </p>
      </section>

      <section className="wrap section" id="how">
        <h2>How it works</h2>
        <p className="sub">Five steps run for every application.</p>
        <div className="cards">
          {STEPS.map((s, i) => (
            <div className="tile" key={s.t}>
              <span className="step-num">{i + 1}</span>
              <h3>{s.t}</h3>
              <p>{s.d}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="wrap section" id="features">
        <h2>Main features</h2>
        <div className="cards">
          {FEATURES.map((f) => (
            <div className="tile" key={f.t}>
              <h3>{f.t}</h3>
              <p>{f.d}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="wrap section" id="limits">
        <h2>Honest limits</h2>
        <p className="sub">What this prototype can and cannot claim.</p>
        <ul className="limits">
          {LIMITS.map((l) => <li key={l}>{l}</li>)}
        </ul>
      </section>

      <section className="wrap section" id="stack">
        <h2>Tech stack</h2>
        <div className="stack">{STACK.map((t) => <span key={t}>{t}</span>)}</div>
      </section>

      <section className="wrap section" id="data">
        <h2>Data sources and licences</h2>
        <div className="data-table">
          <table>
            <thead><tr><th>Source</th><th>Used for</th><th>Licence or terms</th></tr></thead>
            <tbody>
              {DATA.map((d) => <tr key={d.s}><td>{d.s}</td><td>{d.u}</td><td>{d.l}</td></tr>)}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError, type CreateApplicationBody, type DocumentType, type EmploymentType } from "../api";
import { ErrorBox } from "../components/StateBox";
import { Badge } from "../components/ui";
import { fmtPKR, STAGE_LABEL } from "../format";

// Mirrors the backend limits; the backend is the authority and re-checks everything.
const MAX_PHOTOS = 10;
const MAX_DOCS = 5;
const MAX_PHOTO_BYTES = 15 * 1024 * 1024;
const MAX_DOC_BYTES = 10 * 1024 * 1024;

const DOC_TYPES: { value: DocumentType; label: string }[] = [
  { value: "UNKNOWN", label: "Not sure (let the service detect it)" },
  { value: "SALARY_SLIP", label: "Salary slip" },
  { value: "BANK_STATEMENT", label: "Bank statement" },
  { value: "INCOME_LETTER", label: "Income letter" },
  { value: "LOAN_APPLICATION", label: "Loan application" },
];

interface DocRow { id: number; file: File | null; type: DocumentType }

const EMPTY = {
  loanAmount: "", make: "", model: "", year: "", mileageKm: "",
  age: "", employmentType: "" as "" | EmploymentType, creditScore: "",
  activeLoanCount: "", delinquentAccountCount: "", creditHistoryMonths: "",
};
type FormState = typeof EMPTY;

// Example values for testing the form. They are invented inputs, not data.
const EXAMPLE: FormState = {
  loanAmount: "3000000", make: "Honda", model: "Civic", year: "2018", mileageKm: "70000",
  age: "34", employmentType: "SALARIED", creditScore: "710",
  activeLoanCount: "1", delinquentAccountCount: "0", creditHistoryMonths: "48",
};

const isInt = (s: string) => /^\d+$/.test(s.trim());
const optInt = (s: string): number | null => (s.trim() === "" ? null : Number(s));

type StepState = "pending" | "running" | "done" | "failed";
const SUBMIT_LABELS = ["Create the application", "Upload the files", "Run the assessment"];
const WIZARD = ["Loan and car", "Car photos", "Documents", "Review and submit"];
const STAGE_ORDER = ["documents", "damage", "valuation", "defaultRisk", "decision"];

export default function NewApplicationPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [processing, setProcessing] = useState(false);
  const [f, setF] = useState<FormState>(EMPTY);
  const [photos, setPhotos] = useState<File[]>([]);
  const [docs, setDocs] = useState<DocRow[]>([]);
  const [nextDocId, setNextDocId] = useState(1);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [steps, setSteps] = useState<StepState[]>(["pending", "pending", "pending"]);
  const [submitError, setSubmitError] = useState<unknown>(null);
  const [createdId, setCreatedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [finished, setFinished] = useState<any>(null); // the saved application, once the assessment is done

  const set = (k: keyof FormState) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));

  const previews = useMemo(() => photos.map((p) => URL.createObjectURL(p)), [photos]);
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews]);

  const chosenDocs = docs.filter((d) => d.file);

  // One validator per wizard step; each returns its own errors.
  function checkDetails(): Record<string, string> {
    const e: Record<string, string> = {};
    const year = Number(f.year);
    if (!isInt(f.loanAmount) || Number(f.loanAmount) <= 0) e.loanAmount = "Enter the loan amount in whole rupees.";
    if (!f.make.trim()) e.make = "Required.";
    if (!f.model.trim()) e.model = "Required.";
    if (!isInt(f.year) || year < 1980 || year > new Date().getFullYear() + 1) e.year = "Enter a valid model year.";
    if (f.mileageKm.trim() !== "" && !isInt(f.mileageKm)) e.mileageKm = "Whole kilometres, or leave empty.";
    if (!isInt(f.age) || Number(f.age) < 18 || Number(f.age) > 100) e.age = "Age must be 18 to 100.";
    if (!f.employmentType) e.employmentType = "Required.";
    if (f.creditScore.trim() !== "" && (!isInt(f.creditScore) || Number(f.creditScore) > 900)) e.creditScore = "0 to 900, or leave empty if unknown.";
    for (const k of ["activeLoanCount", "delinquentAccountCount", "creditHistoryMonths"] as const) {
      if (f[k].trim() !== "" && !isInt(f[k])) e[k] = "Whole number, or leave empty if unknown.";
    }
    return e;
  }
  function checkPhotos(): Record<string, string> {
    const e: Record<string, string> = {};
    if (photos.length > MAX_PHOTOS) e.photos = `At most ${MAX_PHOTOS} photos.`;
    else if (photos.some((p) => !["image/jpeg", "image/png"].includes(p.type) || p.size > MAX_PHOTO_BYTES)) e.photos = "Photos must be JPEG or PNG, up to 15 MB each.";
    return e;
  }
  function checkDocs(): Record<string, string> {
    const e: Record<string, string> = {};
    if (chosenDocs.some((d) => !["application/pdf", "image/jpeg", "image/png"].includes(d.file!.type) || d.file!.size > MAX_DOC_BYTES)) e.docs = "Documents must be PDF, JPEG or PNG, up to 10 MB each.";
    return e;
  }
  function checkTotal(): Record<string, string> {
    return photos.length + chosenDocs.length === 0 ? { files: "Add at least one photo or document before submitting." } : {};
  }

  function next() {
    const e = step === 0 ? checkDetails() : step === 1 ? checkPhotos() : step === 2 ? checkDocs() : {};
    setErrors(e);
    if (Object.keys(e).length === 0) setStep((s) => Math.min(3, s + 1));
  }

  function body(): CreateApplicationBody {
    return {
      loanAmount: Number(f.loanAmount),
      vehicle: { make: f.make.trim(), model: f.model.trim(), year: Number(f.year), mileageKm: optInt(f.mileageKm) },
      applicantProfile: {
        age: Number(f.age),
        employmentType: f.employmentType as EmploymentType,
        creditScore: optInt(f.creditScore),
        activeLoanCount: optInt(f.activeLoanCount),
        delinquentAccountCount: optInt(f.delinquentAccountCount),
        creditHistoryMonths: optInt(f.creditHistoryMonths),
      },
    };
  }

  const mark = (i: number, s: StepState) => setSteps((p) => p.map((x, j) => (j === i ? s : x)));

  // Three backend calls. If one fails, "Try again" resumes at that step: the upload is all-or-nothing
  // on the server, so repeating it is safe, and the assessment can be re-run until a human reviews it.
  async function submit() {
    // Check every step again; jump back to the first one with a problem.
    const all = [checkDetails(), checkPhotos(), checkDocs(), checkTotal()];
    const bad = all.findIndex((e) => Object.keys(e).length > 0);
    if (bad >= 0) {
      setErrors(all[bad]!);
      setStep(bad);
      return;
    }
    setProcessing(true);
    setBusy(true);
    setSubmitError(null);
    let current = 0;
    try {
      let id = createdId;
      if (!id) {
        mark(0, "running");
        id = (await api.createApplication(body())).id;
        setCreatedId(id);
      }
      mark(0, "done");

      current = 1;
      if (steps[1] !== "done") {
        mark(1, "running");
        const form = new FormData();
        photos.forEach((p) => form.append("photos", p));
        chosenDocs.forEach((d) => {
          form.append("documents", d.file!);
          form.append("documentTypes", d.type);
        });
        await api.uploadFiles(id, form);
      }
      mark(1, "done");

      current = 2;
      mark(2, "running");
      await api.assess(id);
      mark(2, "done");
      // Read the saved run back so the screen can show each stage with its real status and time.
      try {
        setFinished(await api.getApplication(id));
      } catch {
        setFinished({ id });
      }
      setBusy(false);
    } catch (err) {
      mark(current, "failed");
      setSubmitError(err);
      setBusy(false);
    }
  }

  const err = (k: string) => (errors[k] ? <div className="field-error">{errors[k]}</div> : null);

  // ------------------------------------------------------------ processing screen
  if (processing) {
    const meta = finished?.assessment?.pipelineMeta;
    const stages: Record<string, any> = meta?.stages ?? {};
    const failedBeforeCreate = steps[0] === "failed";
    return (
      <div>
        <h1>{finished ? "Assessment finished" : "Processing your application"}</h1>
        <ol className="steps">
          {SUBMIT_LABELS.map((label, i) => (
            <li key={label} className={`step-${steps[i]}`}>
              {label}: {steps[i] === "pending" ? "waiting" : steps[i] === "running" ? (i === 2 ? "running, this can take several seconds" : "running") : steps[i]}
            </li>
          ))}
        </ol>

        {finished && (
          <section className="card">
            <h2>Pipeline stages</h2>
            <p className="muted small">
              Shown after the run finished: each stage with its real status and time from the saved result
              {meta?.totalMs != null ? ` (total ${meta.totalMs} ms)` : ""}. The backend answers once, so stages are not streamed live.
            </p>
            {Object.keys(stages).length === 0 ? <p className="muted">Stage details are not available.</p> : (
              <ul className="stage-list">
                {STAGE_ORDER.filter((k) => stages[k]).map((k, i) => (
                  <li key={k} className="stage-row" style={{ "--i": i } as CSSProperties}>
                    <span className="stage-name">{STAGE_LABEL[k] ?? k}</span>
                    <Badge kind={stages[k].status === "ok" ? "ok" : "bad"}>{stages[k].status}</Badge>
                    <span className="muted small">{stages[k].ms != null ? `${stages[k].ms} ms` : ""}</span>
                  </li>
                ))}
              </ul>
            )}
            <p>Next: a human reviewer confirms the decision. You can follow its status on your dashboard.</p>
            <div className="actions">
              <button type="button" onClick={() => navigate(`/applications/${finished.id}`)}>See the result</button>
              <Link className="btn secondary" to="/dashboard">Go to my dashboard</Link>
            </div>
          </section>
        )}

        {submitError != null && (
          <>
            <ErrorBox
              error={submitError}
              onRetry={submitError instanceof ApiError && submitError.kind === "http" && submitError.status && submitError.status < 500 && failedBeforeCreate ? undefined : submit}
            />
            {failedBeforeCreate && <div className="actions"><button type="button" className="secondary" onClick={() => { setProcessing(false); setSteps(["pending", "pending", "pending"]); setSubmitError(null); setStep(0); }}>Edit the details</button></div>}
          </>
        )}
        {createdId && steps[2] === "failed" && (
          <p className="muted small">The application was saved (id {createdId}). You can open it from your dashboard even if the assessment keeps failing.</p>
        )}
      </div>
    );
  }

  // ------------------------------------------------------------ wizard
  return (
    <div>
      <h1>New application</h1>
      <p className="muted">Enter the loan and car details, add photos and documents, and run one assessment. A reviewer then confirms every decision.</p>

      <ol className="wizard" aria-label="Progress">
        {WIZARD.map((label, i) => (
          <li key={label} className={i === step ? "current" : i < step ? "done" : ""} aria-current={i === step ? "step" : undefined}>
            <span className="wizard-num">{i < step ? "✓" : i + 1}</span> {label}
          </li>
        ))}
      </ol>

      {step === 0 && (
        <>
          <div className="actions">
            <button type="button" className="secondary" onClick={() => setF(EXAMPLE)}>Fill example values</button>
          </div>
          <fieldset>
            <legend>Loan and car</legend>
            <div className="grid">
              <label>Loan amount (PKR)<input value={f.loanAmount} onChange={set("loanAmount")} inputMode="numeric" />{err("loanAmount")}</label>
              <label>Make<input value={f.make} onChange={set("make")} />{err("make")}</label>
              <label>Model<input value={f.model} onChange={set("model")} />{err("model")}</label>
              <label>Model year<input value={f.year} onChange={set("year")} inputMode="numeric" />{err("year")}</label>
              <label>Mileage (km, optional)<input value={f.mileageKm} onChange={set("mileageKm")} inputMode="numeric" />{err("mileageKm")}</label>
            </div>
          </fieldset>
          <fieldset>
            <legend>Applicant</legend>
            <div className="grid">
              <label>Age<input value={f.age} onChange={set("age")} inputMode="numeric" />{err("age")}</label>
              <label>Employment type
                <select value={f.employmentType} onChange={set("employmentType")}>
                  <option value="">Select...</option>
                  <option value="SALARIED">Salaried</option>
                  <option value="SELF_EMPLOYED">Self-employed</option>
                  <option value="OTHER">Other</option>
                </select>
                {err("employmentType")}
              </label>
              <label>Credit score (empty = unknown, 0 = no bureau history)<input value={f.creditScore} onChange={set("creditScore")} inputMode="numeric" />{err("creditScore")}</label>
              <label>Active loans (empty = unknown)<input value={f.activeLoanCount} onChange={set("activeLoanCount")} inputMode="numeric" />{err("activeLoanCount")}</label>
              <label>Delinquent accounts (empty = unknown)<input value={f.delinquentAccountCount} onChange={set("delinquentAccountCount")} inputMode="numeric" />{err("delinquentAccountCount")}</label>
              <label>Credit history (months, empty = unknown)<input value={f.creditHistoryMonths} onChange={set("creditHistoryMonths")} inputMode="numeric" />{err("creditHistoryMonths")}</label>
            </div>
            <p className="muted small">Unknown values are allowed, but they lower the confidence of the default-risk result.</p>
          </fieldset>
        </>
      )}

      {step === 1 && (
        <fieldset>
          <legend>Car photos (JPEG or PNG, up to {MAX_PHOTOS})</legend>
          <input type="file" accept="image/jpeg,image/png" multiple onChange={(e) => setPhotos(Array.from(e.target.files ?? []))} />
          <div className="thumbs">
            {photos.map((p, i) => (
              <figure key={p.name + i}><img src={previews[i]} alt={p.name} /><figcaption>{p.name}</figcaption></figure>
            ))}
          </div>
          {err("photos")}
          <p className="muted small">Clear, well-lit photos of the damaged area work best. You can continue without photos if you add documents.</p>
        </fieldset>
      )}

      {step === 2 && (
        <fieldset>
          <legend>Documents (PDF, JPEG or PNG, up to {MAX_DOCS})</legend>
          {docs.map((d) => (
            <div className="doc-row" key={d.id}>
              <input type="file" accept="application/pdf,image/jpeg,image/png"
                onChange={(e) => setDocs((p) => p.map((x) => (x.id === d.id ? { ...x, file: e.target.files?.[0] ?? null } : x)))} />
              <select value={d.type} onChange={(e) => setDocs((p) => p.map((x) => (x.id === d.id ? { ...x, type: e.target.value as DocumentType } : x)))}>
                {DOC_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
              <button type="button" className="secondary" onClick={() => setDocs((p) => p.filter((x) => x.id !== d.id))}>Remove</button>
            </div>
          ))}
          {docs.length < MAX_DOCS && (
            <button type="button" className="secondary" onClick={() => { setDocs((p) => [...p, { id: nextDocId, file: null, type: "UNKNOWN" }]); setNextDocId((n) => n + 1); }}>
              Add a document
            </button>
          )}
          {err("docs")}
        </fieldset>
      )}

      {step === 3 && (
        <section className="card">
          <h2>Check your application</h2>
          <dl className="kv">
            <div><dt>Loan amount</dt><dd>{fmtPKR(Number(f.loanAmount))}</dd></div>
            <div><dt>Car</dt><dd>{f.make} {f.model} {f.year}{f.mileageKm ? `, ${Number(f.mileageKm).toLocaleString("en-US")} km` : ", mileage not given"}</dd></div>
            <div><dt>Applicant</dt><dd>age {f.age}, {f.employmentType.toLowerCase().replace("_", "-")}, credit score {f.creditScore === "" ? "unknown" : f.creditScore}</dd></div>
            <div><dt>Photos</dt><dd>{photos.length}</dd></div>
            <div><dt>Documents</dt><dd>{chosenDocs.length === 0 ? "none" : chosenDocs.map((d) => d.file!.name).join(", ")}</dd></div>
          </dl>
          {err("files")}
          <p className="muted small">Submitting runs the whole assessment. A human reviewer makes the final decision.</p>
        </section>
      )}

      <div className="actions">
        {step > 0 && <button type="button" className="secondary" onClick={() => { setErrors({}); setStep((s) => s - 1); }} disabled={busy}>Back</button>}
        {step < 3 ? <button type="button" onClick={next}>Next</button> : <button type="button" onClick={submit} disabled={busy}>Submit and assess</button>}
      </div>
    </div>
  );
}

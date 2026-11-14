import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, type CreateApplicationBody, type DocumentType, type EmploymentType } from "../api";
import { ErrorBox } from "../components/StateBox";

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
const STEP_LABELS = ["Create the application", "Upload the files", "Run the assessment"];

export default function ApplyPage() {
  const navigate = useNavigate();
  const [f, setF] = useState<FormState>(EMPTY);
  const [photos, setPhotos] = useState<File[]>([]);
  const [docs, setDocs] = useState<DocRow[]>([]);
  const [nextDocId, setNextDocId] = useState(1);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [steps, setSteps] = useState<StepState[]>(["pending", "pending", "pending"]);
  const [submitError, setSubmitError] = useState<unknown>(null);
  const [createdId, setCreatedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const set = (k: keyof FormState) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));

  const previews = useMemo(() => photos.map((p) => URL.createObjectURL(p)), [photos]);
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews]);

  function validate(): { ok: boolean; body?: CreateApplicationBody } {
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
    const chosenDocs = docs.filter((d) => d.file);
    if (photos.length + chosenDocs.length === 0) e.files = "Add at least one photo or document.";
    if (photos.length > MAX_PHOTOS) e.files = `At most ${MAX_PHOTOS} photos.`;
    if (photos.some((p) => !["image/jpeg", "image/png"].includes(p.type) || p.size > MAX_PHOTO_BYTES)) e.files = "Photos must be JPEG or PNG, up to 15 MB each.";
    if (chosenDocs.some((d) => !["application/pdf", "image/jpeg", "image/png"].includes(d.file!.type) || d.file!.size > MAX_DOC_BYTES)) e.docs = "Documents must be PDF, JPEG or PNG, up to 10 MB each.";
    setErrors(e);
    if (Object.keys(e).length) return { ok: false };
    return {
      ok: true,
      body: {
        loanAmount: Number(f.loanAmount),
        vehicle: { make: f.make.trim(), model: f.model.trim(), year, mileageKm: optInt(f.mileageKm) },
        applicantProfile: {
          age: Number(f.age),
          employmentType: f.employmentType as EmploymentType,
          creditScore: optInt(f.creditScore),
          activeLoanCount: optInt(f.activeLoanCount),
          delinquentAccountCount: optInt(f.delinquentAccountCount),
          creditHistoryMonths: optInt(f.creditHistoryMonths),
        },
      },
    };
  }

  const mark = (i: number, s: StepState) => setSteps((p) => p.map((x, j) => (j === i ? s : x)));

  // Three backend calls. If one fails, "Try again" resumes at that step: the upload is all-or-nothing
  // on the server, so repeating it is safe, and the assessment can be re-run until a human reviews it.
  async function submit() {
    const v = validate();
    if (!v.ok || !v.body) return;
    setBusy(true);
    setSubmitError(null);
    let step = 0;
    try {
      let id = createdId;
      if (!id) {
        mark(0, "running");
        id = (await api.createApplication(v.body)).id;
        setCreatedId(id);
      }
      mark(0, "done");

      step = 1;
      const uploaded = steps[1] === "done";
      if (!uploaded) {
        mark(1, "running");
        const form = new FormData();
        photos.forEach((p) => form.append("photos", p));
        docs.filter((d) => d.file).forEach((d) => {
          form.append("documents", d.file!);
          form.append("documentTypes", d.type);
        });
        await api.uploadFiles(id, form);
      }
      mark(1, "done");

      step = 2;
      mark(2, "running");
      await api.assess(id);
      mark(2, "done");
      navigate(`/applications/${id}`);
    } catch (err) {
      mark(step, "failed");
      setSubmitError(err);
      setBusy(false);
    }
  }

  const err = (k: string) => (errors[k] ? <div className="field-error">{errors[k]}</div> : null);
  const started = steps.some((s) => s !== "pending");

  return (
    <div>
      <h1>New application</h1>
      <p className="muted">Enter the loan and car details, add photos and documents, and run one assessment. A reviewer then confirms every decision.</p>
      <div className="actions">
        <button type="button" className="secondary" disabled={busy} onClick={() => setF(EXAMPLE)}>Fill example values</button>
      </div>

      <fieldset disabled={busy}>
        <legend>Loan and car</legend>
        <div className="grid">
          <label>Loan amount (PKR)<input value={f.loanAmount} onChange={set("loanAmount")} inputMode="numeric" />{err("loanAmount")}</label>
          <label>Make<input value={f.make} onChange={set("make")} />{err("make")}</label>
          <label>Model<input value={f.model} onChange={set("model")} />{err("model")}</label>
          <label>Model year<input value={f.year} onChange={set("year")} inputMode="numeric" />{err("year")}</label>
          <label>Mileage (km, optional)<input value={f.mileageKm} onChange={set("mileageKm")} inputMode="numeric" />{err("mileageKm")}</label>
        </div>
      </fieldset>

      <fieldset disabled={busy}>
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

      <fieldset disabled={busy}>
        <legend>Car photos (JPEG or PNG, up to {MAX_PHOTOS})</legend>
        <input type="file" accept="image/jpeg,image/png" multiple onChange={(e) => setPhotos(Array.from(e.target.files ?? []))} />
        <div className="thumbs">
          {photos.map((p, i) => (
            <figure key={p.name + i}><img src={previews[i]} alt={p.name} /><figcaption>{p.name}</figcaption></figure>
          ))}
        </div>
        {err("files")}
      </fieldset>

      <fieldset disabled={busy}>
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

      {started && (
        <ol className="steps">
          {STEP_LABELS.map((label, i) => (
            <li key={label} className={`step-${steps[i]}`}>
              {label}: {steps[i] === "pending" ? "waiting" : steps[i] === "running" ? (i === 2 ? "running, this can take several seconds" : "running") : steps[i]}
            </li>
          ))}
        </ol>
      )}
      {submitError != null && (
        <ErrorBox
          error={submitError}
          onRetry={submitError instanceof ApiError && submitError.kind === "http" && submitError.status && submitError.status < 500 && steps[0] === "failed" ? undefined : submit}
        />
      )}
      {createdId && steps[2] === "failed" && (
        <p className="muted small">The application was saved (id {createdId}). You can open it from the reviewer queue even if the assessment keeps failing.</p>
      )}

      <div className="actions">
        <button type="button" onClick={submit} disabled={busy}>{busy ? "Working..." : "Submit and assess"}</button>
      </div>
    </div>
  );
}

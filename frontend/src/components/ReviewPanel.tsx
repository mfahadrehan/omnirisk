import { useState } from "react";
import { api } from "../api";
import { ErrorBox } from "./StateBox";
import { Section } from "./ui";

// The human final check. A note is optional when the reviewer confirms the system's APPROVE/REJECT
// and required otherwise (override, or the system said REVIEW). The backend enforces the same rule.
const MIN_NOTE = 10; // a required note must say something: the backend enforces the same minimum

export default function ReviewPanel({ application, onDone }: { application: any; onDone: () => void }) {
  const rec: string | null = application.assessment?.recommendation ?? null;
  const [decision, setDecision] = useState<"" | "APPROVE" | "REJECT">("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const action = decision === "" ? null : rec === "APPROVE" || rec === "REJECT" ? (rec === decision ? "confirm" : "override") : "decide";
  const noteRequired = action === "override" || action === "decide";
  const noteLen = note.trim().length;
  const canSubmit = decision !== "" && !busy && (!noteRequired || noteLen >= MIN_NOTE);

  async function submit() {
    if (!decision) return;
    setBusy(true);
    setError(null);
    try {
      await api.review(application.id, { decision, note: note.trim() || undefined });
      onDone();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }

  return (
    <Section id="review" title="Human review" note={`System recommendation: ${rec ?? "none"}. Your decision makes the case final.`}>
      <div className="radio-row">
        <label className="radio"><input type="radio" name="decision" checked={decision === "APPROVE"} onChange={() => setDecision("APPROVE")} /> Approve the loan</label>
        <label className="radio"><input type="radio" name="decision" checked={decision === "REJECT"} onChange={() => setDecision("REJECT")} /> Reject the loan</label>
      </div>
      {action && (
        <p className="small">
          {action === "confirm" && "You are confirming the system's recommendation. A note is optional."}
          {action === "override" && "You are overriding the system's recommendation. A note is required."}
          {action === "decide" && "The system made no APPROVE or REJECT recommendation. A note explaining your decision is required."}
        </p>
      )}
      <label>Note{action === null ? "" : noteRequired ? ` (required, at least ${MIN_NOTE} characters)` : " (optional)"}
        <textarea rows={3} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
      </label>
      {noteRequired && noteLen > 0 && noteLen < MIN_NOTE && (
        <p className="field-error">{MIN_NOTE - noteLen} more character(s) needed.</p>
      )}
      {error != null && <ErrorBox error={error} />}
      <div className="actions">
        <button type="button" onClick={submit} disabled={!canSubmit}>{busy ? "Saving..." : "Save decision"}</button>
      </div>
    </Section>
  );
}

import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import DamageView from "../components/DamageView";
import ReviewPanel from "../components/ReviewPanel";
import { ErrorBox, Loading } from "../components/StateBox";
import { Badge, Bar, KV, Section, StageFailed, type BadgeKind } from "../components/ui";
import { describeReason, fmtPKR, num, pct, STAGE_LABEL, STATUS_LABEL } from "../format";

const STATUS_KIND: Record<string, BadgeKind> = { PENDING_REVIEW: "warn", APPROVED: "ok", REJECTED: "bad", DRAFT: "neutral", PROCESSING: "info" };
const REC_KIND: Record<string, BadgeKind> = { APPROVE: "ok", REVIEW: "warn", REJECT: "bad" };
const FIELD_LABEL: Record<string, string> = {
  applicantName: "Applicant name", employer: "Employer", monthlyIncome: "Monthly income", monthlyDebtPayments: "Monthly debt payments",
  averageBalance: "Average balance", documentDate: "Document date", employmentStatus: "Employment status",
};
const MONEY_FIELDS = new Set(["monthlyIncome", "monthlyDebtPayments", "averageBalance"]);
// What the documents service returns as "monthly income" depends on the document it came from (contract section 3).
const INCOME_BASIS: Record<string, string> = {
  SALARY_SLIP: "gross monthly salary",
  BANK_STATEMENT: "net: median salary credit",
  INCOME_LETTER: "stated gross or average income",
};

export default function ResultPage() {
  const { id = "" } = useParams();
  const [app, setApp] = useState<any>(null);
  const [error, setError] = useState<unknown>(null);
  const [running, setRunning] = useState(false);

  const load = useCallback(() => {
    setError(null);
    api.getApplication(id).then(setApp).catch(setError);
  }, [id]);
  useEffect(load, [load]);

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
  if (!app) return <Loading />;

  const a = app.assessment;
  const vehicle = `${app.vehicle.make ?? ""} ${app.vehicle.model ?? ""} ${app.vehicle.year ?? ""}`.trim();
  const header = (
    <>
      <h1>{vehicle || "Application"}</h1>
      <p className="muted small">Application {app.id} | loan {fmtPKR(app.loanAmount)} | created {new Date(app.createdAt).toLocaleString()}</p>
    </>
  );

  if (!a) {
    return (
      <div>
        {header}
        <div className="state">
          <strong>No assessment yet.</strong> Status: {STATUS_LABEL[app.status] ?? app.status}.
          {error != null && <ErrorBox error={error} />}
          <div><button type="button" onClick={runAssessment} disabled={running}>{running ? "Running..." : "Run assessment"}</button></div>
        </div>
      </div>
    );
  }

  const dec = a.decisionResult;
  const meta = a.pipelineMeta ?? {};
  const stages = meta.stages ?? {};
  const threshold = typeof meta.confidenceThreshold === "number" ? meta.confidenceThreshold : 0.6;
  // The decision's own confidence is the lowest input confidence minus penalties, so a "low confidence in
  // decision" reason only repeats the real causes listed next to it. It stays in the saved data, not on screen.
  const reasons = (meta.reviewReasons ?? [])
    .filter((c: string) => !c.startsWith("low_confidence:decision:"))
    .map((c: string) => ({ code: c, ...describeReason(c, threshold) }));
  const urgent = reasons.filter((r: any) => r.urgent);
  const routine = reasons.filter((r: any) => !r.urgent);
  const val = a.valuationResult;
  const doc = a.extractionResult;
  const docTypeByAsset: Record<string, string> = Object.fromEntries((doc?.documents ?? []).map((d: any) => [d.assetId, d.documentType]));
  const damageUnknown = stages.damage?.status !== "ok"; // failed or skipped: the valuation ran with no damage items
  const dmg = a.damageResult;
  const def = a.defaultResult;
  const photos: any[] = (app.assets ?? []).filter((x: any) => x.type === "CAR_IMAGE");
  const review = a.review ?? {};

  const allWarnings: [string, string][] = [];
  for (const [label, r] of [["damage", dmg], ["documents", doc], ["valuation", val], ["default risk", def], ["decision", dec]] as [string, any][]) {
    for (const w of r?.warnings ?? []) allWarnings.push([label, w]);
  }

  return (
    <div>
      {header}
      {error != null && <ErrorBox error={error} />}

      {/* Decision banner */}
      <section className={`card banner ${a.needsHumanReview && app.status === "PENDING_REVIEW" ? "banner-review" : ""}`}>
        <div className="banner-top">
          <div>
            <div className="label">Status</div>
            <Badge kind={STATUS_KIND[app.status] ?? "neutral"}>{STATUS_LABEL[app.status] ?? app.status}</Badge>
          </div>
          <div>
            <div className="label">System recommendation</div>
            {a.recommendation ? <Badge kind={REC_KIND[a.recommendation]}>{a.recommendation}</Badge> : <Badge kind="bad">none (decision stage failed)</Badge>}
          </div>
          <div className="grow">
            <div className="label">Risk score (higher is riskier)</div>
            {typeof a.riskScore === "number" ? (<><strong className="big">{Math.round(a.riskScore)}</strong> / 100<Bar value={a.riskScore} max={100} /></>) : "not available"}
          </div>
          <div>
            <div className="label">Confidence</div>
            <strong className="big">{num(a.confidence)}</strong>
          </div>
        </div>

        {a.needsHumanReview && app.status === "PENDING_REVIEW" && (
          <div className="needs-review">
            <strong>NEEDS REVIEW</strong>
            {urgent.length > 0 ? <span className="urgent-tag"> urgent: {urgent.length} issue(s) found</span> : <span> routine check only</span>}
            <ul>
              {urgent.map((r: any) => <li key={r.code}>{r.text}</li>)}
              {routine.map((r: any) => <li key={r.code} className="muted">{r.text}</li>)}
            </ul>
            <a href="#review">Go to the review form</a>
          </div>
        )}

        {review.decision && (
          <div className="reviewed">
            <strong>Reviewed by a human:</strong> {review.decision === "APPROVE" ? "approved" : "rejected"}
            {review.action === "CONFIRMED" && " (confirmed the system's recommendation)"}
            {review.action === "OVERRIDDEN" && " (overrode the system's recommendation)"}
            {review.action === "DECIDED" && " (the system had no APPROVE or REJECT recommendation)"}
            {review.reviewedAt && <> on {new Date(review.reviewedAt).toLocaleString()}</>}.
            {review.note && <div>Note: {review.note}</div>}
          </div>
        )}

        {dec?.reasoner === "stub" && (
          <p className="small muted">The reasons and narrative below come from fixed templates (stub reasoner, no AI model). The score and recommendation come from deterministic rules whose constants are design choices, not measured values.</p>
        )}
      </section>

      {/* What the applicant told us: the inputs behind the default-risk result */}
      <Section title="Application" note="The values entered on the form. These are the inputs of the default-risk model (empty = unknown, which lowers its confidence).">
        <KV rows={[
          ["Loan amount", fmtPKR(app.loanAmount) ?? "n/a"],
          ["Vehicle", `${vehicle}${app.vehicle.mileageKm != null ? `, ${Number(app.vehicle.mileageKm).toLocaleString("en-US")} km` : ", mileage not given"}`],
          ["Age", app.applicantProfile?.age ?? "unknown"],
          ["Employment type", app.applicantProfile?.employmentType ?? "unknown"],
          ["Credit score", app.applicantProfile?.creditScore === 0 ? "0 (no bureau history)" : app.applicantProfile?.creditScore ?? "unknown"],
          ["Active loans", app.applicantProfile?.activeLoanCount ?? "unknown"],
          ["Delinquent accounts", app.applicantProfile?.delinquentAccountCount ?? "unknown"],
          ["Credit history (months)", app.applicantProfile?.creditHistoryMonths ?? "unknown"],
        ]} />
      </Section>

      {/* Decision details */}
      <Section title="Decision details" note={dec ? undefined : "The decision stage did not return a result."}>
        {!dec ? <StageFailed stage="decision" info={stages.decision} /> : (
          <>
            <p>{dec.narrative}</p>
            <h3>Reasons</h3>
            <ul className="reasons">
              {(dec.reasons ?? []).map((r: any, i: number) => (
                <li key={i}>
                  <Badge kind={r.impact === "increases_risk" ? "bad" : r.impact === "decreases_risk" ? "ok" : "neutral"}>{String(r.impact).replace("_", " ")}</Badge>{" "}
                  <strong>{r.factor}</strong>: {r.detail}
                </li>
              ))}
            </ul>
            {dec.scoreBreakdown && (
              <>
                <h3>How the score was built</h3>
                <table>
                  <thead><tr><th>Step</th><th>Detail</th><th className="r">Points</th></tr></thead>
                  <tbody>
                    <tr><td>Base from default probability</td><td>{pct(dec.scoreBreakdown.defaultProbabilityUsed)}{dec.scoreBreakdown.usedFallbackProbability ? " (fallback value: default model unavailable)" : ""} scaled to 0-100</td><td className="r">{num(dec.scoreBreakdown.baseScore)}</td></tr>
                    {(dec.scoreBreakdown.adjustments ?? []).map((x: any, i: number) => (
                      <tr key={i}><td>{String(x.rule).replace(/_/g, " ")}</td><td>{x.detail}</td><td className="r">{x.points > 0 ? "+" : ""}{x.points}</td></tr>
                    ))}
                    {(() => {
                      const raw = Number(dec.scoreBreakdown.baseScore) + (dec.scoreBreakdown.adjustments ?? []).reduce((t: number, x: any) => t + Number(x.points), 0);
                      return typeof a.riskScore === "number" && Math.abs(raw - a.riskScore) > 0.5 ? (
                        <tr><td>limited to the 0-100 range</td><td>the raw sum is {raw.toFixed(2)}; the score never goes above 100 or below 0</td><td className="r">{(a.riskScore - raw).toFixed(2)}</td></tr>
                      ) : null;
                    })()}
                    <tr className="total"><td colSpan={2}>Total (rounded)</td><td className="r">{a.riskScore}</td></tr>
                  </tbody>
                </table>
                {(dec.scoreBreakdown.reviewGates ?? []).length > 0 && (
                  <p className="small"><strong>Review gates:</strong> {dec.scoreBreakdown.reviewGates.join(", ")}</p>
                )}
              </>
            )}
          </>
        )}
      </Section>

      {/* Documents */}
      <Section title="Documents" note="Extracted fields with the service's confidence. Confidence values are design constants, not calibrated probabilities.">
        {!doc ? <StageFailed stage="documents" info={stages.documents} /> : (
          <>
            <p>
              Confidence {num(doc.confidence)} {doc.needsReview ? <Badge kind="warn">documents flagged for review</Badge> : <Badge kind="ok">not flagged</Badge>}
              {(doc.documents ?? []).map((d: any) => {
                const file = (app.assets ?? []).find((x: any) => x.id === d.assetId);
                return <span key={d.assetId}> <Badge>{d.documentType}{d.ocrUsed ? ", OCR used" : ", text PDF"}</Badge>{file && <span className="muted small"> file: {file.originalName}</span>}</span>;
              })}
            </p>
            <table>
              <thead><tr><th>Field</th><th>Value</th><th>Confidence</th><th>Page</th></tr></thead>
              <tbody>
                {Object.entries<any>(doc.extracted ?? {}).map(([k, f]) => (
                  <tr key={k}>
                    <td>{FIELD_LABEL[k] ?? k}</td>
                    <td>
                      {f?.value === null || f?.value === undefined ? <span className="muted">not found</span> : MONEY_FIELDS.has(k) ? fmtPKR(f.value) : String(f.value)}
                      {k === "monthlyIncome" && f?.value != null && (
                        <span className="muted small"> ({INCOME_BASIS[docTypeByAsset[f.source?.assetId]] ?? "basis unknown"})</span>
                      )}
                    </td>
                    <td>{num(f?.confidence)}</td>
                    <td>{f?.source?.page ?? "-"}</td>
                  </tr>
                ))}
                <tr><td>Debt-to-income ratio</td><td>{doc.debtToIncomeRatio === null || doc.debtToIncomeRatio === undefined ? <span className="muted">not available</span> : num(doc.debtToIncomeRatio)}</td><td>-</td><td>-</td></tr>
              </tbody>
            </table>
            {(doc.warnings ?? []).length > 0 && <p className="small"><strong>Warnings:</strong> {doc.warnings.join(", ")}</p>}
            <p className="small muted">Income and debt-to-income are evidence for the decision text only. They are not inputs to the default model.</p>
          </>
        )}
      </Section>

      {/* Damage */}
      <Section title="Vehicle damage" note="Boxes are the detector's output (recall about 0.61 on its test split, so some damage can be missed). Severity is a heuristic from box area.">
        {!dmg ? <StageFailed stage="damage" info={stages.damage} /> : (
          <>
            <p>{dmg.summary?.damageCount ?? 0} item(s) detected, overall severity <strong>{dmg.summary?.overallSeverity ?? "n/a"}</strong>. Confidence {num(dmg.confidence)}.</p>
            {(dmg.images ?? []).map((img: any) => {
              const asset = photos.find((p) => p.id === img.assetId);
              return asset ? <DamageView key={img.assetId} src={asset.fileUrl} fileName={asset.originalName} image={img} priced={meta.damageItemsFromAssetId === img.assetId && stages.valuation?.status === "ok"} /> : null;
            })}
            {(dmg.warnings ?? []).length > 0 && <p className="small"><strong>Warnings:</strong> {dmg.warnings.join(", ")}</p>}
          </>
        )}
      </Section>

      {/* Valuation */}
      <Section title="Market valuation" note="Prices are asking prices from one cached marketplace snapshot, not sale prices.">
        {!val ? <StageFailed stage="valuation" info={stages.valuation} /> : (
          <>
            {val.marketPrice === null || val.marketPrice === undefined ? (
              <div className="state state-down">
                <strong>Market price unavailable.</strong> No comparable listings were found for this car, so there is no price, no adjusted value and no loan-to-value. A missing price never supports an approval.
              </div>
            ) : null}
            {damageUnknown && (
              <div className="state state-down">
                <strong>Damage is unknown.</strong> The damage stage {stages.damage?.status === "skipped" ? "was skipped" : "failed"}, so this valuation priced no damage and assumes the car is undamaged.
                Treat the adjusted value and the loan-to-value as optimistic.
              </div>
            )}
            <KV rows={[
              ["Market price (median of adjusted asking prices)", fmtPKR(val.marketPrice) ?? "unavailable"],
              ["Price range (25th to 75th percentile)", val.priceRange?.low != null ? `${fmtPKR(val.priceRange.low)} to ${fmtPKR(val.priceRange.high)}` : "unavailable"],
              ["Comparable listings", val.comparableCount ?? 0],
              ["Repair-cost deduction", damageUnknown
                ? <span className="muted">not computed: no damage result to price</span>
                : <>{fmtPKR(val.repairDeduction) ?? "n/a"} <Badge kind="warn">ILLUSTRATIVE estimate, not a workshop quote</Badge></>],
              ["Adjusted value (price minus repairs)", <>{fmtPKR(val.adjustedValue) ?? "unavailable"}{damageUnknown && val.adjustedValue != null && <span className="muted small"> (no damage deducted: damage unknown)</span>}</>],
              ["Loan to adjusted value", meta.loanToValueComputed != null ? <>{pct(meta.loanToValueComputed)}{damageUnknown && <span className="muted small"> (assumes no damage)</span>}</> : "unavailable"],
              ["Confidence", <>{num(val.confidence)} {val.needsReview ? <Badge kind="warn">flagged for review</Badge> : <Badge kind="ok">not flagged</Badge>}</>],
              ["Listings snapshot", val.listingsFetchedAt ? new Date(val.listingsFetchedAt).toLocaleDateString() : "n/a"],
            ]} />
            {(val.repairBreakdown ?? []).length > 0 && (
              <table>
                <thead><tr><th>Damage item</th><th>Severity</th><th className="r">Illustrative cost</th></tr></thead>
                <tbody>
                  {val.repairBreakdown.map((r: any, i: number) => (
                    <tr key={i}><td>{String(r.label).replace("_", " ")}</td><td>{r.severity}</td><td className="r">{fmtPKR(r.cost) ?? "no cost on file"}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
            {(val.warnings ?? []).length > 0 && <p className="small"><strong>Warnings:</strong> {val.warnings.join(", ")}</p>}
          </>
        )}
      </Section>

      {/* Default risk */}
      <Section title="Default risk" note="A weak signal: test ROC-AUC about 0.62, trained on another market's approved loans. SHAP shows what the model learned, not what causes default.">
        {!def ? <StageFailed stage="defaultRisk" info={stages.defaultRisk} /> : (
          <>
            <KV rows={[
              ["Default probability (calibrated)", pct(def.defaultProbability)],
              ["Risk band (relative to the training population)", def.riskBand],
              ["Data-support confidence", num(def.confidence)],
              ["Missing inputs", (def.missingFeatures ?? []).join(", ") || "none"],
            ]} />
            <table>
              <thead><tr><th>Factor</th><th>Value</th><th>Effect</th><th>Contribution</th></tr></thead>
              <tbody>
                {(def.topFactors ?? []).map((f: any) => (
                  <tr key={f.feature}>
                    <td>{f.feature}</td>
                    <td>{f.value === null ? <span className="muted">missing</span> : String(f.value)}</td>
                    <td><Badge kind={f.direction === "increases_risk" ? "bad" : "ok"}>{String(f.direction).replace("_", " ")}</Badge></td>
                    <td><div className="bar small-bar"><div className={`bar-fill ${f.direction === "increases_risk" ? "fill-bad" : "fill-ok"}`} style={{ width: `${Math.min(100, Math.abs(f.contribution) * 1000)}%` }} /></div> {num(f.contribution, 4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {(def.warnings ?? []).length > 0 && <p className="small"><strong>Warnings:</strong> {def.warnings.join(", ")}</p>}
          </>
        )}
      </Section>

      {/* Pipeline */}
      <Section title="Pipeline" note={`Total backend time ${meta.totalMs ?? "n/a"} ms. Single run on one laptop (CPU), not an average.`}>
        <table>
          <thead><tr><th>Stage</th><th>Status</th><th>Attempts</th><th className="r">ms</th><th>Error</th></tr></thead>
          <tbody>
            {Object.entries<any>(stages).map(([k, s]) => (
              <tr key={k}>
                <td>{STAGE_LABEL[k] ?? k}</td>
                <td><Badge kind={s.status === "ok" ? "ok" : "bad"}>{s.status}</Badge></td>
                <td>{s.attempts}</td><td className="r">{s.ms ?? "-"}</td>
                <td>{s.error ? `${s.error.code}: ${s.error.message}` : s.note ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {(meta.notes ?? []).length > 0 && <p className="small">Notes: {meta.notes.join("; ")}</p>}
        {allWarnings.length > 0 && (
          <>
            <h3>All warnings</h3>
            <div className="row-wrap">{allWarnings.map(([l, w], i) => <Badge key={i} kind="warn">{l}: {w}</Badge>)}</div>
          </>
        )}
      </Section>

      {app.status === "PENDING_REVIEW" && <ReviewPanel application={app} onDone={load} />}
      <p><Link to="/queue">Back to the reviewer queue</Link></p>
    </div>
  );
}

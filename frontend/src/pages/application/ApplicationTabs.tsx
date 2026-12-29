import { Link } from "react-router-dom";
import DamageView from "../../components/DamageView";
import ReviewPanel from "../../components/ReviewPanel";
import { Badge, Bar, KV, Section, StageFailed } from "../../components/ui";
import { ScoreGauge } from "../../components/viz";
import { fmtPKR, num, pct, REC_KIND, STAGE_LABEL, STATUS_KIND, STATUS_LABEL } from "../../format";
import { FIELD_LABEL, INCOME_BASIS, MONEY_FIELDS, useApp } from "./shared";

// ---------------------------------------------------------------- Overview
export function OverviewTab() {
  const { app, view, staff } = useApp();
  const { a, dec, meta, stages, urgent, routine, allWarnings, review } = view;
  const pending = app.status === "PENDING_REVIEW";
  return (
    <div>
      <section className={`card banner ${a.needsHumanReview && pending ? "banner-review" : ""}`}>
        <div className="banner-strip">
          <div><div className="label">Status</div><Badge kind={STATUS_KIND[app.status] ?? "neutral"}>{STATUS_LABEL[app.status] ?? app.status}</Badge></div>
          <div><div className="label">System recommendation</div>{a.recommendation ? <Badge kind={REC_KIND[a.recommendation]}>{a.recommendation}</Badge> : <Badge kind="bad">none (decision stage failed)</Badge>}</div>
          <div className="grow"><div className="label">Confidence</div><strong>{num(a.confidence)}</strong>{typeof a.confidence === "number" && <Bar value={a.confidence} />}</div>
        </div>
        <p className="small muted">Confidence is a heuristic measure of how well the inputs support the result, not a probability.</p>

        {a.needsHumanReview && pending && (
          <div className="needs-review">
            <strong>NEEDS REVIEW</strong>
            {urgent.length > 0 ? <span className="urgent-tag"> urgent: {urgent.length} issue(s) found</span> : <span> routine check only</span>}
            <ul>
              {urgent.map((r: any) => <li key={r.code}>{r.text}</li>)}
              {routine.map((r: any) => <li key={r.code} className="muted">{r.text}</li>)}
            </ul>
            {staff && <Link to={`/applications/${app.id}/decision#review`}>Go to the review form</Link>}
          </div>
        )}

        {review.decision && (
          <div className="reviewed">
            <strong>Reviewed by a human:</strong> {review.decision === "APPROVE" ? "approved" : "rejected"}
            {review.action === "CONFIRMED" && " (confirmed the system's recommendation)"}
            {review.action === "OVERRIDDEN" && " (overrode the system's recommendation)"}
            {review.action === "DECIDED" && " (the system had no APPROVE or REJECT recommendation)"}
            {review.reviewedBy && <> by {review.reviewedBy.name}{review.reviewedBy.underwriterCode ? ` (${review.reviewedBy.underwriterCode})` : ""}</>}
            {review.reviewedAt && <> on {new Date(review.reviewedAt).toLocaleString()}</>}.
            {review.note && <div>Note: {review.note}</div>}
          </div>
        )}

        {dec?.reasoner === "stub" && (
          <p className="small muted">The reasons and narrative come from fixed templates (stub reasoner, no AI model). The score and recommendation come from deterministic rules whose constants are design choices, not measured values.</p>
        )}
      </section>

      <div className="ov-grid">
        <section className="card">
          <h2>Risk analysis</h2>
          <div className="label">Risk score (higher is riskier)</div>
          {typeof a.riskScore === "number" ? <ScoreGauge value={a.riskScore} /> : <p className="muted">not available</p>}
          <KV rows={[
            ["Default risk band", view.def?.riskBand ?? "unavailable"],
            ["Default probability", view.def ? pct(view.def.defaultProbability) : "unavailable"],
            ["Damage severity", view.dmg ? (view.dmg.summary?.overallSeverity ?? "n/a") : "unavailable"],
            ["Loan to adjusted value", meta.loanToValueComputed != null ? pct(meta.loanToValueComputed) : "unavailable"],
          ]} />
        </section>

        <div className="ov-col">
          <section className="card">
            <h2>Credit profile</h2>
            <KV rows={[
              ["Credit score", app.applicantProfile?.creditScore === 0 ? "0 (no bureau history)" : app.applicantProfile?.creditScore ?? "unknown"],
              ["Monthly income", view.doc?.extracted?.monthlyIncome?.value != null ? fmtPKR(view.doc.extracted.monthlyIncome.value) : "not found in documents"],
              ["Debt-to-income", view.doc?.debtToIncomeRatio != null ? pct(view.doc.debtToIncomeRatio, 0) : "not available"],
            ]} />
          </section>
          <section className="card">
            <h2>Vehicle details</h2>
            <KV rows={[
              ["Vehicle", view.vehicle || "n/a"],
              ["Mileage", app.vehicle.mileageKm != null ? `${Number(app.vehicle.mileageKm).toLocaleString("en-US")} km` : "not given"],
              ["Adjusted value", view.val?.adjustedValue != null ? fmtPKR(view.val.adjustedValue) : "unavailable"],
            ]} />
          </section>
          <section className="card">
            <h2>Asset condition</h2>
            <KV rows={[
              ["Damage found", view.dmg ? `${view.dmg.summary?.damageCount ?? 0} item(s)` : "unavailable"],
              ["Overall severity", view.dmg ? (view.dmg.summary?.overallSeverity ?? "n/a") : "unavailable"],
            ]} />
          </section>
        </div>

        <section className="card">
          <h2>AI decision</h2>
          {a.recommendation ? <Badge kind={REC_KIND[a.recommendation]}>{a.recommendation}</Badge> : <Badge kind="bad">none</Badge>}
          <p className="small muted">Confidence {num(a.confidence)}</p>
          {dec ? (
            <>
              <h3>Reasoning</h3>
              <ul className="reasons">
                {(dec.reasons ?? []).map((r: any, i: number) => (
                  <li key={i}><Badge kind={r.impact === "increases_risk" ? "bad" : r.impact === "decreases_risk" ? "ok" : "neutral"}>{String(r.impact).replace("_", " ")}</Badge> <strong>{r.factor}</strong>: {r.detail}</li>
                ))}
              </ul>
              <p><Link to={`/applications/${app.id}/decision`}>Full decision and score breakdown</Link></p>
            </>
          ) : <p className="muted small">The decision stage did not return a result.</p>}
        </section>
      </div>

      <Section title="Application" note="The values entered on the form. These are the inputs of the default-risk model (empty = unknown, which lowers its confidence).">
        <KV rows={[
          ["Loan amount", fmtPKR(app.loanAmount) ?? "n/a"],
          ["Vehicle", `${view.vehicle}${app.vehicle.mileageKm != null ? `, ${Number(app.vehicle.mileageKm).toLocaleString("en-US")} km` : ", mileage not given"}`],
          ["Age", app.applicantProfile?.age ?? "unknown"],
          ["Employment type", app.applicantProfile?.employmentType ?? "unknown"],
          ["Credit score", app.applicantProfile?.creditScore === 0 ? "0 (no bureau history)" : app.applicantProfile?.creditScore ?? "unknown"],
          ["Active loans", app.applicantProfile?.activeLoanCount ?? "unknown"],
          ["Delinquent accounts", app.applicantProfile?.delinquentAccountCount ?? "unknown"],
          ["Credit history (months)", app.applicantProfile?.creditHistoryMonths ?? "unknown"],
        ]} />
      </Section>

      <Section title="Pipeline" note={`Total backend time ${meta.totalMs ?? "n/a"} ms. Single run on one laptop (CPU), not an average.`}>
        <div className="table-wrap"><table>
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
        </table></div>
        {(meta.notes ?? []).length > 0 && <p className="small">Notes: {meta.notes.join("; ")}</p>}
        <h3>Warnings</h3>
        {allWarnings.length === 0 ? <p className="muted small">No warnings.</p> : (
          <div className="row-wrap">{allWarnings.map(([l, w], i) => <Badge key={i} kind="warn">{l}: {w}</Badge>)}</div>
        )}
      </Section>
    </div>
  );
}

// ---------------------------------------------------------------- Documents
export function DocumentsTab() {
  const { app, view } = useApp();
  const { doc, stages, docTypeByAsset } = view;
  return (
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
          <div className="table-wrap"><table>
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
                  <td>{f?.confidence != null ? <><div className="bar small-bar"><div className="bar-fill" style={{ width: `${Math.round(f.confidence * 100)}%` }} /></div> {num(f.confidence)}</> : "-"}</td>
                  <td>{f?.source?.page ?? "-"}</td>
                </tr>
              ))}
              <tr><td>Debt-to-income ratio</td><td>{doc.debtToIncomeRatio === null || doc.debtToIncomeRatio === undefined ? <span className="muted">not available</span> : num(doc.debtToIncomeRatio)}</td><td>-</td><td>-</td></tr>
            </tbody>
          </table></div>
          {(doc.warnings ?? []).length > 0 && <p className="small"><strong>Warnings:</strong> {doc.warnings.join(", ")}</p>}
          <p className="small muted">Income and debt-to-income are evidence for the decision text only. They are not inputs to the default model. The service checked synthetic documents only.</p>
        </>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- Damage
export function DamageTab() {
  const { view } = useApp();
  const { dmg, stages, photos, meta } = view;
  return (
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
  );
}

// ---------------------------------------------------------------- Valuation
export function ValuationTab() {
  const { view } = useApp();
  const { val, stages, damageUnknown, meta } = view;
  return (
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
          <div className="val-cards">
            <div className="val-card">
              <div className="label">Market value</div>
              <div className="val-big">{fmtPKR(val.marketPrice) ?? "unavailable"}</div>
              <div className="muted small">Asking-price baseline{val.comparableCount ? `, ${val.comparableCount} comparable listing(s)` : ""}</div>
              {val.priceRange?.low != null && <div className="muted small">Range {fmtPKR(val.priceRange.low)} to {fmtPKR(val.priceRange.high)}</div>}
            </div>
            <div className="val-card">
              <div className="label">Adjusted value after damage</div>
              <div className="val-big">{fmtPKR(val.adjustedValue) ?? "unavailable"}</div>
              {damageUnknown
                ? <div className="muted small">No damage deducted: damage unknown</div>
                : <div className="val-minus">-{fmtPKR(val.repairDeduction) ?? "n/a"} <span className="muted small">repair deduction</span></div>}
            </div>
            <div className="val-card">
              <div className="label">Loan to adjusted value</div>
              <div className="val-big">{meta.loanToValueComputed != null ? pct(meta.loanToValueComputed, 0) : "unavailable"}</div>
              {meta.loanToValueComputed != null && <Bar value={meta.loanToValueComputed} max={1.5} />}
              {damageUnknown && meta.loanToValueComputed != null && <div className="muted small">Assumes no damage</div>}
            </div>
          </div>

          {(val.repairBreakdown ?? []).length > 0 && (
            <>
              <h3>Repair cost matrix</h3>
              <div className="table-wrap"><table>
                <thead><tr><th>Damage item</th><th>Severity</th><th className="r">Illustrative cost</th></tr></thead>
                <tbody>
                  {val.repairBreakdown.map((r: any, i: number) => (
                    <tr key={i}>
                      <td>{String(r.label).replace("_", " ")}</td>
                      <td><Badge kind={r.severity === "severe" ? "bad" : r.severity === "moderate" ? "warn" : "ok"}>{r.severity}</Badge></td>
                      <td className="r">{fmtPKR(r.cost) ?? "no cost on file"}</td>
                    </tr>
                  ))}
                  <tr className="total"><td colSpan={2}>Total deduction <Badge kind="warn">ILLUSTRATIVE estimate, not a workshop quote</Badge></td><td className="r">{fmtPKR(val.repairDeduction) ?? "n/a"}</td></tr>
                </tbody>
              </table></div>
            </>
          )}

          <h3>Details</h3>
          <KV rows={[
            ["Market price (median of adjusted asking prices)", fmtPKR(val.marketPrice) ?? "unavailable"],
            ["Comparable listings", val.comparableCount ?? 0],
            ["Confidence", <>{num(val.confidence)} {val.needsReview ? <Badge kind="warn">flagged for review</Badge> : <Badge kind="ok">not flagged</Badge>}</>],
            ["Listings snapshot", val.listingsFetchedAt ? new Date(val.listingsFetchedAt).toLocaleDateString() : "n/a"],
          ]} />
          {(val.warnings ?? []).length > 0 && <p className="small"><strong>Warnings:</strong> {val.warnings.join(", ")}</p>}
        </>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- Decision
export function DecisionTab() {
  const { app, view, staff, reload } = useApp();
  const { a, dec, def, stages, review } = view;
  const pending = app.status === "PENDING_REVIEW";
  return (
    <div>
      <Section title="Decision" note={dec ? undefined : "The decision stage did not return a result."}>
        {!dec ? <StageFailed stage="decision" info={stages.decision} /> : (
          <>
            <p className="small">
              Reasons and narrative produced by:{" "}
              {dec.reasoner === "stub" ? <Badge>fixed templates (stub reasoner, no AI model)</Badge> : <Badge kind="info">{dec.llmModel ?? dec.reasoner ?? "unknown reasoner"}</Badge>}
            </p>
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
                <div className="table-wrap"><table>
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
                </table></div>
                {(dec.scoreBreakdown.reviewGates ?? []).length > 0 && (
                  <p className="small"><strong>Review gates:</strong> {dec.scoreBreakdown.reviewGates.join(", ")}</p>
                )}
              </>
            )}
          </>
        )}
      </Section>

      <Section title="Default risk (SHAP factors)" note="A weak signal: test ROC-AUC about 0.62, trained on another market's approved loans. SHAP shows what the model learned, not what causes default.">
        {!def ? <StageFailed stage="defaultRisk" info={stages.defaultRisk} /> : (
          <>
            <KV rows={[
              ["Default probability (calibrated)", pct(def.defaultProbability)],
              ["Risk band (relative to the training population)", def.riskBand],
              ["Data-support confidence", num(def.confidence)],
              ["Missing inputs", (def.missingFeatures ?? []).join(", ") || "none"],
            ]} />
            <div className="table-wrap"><table>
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
            </table></div>
            {(def.warnings ?? []).length > 0 && <p className="small"><strong>Warnings:</strong> {def.warnings.join(", ")}</p>}
          </>
        )}
      </Section>

      <Section title="Human final check">
        {review.decision ? (
          <p>
            <Badge kind={review.decision === "APPROVE" ? "ok" : "bad"}>{review.decision === "APPROVE" ? "Approved" : "Rejected"}</Badge>{" "}
            by {review.reviewedBy ? `${review.reviewedBy.name}${review.reviewedBy.underwriterCode ? ` (${review.reviewedBy.underwriterCode})` : ""}` : "a human reviewer"}
            {review.reviewedAt && <> on {new Date(review.reviewedAt).toLocaleString()}</>}.
            {review.action === "OVERRIDDEN" && " The reviewer overrode the system's recommendation."}
            {review.action === "CONFIRMED" && " The reviewer confirmed the system's recommendation."}
            {review.note && <><br />Note: {review.note}</>}
          </p>
        ) : pending ? (
          <p><Badge kind="warn">Waiting for human review</Badge> Every application gets this final check before it is final.</p>
        ) : (
          <p className="muted">No human decision is recorded.</p>
        )}
      </Section>

      {staff && pending && <ReviewPanel application={app} onDone={reload} />}
    </div>
  );
}

/*
 * End-to-end check of the whole pipeline through the BACKEND, with real files.
 *
 *   cd backend
 *   npx ts-node --transpile-only scripts/e2e.ts light-damage
 *   npx ts-node --transpile-only scripts/e2e.ts heavy-damage
 *   npx ts-node --transpile-only scripts/e2e.ts service-down    (stop one service by hand first)
 *
 * Each run: health snapshot, create application, upload files, POST /assess, GET the saved
 * application. Everything printed is real output. The full JSON goes to docs/results/e2e/ and a
 * summary section is appended to docs/results/end_to_end_results.md.
 * These runs show the pipeline works. They are NOT an accuracy evaluation.
 */
import fs from "node:fs";
import path from "node:path";

const BASE = (process.env.BASE_URL ?? "http://localhost:4000").replace(/\/$/, "");
const ROOT = path.resolve(__dirname, "..", "..");
const PHOTO_DIR =
  process.env.E2E_PHOTO_DIR ?? path.join(ROOT, "ml-services", "data", "yolo", "cardd_det", "images", "test");
const DOC =
  process.env.E2E_DOC ?? path.join(ROOT, "ml-services", "samples", "documents", "clean", "salary_slip_05.pdf");
// The routes need a token. Use a real APPLICANT account (sign up in the app or with curl first):
//   $env:E2E_EMAIL="..."; $env:E2E_PASSWORD="..."
const E2E_EMAIL = process.env.E2E_EMAIL ?? "";
const E2E_PASSWORD = process.env.E2E_PASSWORD ?? "";
let TOKEN = "";
const auth = (): Record<string, string> => ({ Authorization: `Bearer ${TOKEN}` });
const OUT_DIR = process.env.E2E_OUT_DIR ?? path.join(ROOT, "docs", "results");

// Same car, same loan, same salary slip in every case: only the photo (or a stopped service) changes.
// The application values are test inputs chosen by us, not data.
const APPLICATION = {
  loanAmount: 3000000,
  vehicle: { make: "Honda", model: "Civic", year: 2018, mileageKm: 70000 },
  applicantProfile: {
    age: 34,
    employmentType: "SALARIED",
    creditScore: 710,
    activeLoanCount: 1,
    delinquentAccountCount: 0,
    creditHistoryMonths: 48,
  },
};

// Photos were chosen from docs/results/demo_photo_scan.csv (real damage-service output on the CarDD test split).
const CASES: Record<string, { photo: string; description: string }> = {
  "light-damage": { photo: "002138.jpg", description: "photo with 1 minor detection (scan confidence 0.8958)" },
  "heavy-damage": { photo: "001536.jpg", description: "photo with 8 severe-class detections (scan confidence 0.6684)" },
  "service-down": { photo: "002138.jpg", description: "light-damage photo, with one service stopped on purpose before the run" },
};

const SERVICES: [string, number][] = [
  ["damage", 8001], ["documents", 8002], ["default-risk", 8003], ["decision", 8004], ["market", 8005],
];

type Json = any; // eslint-disable-line

async function health(port: number): Promise<string> {
  try {
    const r = await fetch(`http://127.0.0.1:${port}/health`, { signal: AbortSignal.timeout(3000) });
    if (!r.ok) return `DOWN (HTTP ${r.status})`;
    const j: Json = await r.json();
    return `UP ${j.modelVersion ?? j.service ?? ""}`.trim();
  } catch {
    return "DOWN";
  }
}

async function timed(label: string, fn: () => Promise<Response>): Promise<{ status: number; body: Json; ms: number }> {
  const t0 = performance.now();
  const res = await fn();
  const text = await res.text();
  const ms = Math.round(performance.now() - t0);
  let body: Json = null;
  try { body = JSON.parse(text); } catch { body = { raw: text.slice(0, 300) }; }
  console.log(`  ${label}: HTTP ${res.status} in ${ms} ms`);
  return { status: res.status, body, ms };
}

const money = (v: unknown) => (typeof v === "number" ? `PKR ${v.toLocaleString("en-US")}` : "null");

async function main() {
  const name = process.argv[2] ?? "";
  const c = CASES[name];
  if (!c) {
    console.error(`usage: npx ts-node --transpile-only scripts/e2e.ts <${Object.keys(CASES).join(" | ")}>`);
    process.exit(2);
  }
  const photoPath = path.join(PHOTO_DIR, c.photo);
  for (const p of [photoPath, DOC]) if (!fs.existsSync(p)) { console.error(`missing file: ${p}`); process.exit(2); }

  const startedAt = new Date().toISOString();
  console.log(`\n=== case: ${name} (${startedAt})\n    ${c.description}\n    photo ${c.photo}, document ${path.basename(DOC)}`);

  console.log("\nHealth snapshot:");
  const healthRows: [string, number, string][] = [];
  for (const [n, port] of SERVICES) {
    const h = await health(port);
    healthRows.push([n, port, h]);
    console.log(`  ${n.padEnd(13)} ${port}  ${h}`);
  }

  if (name === "service-down" && healthRows.every(([, , h]) => h.startsWith("UP"))) {
    // Guard: a "service-down" record with every service up would be a false result.
    console.error("\nservice-down needs one service stopped first (close its window). All services are UP, so nothing was run or saved.");
    process.exit(3);
  }

  if (!E2E_EMAIL || !E2E_PASSWORD) {
    console.error("set E2E_EMAIL and E2E_PASSWORD (an APPLICANT account) in this terminal first");
    process.exit(2);
  }
  const login = await fetch(`${BASE}/api/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: E2E_EMAIL, password: E2E_PASSWORD }) });
  const loginBody: Json = await login.json().catch(() => null);
  if (!login.ok || !loginBody?.token) { console.error("login failed:", loginBody); process.exit(1); }
  TOKEN = loginBody.token;

  console.log("\nRequests:");
  const create = await timed("create application", () =>
    fetch(`${BASE}/api/applications`, { method: "POST", headers: { "Content-Type": "application/json", ...auth() }, body: JSON.stringify(APPLICATION) }));
  if (create.status !== 201) { console.error(create.body); process.exit(1); }
  const id: string = create.body.id;

  const form = new FormData();
  form.append("photos", new Blob([fs.readFileSync(photoPath)], { type: "image/jpeg" }), c.photo);
  form.append("documents", new Blob([fs.readFileSync(DOC)], { type: "application/pdf" }), path.basename(DOC));
  form.append("documentTypes", "SALARY_SLIP");
  const upload = await timed("upload files", () => fetch(`${BASE}/api/applications/${id}/files`, { method: "POST", headers: auth(), body: form }));
  if (upload.status !== 201) { console.error(upload.body); process.exit(1); }

  const assess = await timed("assess", () => fetch(`${BASE}/api/applications/${id}/assess`, { method: "POST", headers: auth() }));
  if (assess.status !== 200) { console.error(assess.body); process.exit(1); }

  const saved = await timed("read back saved application", () => fetch(`${BASE}/api/applications/${id}`, { headers: auth() }));
  if (saved.status !== 200) { console.error(saved.body); process.exit(1); }

  const app: Json = saved.body;
  const a: Json = app.assessment;
  const meta: Json = a.pipelineMeta;
  const dec: Json = a.decisionResult;
  const val: Json = a.valuationResult;
  const dmg: Json = a.damageResult;
  const doc: Json = a.extractionResult;

  console.log("\nStages (from the saved pipelineMeta):");
  const stageLines: string[] = [];
  for (const [k, s] of Object.entries<Json>(meta.stages)) {
    const line = `${k.padEnd(12)} ${String(s.status).padEnd(8)} attempts ${s.attempts}  ${s.ms ?? "-"} ms  ${s.error ? `${s.error.code}: ${s.error.message}` : ""}${s.note ? ` note: ${s.note}` : ""}`;
    stageLines.push(line);
    console.log("  " + line);
  }
  console.log(`\nResult: status ${app.status} | recommendation ${a.recommendation} | riskScore ${a.riskScore} | confidence ${a.confidence} | needsHumanReview ${a.needsHumanReview}`);
  console.log(`Review reasons: ${meta.reviewReasons.join(", ") || "(none)"}`);
  console.log(`Reasoner: ${dec?.reasoner ?? "n/a"} | humanFinalCheck: ${meta.humanFinalCheck} | backend total ${meta.totalMs} ms`);
  console.log(`Damage: ${dmg?.summary?.damageCount ?? "n/a"} item(s), overall ${dmg?.summary?.overallSeverity ?? "n/a"} | priced from: ${meta.notes.join("; ") || "-"}`);
  console.log(`Valuation: market ${money(val?.marketPrice)}, repair deduction ${money(val?.repairDeduction)}, adjusted ${money(val?.adjustedValue)}, confidence ${val?.confidence ?? "n/a"}`);
  console.log(`Documents: confidence ${doc?.confidence ?? "n/a"}, monthly income ${doc?.extracted?.monthlyIncome?.value ?? "null"}`);
  console.log(`Default risk: probability ${a.defaultScore ?? "n/a"} | loanToValue computed ${meta.loanToValueComputed ?? "null"}`);

  // Save the full response and a summary section.
  fs.mkdirSync(path.join(OUT_DIR, "e2e"), { recursive: true });
  const stamp = startedAt.replace(/[:.]/g, "-");
  const jsonFile = path.join(OUT_DIR, "e2e", `${name}_${stamp}.json`);
  fs.writeFileSync(jsonFile, JSON.stringify({ case: name, startedAt, health: healthRows, clientTimingsMs: { create: create.ms, upload: upload.ms, assess: assess.ms, readBack: saved.ms }, application: app }, null, 2));

  const mdFile = path.join(OUT_DIR, "end_to_end_results.md");
  if (!fs.existsSync(mdFile)) {
    fs.writeFileSync(mdFile, "# End-to-end pipeline runs\n\nEach section is real output printed by `backend/scripts/e2e.ts` on the development laptop, through the backend and all five Python services. These runs show that the pipeline works. They are **not** an accuracy evaluation: one invented application per case, the same car, loan and salary slip every time, only the photo (or a stopped service) changes. The decision text comes from the stub reasoner (no Gemini key), not from a language model. Timings are single runs on one laptop (CPU only), not averages.\n");
  }
  const md = `
## ${name} (${startedAt})

- Case: ${c.description}
- Inputs: loan PKR ${APPLICATION.loanAmount.toLocaleString("en-US")}, Honda Civic 2018, 70,000 km; photo \`${c.photo}\`; document \`${path.basename(DOC)}\` (SALARY_SLIP, synthetic)
- Full response: \`docs/results/e2e/${path.basename(jsonFile)}\`

Health before the run: ${healthRows.map(([n, p, h]) => `${n} ${p} ${h}`).join("; ")}

HTTP timings (ms): create ${create.ms}, upload ${upload.ms}, assess ${assess.ms}, read back ${saved.ms}. Backend pipeline total: ${meta.totalMs} ms.

| Stage | Status | Attempts | ms | Error / note |
|---|---|---:|---:|---|
${Object.entries<Json>(meta.stages).map(([k, s]) => `| ${k} | ${s.status} | ${s.attempts} | ${s.ms ?? "-"} | ${s.error ? `${s.error.code}: ${s.error.message}` : ""}${s.note ? ` ${s.note}` : ""} |`).join("\n")}

| Result | Value |
|---|---|
| Application status | ${app.status} |
| Recommendation | ${a.recommendation ?? "none"} |
| Risk score | ${a.riskScore ?? "none"} |
| Confidence | ${a.confidence ?? "none"} |
| Needs human review | ${a.needsHumanReview} |
| Review reasons | ${meta.reviewReasons.join(", ") || "(none)"} |
| Reasoner | ${dec?.reasoner ?? "n/a"} |
| Damage | ${dmg?.summary?.damageCount ?? "n/a"} item(s), overall ${dmg?.summary?.overallSeverity ?? "n/a"} |
| Valuation | market ${money(val?.marketPrice)}, repair deduction ${money(val?.repairDeduction)} (illustrative costs), adjusted ${money(val?.adjustedValue)}, confidence ${val?.confidence ?? "n/a"} |
| Documents | confidence ${doc?.confidence ?? "n/a"}, monthly income ${doc?.extracted?.monthlyIncome?.value ?? "null"} |
| Default probability | ${a.defaultScore ?? "n/a"} (loanToValue computed ${meta.loanToValueComputed ?? "null"}) |
`;
  fs.appendFileSync(mdFile, md);
  console.log(`\nSaved: ${jsonFile}\nAppended to: ${mdFile}`);
}

main().catch((e) => { console.error("e2e failed:", e); process.exit(1); });

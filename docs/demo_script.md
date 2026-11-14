# OmniRisk: demo script (about 8 minutes)

Every input and expected result below comes from a real run on Fahad's laptop (2026-11-11 to 2026-11-14) with the five real
Python services and the stub reasoner (no Gemini key). The stub text is fixed template text, and the page says so. Results are
deterministic for the same inputs; if a number differs by one point, say what the page shows.

## Before the demo (pre-flight, 3 minutes)
1. `cd C:\Users\mfaha\omnirisk; .\scripts\start-all.ps1` -> six UP lines and "All services healthy."
2. `cd frontend; npm run dev` -> open http://localhost:5173/ and press Ctrl+F5.
3. Decide the queue: it still holds test cases from 2026-11-13/14. For a clean start run
   `cd backend; npx ts-node --transpile-only scripts/clear-test-data.ts --yes` (deletes ALL applications and uploaded files).
4. Photos are in `ml-services\data\yolo\cardd_det\images\test\`, documents in `ml-services\samples\documents\clean\`.
   Click **Fill example values** on the form (Honda Civic 2018, 70,000 km, loan PKR 3,000,000, age 34, salaried, credit score 710,
   1 active loan, 0 delinquent, 48 months history). Leave the document type on "Not sure".

## Scene 1: light damage, routine check (1 min)
Photo `002138.jpg`, document `salary_slip_05.pdf`. Submit.
- Expect: APPROVE, score 21, confidence 0.69, "NEEDS REVIEW: routine check only".
- Point at: the three-step progress; the score table (20.58 + 3 - 3); the box on the scratch; the ILLUSTRATIVE badge on the repair cost; the note that the text is stub template text.
- Say: the system recommends, a human decides. Choose **Approve the loan**, leave the note empty, save -> "confirmed the system's recommendation".

## Scene 2: heavy damage, urgent (1.5 min)
Same form, photo `001536.jpg`. Submit.
- Expect: REVIEW, score 39, confidence 0.67, 8 damage items (severe), repair deduction PKR 222,000 (illustrative); urgent issues listed first.
- Point at: all 8 numbered boxes, the table of detections, the "REVIEW means no automatic decision" line.
- Reviewer: choose **Reject the loan**; the Save button stays disabled until the note has 10 characters; write a note and save.

## Scene 3: a service is down (1.5 min)
Before the scene: stop the market service and check it is down (must print 000):
`Get-NetTCPConnection -LocalPort 8005 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }` then
`curl.exe -s -o NUL -w "%{http_code}" http://localhost:8005/health`. Do NOT run start-all between the stop and the submit.
Photo `002138.jpg`, document `salary_slip_05.pdf`. Submit.
- Expect: REVIEW, score 38, confidence 0.70; Market valuation shows a red "This stage failed" box (`ECONNREFUSED`, after 2 attempts);
  loanToValue is missing in Default risk; the photo says "Not used for pricing".
- Say: a failed service never blocks the request and never invents a result: the case is escalated.
- Afterwards: `.\scripts\start-all.ps1` to bring the market service back.

## Scene 4: no market comparables (1 min)
Form: loan 10,000,000; make `depal`, model `s05`, year 2026, no mileage; age 25; salaried; credit score 0; 0 active loans;
0 delinquent; 0 months history. Photo `images.jpg` (your own), document `salary_slip_06.pdf`.
- Expect: REVIEW, score 59, confidence 0.00, "Market price unavailable" box; no price, no adjusted value, no loan-to-value.
- Say: the cached snapshot has no comparable listings for this car; a missing price never supports an approval.

## Scene 5: a clean REJECT (1 min)
Form: Honda Civic 2018, 70,000 km, loan PKR 4,650,000; age 34; salaried; credit score 300; 3 active loans; 3 delinquent; 0 months history.
Photo `images.jpg`, document `salary_slip_05.pdf`.
- Expect: REJECT, score 100 (raw sum 103.98, the table shows the cap), default probability 45.5%, band HIGH, routine check only.
- Say: these inputs came from probing the real default-risk model (`docs/results/reject_probe.csv`: 432 profiles, probabilities 0.0889 to 0.4826).
  Even a REJECT waits for a human. Choose **Reject the loan**, empty note -> "confirmed".

## Scene 6: a loan far above the car's value (30 s)
Same Civic form with loan PKR 30,000,000; photo `001131.jpg`, document `salary_slip_03.png`.
- Expect: REVIEW, score 68, confidence 0.59; Default risk "This stage was skipped: loanToValue 5.8434 is above 2".
- Say: the risk model is not run outside its accepted input range; the case goes to a human with the reason stated.

## Close with the queue (30 s)
Open **Reviewer queue**: urgent cases first, routine checks after; "All applications" shows the decisions.

## If something goes wrong
- A page says "Service down": run `.\scripts\start-all.ps1` and press Try again.
- A service shows DOWN after start: look at its window (`omnirisk-<name>`) for the error.
- A run shows a stage `ok` that you stopped: you ran start-all in between; stop it again and recheck with curl (must print 000).
- Stuck PowerShell windows: `.\scripts\start-all.ps1 -Stop`.

## Questions a marker may ask (answers from the project's own results)
- **Accuracy?** Default model: test ROC-AUC 0.6222 (95% interval 0.6155 to 0.6291); accuracy 78.30% against 78.29% for "always predict no default": it ranks risk, it does not beat the baseline on accuracy. Damage detector: mAP50 0.706, mAP50-95 0.555, precision 0.630, recall 0.608 on the CarDD test split (no single accuracy).
- **Why a human check on everything?** The model is weak and trained on another market's approved loans; the system recommends and a person decides (contract 0.7, `HUMAN_FINAL_CHECK`).
- **Is Gemini used?** Not yet tested: the text on the pages is stub template text and is labelled so. The score and recommendation always come from fixed rules, not from a language model.
- **Where does the detector fail?** It misses damage (recall 0.608): on my own photo it kept only a flat-tyre box next to obvious fender damage (`docs/results/` and PROJECT_STATUS section 8). The reviewer sees the boxes next to the photo.
- **Are the repair costs real?** No: 18 illustrative placeholders, labelled so on every page.
- **Are the prices real?** Asking prices from one cached marketplace snapshot (2026-10-29), not sale prices; no live scraping.
- **Were the documents real?** The extraction was tested on synthetic documents only; the report states it as a test of the mechanism.
- **Why is severity so often "severe"?** Overall severity is the maximum over boxes; 255 of 374 test photos read severe (`docs/results/demo_photo_scan.csv`).
- **Fairness?** Age carries about 12% of the default model's SHAP importance; the page shows the applicant inputs so a reviewer can see what the model used.

# ClearLeaf OCR repair and internal-browser retest

The repaired **local test build** is running at http://127.0.0.1:8501 from `work/pipeline-repair-20261120/review-candidate`, using isolated synthetic test data. The root launcher/source and its 13 saved referrals have not been promoted or reprocessed. Default-on intake-v2 guidance and the existing model weights remain in use.

## Changes

- Select the existing checksum-verified bundled RapidOCR reader by default. Render scanned PDFs at a bounded 300 dpi. Retain the original source and coordinates.
- Independently read patient identity and numeric doses with Tesseract. Withhold disputed, low-quality, malformed or fallback-only critical readings and require original-image verification. Never substitute `@`, `Q`, `O` or digits to guess a value. Agreement is a recognition check, not proof of clinical correctness.
- Preserve rejected readings, original evidence, source navigation and correction provenance. Both deterministic and model-assisted extraction apply the same guard; a model cannot bypass it. Duplicate identical issues appear once.
- Recognize known report headings with missing spaces without changing source text; lab and procedure findings retain their correct categories. Document headings cannot become clinical report-inventory facts.
- Refresh older OCR pages on explicit reprocessing and invalidate affected extraction/review caches. Release launcher templates use the same automatic OCR selection.

## Verified

**265 automated tests passed**, including real scans, decimal/unit disagreements, high-confidence malformed readings, fallback behavior, source roles, dates, identity safeguards, correction provenance, cache refresh, recovery and existing workflow tests. Nested Markdown/Python resources validated from a fresh disposable staged source: schema 6, 70 fields, 640 model-facing words. See `all-tests-final.txt` and `packaged-validation-final.json`.

Actual internal-browser checks covered all three scan uploads and processing, the original ECG development copy, the normal referral, family history versus active problems, medication currentness, keyboard Source navigation, original-image/fullscreen viewing, staff correction and mouse Save, source-linked summary and required-only information-request download. Ambiguous-date controls produced explicit issues; DMY reassessment restored the correct date without another model call. At 433×881 and 433×441, the page had no horizontal overflow and Save remained in bounds and clickable. Temporary viewport overrides were reset. Native 200% browser zoom was not verified because that control is not exposed in the internal browser.

| Known scan | Result |
|---|---|
| RP-07 | Primary OCR reads RP07; independent reader disagrees, so it is withheld. Original-image inspection and an explicit synthetic staff correction saved RP07, preserving the rejected reading and note. |
| RP-09 | Primary OCR reads RP09; independent reader disagrees, so the accepted ID remains empty with a required source-review issue. The laboratory result remains `4.2 mmol/L`. |
| RP-17 | `Example D 0.05 mg, documented 2026-10-17` is recovered exactly; procedure findings retain their role. |

Six saved synthetic cases were rechecked on the final code. The ECG retained normalized DOB 1944-12-22, one combined address, separate requesting/reporting clinicians, report dates and diagnostic findings; its only required issue is the missing referral request. Its 83-second fresh model run used the existing single repair allowance. Other fresh synthetic model retests took approximately 6–15 seconds; the dose repeat used a cache hit. These are diagnostic timings, not a new performance comparison. Raw results, metadata and prior failures are retained.

## Cleanup and preservation

Removed obsolete generated test workspaces, rebuildable caches, duplicate disposable staging copies and the unused legacy referral icon after checking runtime/build/test references and constraining resolved deletion paths to this workspace. The initial cleanup inventory covered about 183 MiB; regenerated caches and later staging were also cleared. Kept the current runtime, saved referrals and originals, model assets, build dependencies, maintenance tools, frozen fixtures, raw comparison outputs and immutable source comparators. See the cleanup scripts and JSON records in this folder.

All **13 original saved cases and the office policy** were hash-checked unchanged. Only ClearLeaf's app on 8501 and local model on 11435 remain listening among its configured app/model/preview ports; the old preview port 8517 is closed.

## Scope and remaining release gate

These known scans are development regressions, not unseen validation. No fresh frozen 18-packet comparison or new 25% performance gate was run, and no broader release acceptance is claimed. The production/root source, previous formal comparison and saved failed ECG remain unchanged. Disputed readings intentionally still require source confirmation. OCR agreement cannot guarantee that a character or a clinical statement is correct.

Rendering choices were informed by the official Tesseract image-quality guidance (`https://tesseract-ocr.github.io/tessdoc/ImproveQuality.html`, development artifact); the outcomes above are measured local results.

# Long-report extraction repair — 20 November 2026

The normal local app now uses **4,096 output tokens**, the existing **8,192-token context**, and default-on intake guidance. Model weights, seed, decoding and SQLite tables are unchanged.

Source sections target 2,000 units (characters plus 30 per original line), with at most 24 lines. Label/value blocks stay together when they fit. A single indivisible line retains the existing 2,400-character cap. Original page/line numbering and evidence are preserved. Known labelled blocks are handled directly; the model reads the remaining lines. Its context no longer presents labels for source lines omitted from that request.

A real length-limit response is discarded and its source section split at block boundaries, with original-line boundaries as a fallback. Splitting stops after three levels or an indivisible line. Structural and citation failures retain one repair attempt per section. Persistent failure prevents a successful result or cache entry. Directly processed lines and successful leaf sections each count once toward complete coverage. Missing-information placeholders are omitted before citation checks; every accepted fact still needs valid source evidence.

The speech assessment also exposed source-layout problems. Specific assessment titles and headings now keep findings, background, clinical indication, goals and planned therapy distinct. Wrapped report metadata remains complete. Nonpatient boilerplate, facility information, report references and reporting roles stay outside patient facts. A continuation-page surname/initial header is treated as an alias only when the prior full name and exact local identifier agree within the same document. Different names, initials or identifiers retain the existing identity safeguards. Source aliases and originals remain inspectable.

## Validation

All **315 automated tests** passed in the isolated candidate and again in the promoted root app. Tests cover smaller sections, preserved block boundaries and numbering, bounded length recovery, unchanged structural repair limits, rejected bad citations, exact coverage, failed-later-section protection, OCR safeguards, matching/mismatching continuation headers, complete assessment sections, cache/review fingerprints and packaged resources.

The final local-model regression run passed the original failed two-page assessment and three three-page laboratory, imaging and clinic reports, each with 48 designated clinical entries. It also passed a separate recovery probe: only the first real model response was deliberately limited to 16 tokens, Ollama returned `length`, and production splitting recovered all expected facts and coverage with subsequent calls using 4,096 tokens. Normal report runs did not use that artificial limit. Exact original evidence, required issues, clinical content, field roles, classification, no false-ready results and full coverage were checked.

Earlier failed iterations and raw replies remain under `work/long-report-20261120/validation*`. They exposed the heading, alias and context problems described above. The final run is a targeted regression replay after development fixes, **not an unseen benchmark or an unchanged-configuration speed comparison**. Fixtures, expectations and implementation hashes are retained. These checks do not guarantee extraction accuracy on every future report.

The internal browser verified the assessment's identity, DOB, combined address, findings, report-only state, ambiguous-date issues and keyboard source navigation to the original findings. The promoted app remains at http://127.0.0.1:8501/. Release metadata and nested guidance/helper resources were validated without overwriting old releases.

## Saved case and default

Only the failed speech-assessment case was reprocessed. Its 85 source lines across two pages are fully covered. Its recognised labelled content now needs no redundant model generation, and its identity and findings are available for review. All 14 other saved case rows, every original file and the office policy were verified unchanged. The old processing failure is retained in history and a pre-upgrade snapshot; source/data backups are in the work folder.

The case still requires the referral request and explicit date-order review for examination/issue date `01/12/2026`. This is a successful partial review, not a referral-ready case. Existing historical reviews require an explicit recheck under the new implementation. The isolated test server is closed after verification; the normal app and its existing local model remain available on loopback ports 8501 and 11435.

Evidence: `validation-v5/summary.json`, `suite-v5.txt`, `default-suite.txt`, `package-final.json`, `promoted-files.json`, `default-verification.json`, `saved-assessment-after.json`, and `before-promotion-{source,data}.zip` under `work/long-report-20261120/`.

## Default rollout

The root app was updated only after the passing candidate tests, report checks and internal-browser source verification. All 315 tests passed again in the promoted root app. The saved speech assessment now contains Helen Laura King, DOB 1960-05-26, local ID 843752, the complete patient address, background and assessment findings. All 85 original lines are covered. Its labelled structure is fully handled directly, with zero redundant model calls. It remains a supporting-only case: examination/issue date 01/12/2026 needs an explicit date-order choice, and the referral request is missing. This is a completed processing result with unresolved administrative items.

All 15 saved cases remain. Only this failed assessment case was refreshed; the other 14 rows, all original files and office policy are unchanged. The earlier failure and upgrade snapshot remain in history. Backups are `work/long-report-20261120/before-promotion-data.zip` and `before-promotion-source.zip`. Final evidence includes `validation-v5/summary.json`, `suite-v5.txt`, `default-suite.txt`, `package-final.json`, `default-verification.json` and `default-assessment-verified.jpg`. The isolated 8517 test server was closed; the normal app remains on loopback 8501 with the local model on 11435.

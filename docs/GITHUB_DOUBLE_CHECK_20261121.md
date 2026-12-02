# GitHub source double-check — 21 November 2026

Checked the prepared `ClearLeaf-GitHub` folder against the current development app and tested a fresh extraction of `ClearLeaf-GitHub-Source.zip`. The worked-on application updates are present. No missing functional update was found. One unused legacy icon was left in the distribution; it was moved to a development backup and removed from the source package and refreshed ZIP.

## Verified updates

| Update | Evidence checked |
| --- | --- |
| All current application code and resources | `app.py`, all 30 runtime files (including nested Markdown/Python guidance), current CSS/logo, examples, requirements, tests and Streamlit configuration match the development source byte for byte. The source-only downloader/installer tests and quick-start example are retained in addition. |
| Guidance on by default | Both the resource loader's default and the launcher select intake-v2. The installation check loads the assembled 521-word guidance and validates the complete bundle. |
| Expanded intake fields and historical handling | Schema 6 and all 70 fields are present, including consultation question, language, interpreter need and patient expectations. Tests cover optional defaults, historical records, source evidence and corrections. |
| Longer-report processing | 4,096 output tokens, 8,192-token request context, 2,000 source-unit sections, a 24-line cap and bounded splitting are present. Fifteen splitting regressions passed, including truncated replies, the single repair allowance, source coverage and failed-child handling. |
| Classification, layout and role repair | The shared parser is `source-layout-v9.1-documented-patient-context`. Forty-eight pipeline-repair tests passed, covering the failed ECG fixture, vertical/wrapped/compound labels, report roles, date roles, supporting-only cases and identity safeguards. |
| Scan reliability and warning links | OCR version `ocr-v4.4-oriented-region-recovery` is present. Twenty-three numeric/scan tests and 26 recall-repair tests passed, including actual scan fixtures, disagreements, independent crop evidence, uncertain boundaries and orientation. |
| Latest review repairs | All 31 scope-audit tests passed: report continuation/finality/withdrawal, combined matching notes, stale date rejection, retained processing provenance, interpreter-subject context, field-linked warnings and summary coverage. |
| Medication, negatives, required reports and deterministic summaries | All 26 intake-bundle tests passed. Individual-entry dates cannot establish medication-list reconciliation; mixed statements retain their positive information; report issue dates do not refresh investigation age. |
| Copying, progress, recovery and saving | Five workspace tests cover all-group copying, sources/corrections, progress/retries and failed states. Draft recovery, stale saves, history, corrections and Trash tests are included in the full passing suite. |
| Installation and OCR assets | Setup calls the new local, checksum-verifying OCR installer before its installation check. The launcher selects automatic OCR. Three pinned models loaded successfully from the extracted package; source installation tests preserve unrelated files and reject invalid assets. |
| Existing model distribution | The model lock, original manifest/template, downloader, prerequisite installer and licensing files retain their pre-sync hashes. No GGUF weights were added to the source archive. Eleven downloader tests, one model-store test and four OCR-installation tests passed. |
| Documentation and package integrity | Current/historical evaluation results remain distinguished. The changelog, installation/workbench guidance, validation notes, source manifest and ZIP include the updates. Published local Markdown links resolve; generated environments, referral storage, runtime `vendor`, caches and secrets are excluded from the ZIP. |

## Repeated checks

- Fresh ZIP extraction: **407 passed, zero failures/errors/skips**, in 42.88 seconds.
- Installation check: local OCR assets, Tesseract English data, bundle loading, synthetic baseline extraction and draft persistence passed.
- Windows prerequisite tests: passed with installation actions mocked.
- PowerShell setup/launcher syntax: passed.
- Source and archive: every published file and the manifest were checked by SHA-256. After the icon/documentation-only cleanup, the archive was refreshed and verified again; application code and test bytes did not change.

Machine-readable evidence is in [the double-check receipt](../research/github-doublecheck-20261121.json). Detailed logs and the previous source snapshot remain in `work/github-doublecheck-20261121` in the development workspace. Earlier package verification is in [VALIDATION.md](../VALIDATION.md).

This was a local source/package verification. No remote GitHub commit or push, separate clean-PC installation, new model-accuracy benchmark or native 200% zoom test was performed. The existing synthetic evaluation limits remain in [MODEL_CARD.md](../MODEL_CARD.md).

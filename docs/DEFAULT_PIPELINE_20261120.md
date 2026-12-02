# ClearLeaf default pipeline — 20 November 2026

The validated runtime is now the normal application in the project root. Open **Launch Clear Leaf.cmd**, or use the running local app at http://127.0.0.1:8501/. The internal browser is open on the reprocessed ECG. The separate older release folders were not overwritten.

## What changed

Schema 6 retains the 70 intake fields. Shared source analysis distinguishes referral requests, notes and supporting reports, keeps complete wrapped values and report roles separate, and validates field types and evidence. Dates use explicit office/document order and retain original evidence. Report-only cases stay partial and require the referral request.

Offline OCR uses the bundled, checksum-verified RapidOCR assets with independent Tesseract readings. Disputed identifiers and numeric values stay unverified. Letter-word spacing can follow the independent reading only when the characters match exactly; original readings remain in metadata. No digit/lookalike replacement or model OCR correction was added.

Default-on intake-v2 guidance now has 440 model-facing words. Model source JSON is compact without changing its values. Completely labelled source blocks are extracted directly because model candidates from those blocks are always replaced by the same deterministic facts. Unclassified passages can still use the model. Guidance remains enabled; this is a pipeline optimization, not a change of weights or decoding. The deterministic engine remains selectable.

## Fresh validation

Four independently authored 18-packet sets were frozen before their respective inference runs. Every set contains four referral/clinic-note packets, four ECG packets, two laboratory packets, two imaging packets, two pathology/procedure packets and four mixed/source-quality packets, including three scans. Each packet ran once per condition with alternating order, isolated outputs, unchanged weights and the existing repair allowance. Failed runs, keys, hashes and raw replies remain under `work/promotion-20261120/`.

| Round | Outcome |
|---|---|
| A | no_wrong_or_unsupported_facts |
| B | warm_time |
| C | warm_time |
| D | Passed all gates |

A exposed a joined OCR word. B and C passed accuracy but missed the speed gate. The spacing fix, source-input compaction, shorter equivalent guidance and redundant-call removal were separately regression-tested before later fresh runs. Earlier sets were not relabelled as unseen validation.

Final fresh set D:

| Measure | Reference | New default |
|---|---:|---:|
| Accepted supported facts recovered | 89/134 | 124/134 |
| Accepted-fact precision | 94.7% | 100.0% |
| Accepted-fact recall | 66.4% | 92.5% |
| Shared 66-field recall | 65.1% | 92.2% |
| Four added fields, designated facts | 5/5 | 5/5 |
| Median warmed whole-pipeline time | 6.521s | 0.071s |

The final run had no incorrect accepted facts, accepted wrong-patient clinical content, false-ready cases, missed designated required issues, metadata/date errors or document-classification errors. It passed all frozen promotion gates. **Ten expected facts were not accepted**: these include a missed narrative patient name and clinical information held until identity is established, plus disputed scanned identifiers/dates/doses. This is a small synthetic validation, not a claim of perfect accuracy on future referrals.

Five candidate packets called the model; thirteen were completely covered by recognized source blocks. Raw model replies and scores are recorded separately. Raw-model recall across the complete corpus is not a direct model-quality comparison when thirteen packets intentionally make no model call. The timing improvement describes the complete pipeline on this mix, not faster neural inference.

## Automated and browser checks

The initial promoted root application passed **270 tests**; the final parser update passed **292 tests**. A fresh staged source validated schema 6, 70 fields, nested Markdown/Python resources and the current bundle/review digests. See `default-suite.txt`, `default-package.json` and `promoted-files.json` in the work folder.

The internal browser verified the default app using original saved data: correct ECG identity, DOB 1944-12-22, one patient address, separate requesting/reporting clinicians and report dates, source navigation by keyboard, preserved age evidence, supporting-only status and the referral-request requirement. An older saved review remained readable, explicitly historical and protected from current saving until rechecked. At a 433-pixel viewport the page had no horizontal overflow and the action controls remained reachable; the viewport was restored afterward. Native 200% zoom was not verified: the native display-control connection stalled, so no native zoom claim is made. Earlier isolated browser checks cover scan uploads, staff corrections, mouse saving, date-order reassessment and required-only exports.

## Saved data and recovery

All 13 original saved cases remain. Only the failed ECG case was updated. The other 12 case rows, office policy, original document bytes and SQLite table version were verified unchanged. The earlier ECG review is retained in an upgrade snapshot event, a standalone JSON snapshot, the existing event history and the database/originals backup.

Opening the new app while a background ECG recheck was running caused startup recovery to interrupt its save. The completed extraction was already cached. The normal browser recovery control saved that cached extraction with **one cache hit and zero further model calls**. The interrupted job was retained rather than overwritten. The final saved ECG has only `missing_referral_request` required and is not referral-ready.

Backups: `work/promotion-20261120/before-default-source.zip` and `before-default-data.zip`. The default service uses root `data/` and the original `clinic_policy.json`; the former preview/test data was not merged. App/model ports are 8501/11435 on loopback; the old 8517 preview is closed.

## Follow-up fresh validation and final default

A source-heading bug treated the sentence “This clinic note concerns …” as a heading, which skipped its patient name. The shared parser now recognizes complete title forms and keeps narrative clinic-note/report sentences available to extraction. The parser is version `source-layout-v5`; cache and review fingerprints change automatically. Twenty-two title/sentence regression cases were added. The known failed example was used only for development.

The remaining narrative-name issue from round D is resolved below. A fifth, freshly authored 18-packet set E was frozen before inference, including complete 70-field keys, required-issue and document-metadata keys, three scans, source hashes and the explicit narrative-context gate. Each packet ran once per condition in alternating order against the immutable original pre-fix reference; all outputs and earlier failures were retained. The new default passed every gate:

| Measure | Original reference | Final default |
|---|---:|---:|
| Correct accepted facts | 89/138 | 134/138 |
| Accepted-fact precision | 96.7% | 100.0% |
| Accepted-fact recall | 64.5% | 97.1% |
| Shared 66-field recall | 63.2% | 97.0% |
| Added-field designated facts | 5/5 | 5/5 |
| Median warmed pipeline time | 6.075s | 0.115s |

No accepted wrong-role, unsupported or wrong-patient facts, false-ready cases, missed designated required issues, date/metadata mistakes or classification mistakes occurred. Both narrative-context packets recovered every designated fact. Four expected scan facts were withheld for source review, rather than accepted as verified. This small synthetic set does not establish general clinical accuracy. Raw model scores remain separate; most fully labelled packets skip inference, so whole-corpus raw-model recall and pipeline timing are not neural-model quality/speed claims.

The final installed root runtime passed **292 tests in 39.68 seconds**. A fresh staged source package validated the nested resources, schema 6, 70 fields and matching digests. Evidence is in `work/goal-review-20261120/`: `comparison-e/summary.json`, frozen `fresh-e/`, `default-suite-e.txt`, `default-package-e.json`, `before-e-data.zip`, `before-e-source.zip` and `before-e-state.json`. The previous D result remains preserved as well as the original schema-5 result.

The internal browser verified the fixed narrative name with source line 2, historical/hypothetical wording, family history and a stopped medication. The normal default app was restarted after its checks passed; only the previously failed ECG was explicitly rechecked through its browser control. Saved-data verification covers all 13 cases, all originals and the office policy. Earlier isolated browser checks cover scan uploads, corrections, saving, date controls, export, recovery and narrow-screen layout. Native 200% zoom remains unverified as described above.

Default-on guidance, model weights and decoding remain unchanged. Disputed OCR values still require original-source confirmation. Existing release distributions and model/training files remain preserved. No sending, triage, scheduling, EHR integration or training was added.

The isolated internal-browser test recovered Fictional Greta Bay from the narrative clinic-note sentence, linked it to page 1 line 2 through keyboard Source navigation, and retained hypothetical investigation wording, family history and the stopped medication. The root app passed all 292 tests after installation; a new staged runtime verified nested guidance/helper resources and review digest `d8b50fa39e2499ad6cb48b72db5d5ce1645c3d13f6fa7573738954f04f12327a`. Evidence is in `work/goal-review-20261120/` (`comparison-e/summary.json`, `default-suite-e.txt`, `default-package-e.json`, saved-data verification and backups).

This is a bounded synthetic evaluation, not a guarantee on unseen documents. Four expected scan values remain withheld for source review: identifiers and a numeric result/dose. No guessed numeric corrections were accepted. The earlier narrative-name omission is no longer an outstanding defect.

The final ECG recheck completed through the initialized default app with two model calls and no processing error. It retained the correct identity, single address, requesting/reporting roles, report dates and diagnostic findings; absent referral facts stayed unestablished. Its only required issue is `missing_referral_request`. All 12 other case rows, all original files, office policy and SQLite table version are unchanged, and the prior default review remains in event history. New backups are `work/goal-review-20261120/before-e-data.zip` and `before-e-source.zip`. The isolated browser test server was closed; the default app remains on 8501 and its offline model on 11435.

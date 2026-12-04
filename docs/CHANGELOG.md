# ClearLeaf changelog

## 2026-12-03

### Model changed from tuned Qwen3 8B to tuned Qwen3 1.7B

- The app's default model is now `clearleaf-qwen3-1.7b:q8` (1.8 GB, was 5.0 GB), with thinking off and the short prompt as defaults.
- Rules plus the tuned 1.7B score 221 of 242 details right and 0 wrong on the 25 text test referrals. The 8B was not scored on this test.
- New rule: a street address directly under a letter's "RE:" line is the patient's address.
- Removed the 8B training, comparison, hardware-benchmark and release code, its tests, write-ups, run records, packaged release and published copies.
- Details: [model change](MODEL_CHANGE_8B_TO_1.7B.md).

## 2026-12-02

Test counts in the 23 November and 2 December entries (545 and 565) were run from the prepared GitHub source folder; this working folder's own suite passed 549 tests on 2 December.

### Documentation: rules first, lighter on the AI

- Added [rules first, AI second](RULES_FIRST_20261202.md): the order of work, what improved, the settings list, and what is not measured. README, architecture, workbench, offline and pilot notes now describe the rules-first order and the "Rules only, no AI" choice.
- **Less work for the model, counted in text and not in time:** on the 25 fictional text referrals the non-blank lines left for the model went from 162 to 146 of 749 with the 2 December rule fixes (the 23 November count, made a different way, went from 333 to 113 of 689). Rules alone fill 198 of 242 scored details with no model or graphics card. No timing or graphics-card usage measurement was made; the model file and its memory need are unchanged.

### Rule fixes from memo-style referrals, hospital records and fax forms

- **Value boundaries:** in a form that stacks each label above its value, a value now stops at the next label even when the label is unknown ("Date / Shift"); a section heading under a signature is never taken as the practice name.
- **Memo-style referrals:** "From", "To", "Subject", "Hospital" and "Patient (MRN)" on their own line are read as labels; "Dr Name, Role, Specialty" gives the doctor and the specialty; a short form ("Dr A. Fraser") beside the full name is recorded as a detail, not a second value. On an internal memo the letterhead phone and fax are the referrer's.
- **Details in sentences:** brackets straight after the labelled patient's name ("(MRN 959704, DOB 23/10/1962)") are read; "Working diagnosis:" fills active problems and its ICD-10 code; a letter's request sentence gives the priority; patient expectations keeps only the sentences about the patient.
- **Hospital records:** "Examination", "Bloods:" and "Imaging:" sections fill the report fields; on a test report "Examination" still names the test.
- **Packed lines:** "Pt: SURNAME, First   DOB ...   Ph ..." is split into its details; "From: Dr X, Practice" gives the doctor and practice; a phone and fax pair is the referrer's only directly under the sender's line; two labelled values on one line are read instead of being refused as an ambiguous layout, while a true label-row/value-row layout is still refused.
- **Scan double-check (`ocr-v4.6`):** the full stop or colon ending "Medical Record No.:" is part of the label; a date of birth is compared without its "(Age N)" suffix; a trailing full stop or a space inside a number in the second reading is not a disagreement. A different digit still is.
- **Rules-only check on the 25 fictional text referrals:** 162 right / 0 wrong / 80 blank on 23 November, 198 / 0 / 44 now, using a new scoring script and the same answer key. The rules were developed against these files, so this is a progress check, not an independent accuracy figure.

### Rules first, AI fills blanks only

- A field the rules already read in a document is no longer added to or contradicted by the model's reading from another line. Patient name, date of birth and patient number remain open to a second reading so wrong-patient and mixed-patient pages are still raised. Fields passed over are recorded in `document_details` (`ai_passed_over_fields`) and are not listed as withheld values.
- Known effect: a list field the rules partly read (medications, history, allergies) is not extended by the model. `REFERRAL_AI_BLANKS_ONLY=0` restores the earlier behaviour. The model's instructions and the lines it is shown are unchanged, so processing time is unchanged.
- **565 Python tests passed** from this source folder with the packaged OCR assets installed. Not run with the real model; no accuracy measurement. `ClearLeaf-GitHub-Source.zip` was rebuilt and verified from a fresh extraction. No GitHub commit or push was made.

## 2026-11-23

### Reading, model-check and review-screen improvements

Plain-language list: [improvements, 23 November 2026](IMPROVEMENTS_20261123.md).

- **Rules:** referrals are recognised from their contents when untitled (two or more signs; reply letters excluded); reason for referral read from request sentences; sign-off block read for referrer details; shared label variations in `referral_bot/labels.json`; dotted and dashed dates; fax "To: Clinic (Specialty)"; family/carer numbers kept out of referrer fields; several misreadings fixed.
- **OCR:** layout step restores reading order and pairs labels with values; typed pages with only a small image keep their typed text.
- **Model step:** rules win on lines they already read; stricter grounding of model values (whole words and numbers in the cited line, complete phone numbers, no label conflicts, negation guard); a value cited to a blank line is dropped instead of failing the document; fully covered sections are not sent to the model; other models are unloaded before processing and a warning is shown when the model is not fully on the graphics card. Whole-page reading, the short prompt and the thinking override are optional switches, off by default.
- **Review screen:** summary card with next step and required-details progress; source line and status under each field; grouped queue with file names for untitled cases; one filled main button; plain field names, statuses and failure messages with "Try again"; readable locked fields and stronger contrast.
- **Checklist:** the default `clinic_policy.json` is now `pilot-admin-v3-baseline`, adding relevant history, medications and allergies to the required list (removable in Setup). `examples/complete/document-1.txt` was updated to match.
- **Run records:** each processed case writes a summary and details to the local `run-results/` folder, which `.gitignore` now excludes.
- **545 Python tests passed**, with no failures or skips, run from this source folder after installing the packaged OCR assets with `scripts/install_ocr.py`. Without those assets, three OCR tests skip and one fails, as it does on any copy where setup has not run.
- Rules-only check on 25 new fictional text referrals: 76 right / 15 wrong / 151 blank before, 162 / 0 / 80 after. The rules were developed against these files, so this is a progress check, not an independent accuracy figure. Those 25 files are not included in this source folder.
- Not changed: model weights, `model-lock.json`, setup and launcher scripts, licensing files. No new model accuracy benchmark, clean-PC install or clinical validation was performed. This updates the prepared local source folder; no GitHub commit or push was made. `ClearLeaf-GitHub-Source.zip` was rebuilt from this folder's manifest and verified from a fresh extraction with `scripts/verify_source.py`; the test suite was not rerun from the extracted copy.

## 2026-11-21

### Updated GitHub source package

- Brought the prepared `ClearLeaf-GitHub` folder up to date with the installed app: schema 6, 70 fields, default-on intake-v2 instructions, 4,096-token output, smaller sections, bounded splitting, report/date/role checks, OCR safeguards, copy/export, history and recovery.
- Included nested Markdown/Python bundle resources, current regression tests, offline evaluation helpers and synthetic reference rows. Preserved the source package's exact tuned-model download lock, template, installer prerequisites and licensing files.
- Added checksum-verified local installation of the packaged RapidOCR assets. Setup checks the bundle and OCR loading; the launcher uses automatic OCR and enables intake-v2 instead of forcing the older Tesseract-only path.
- Updated README, installation/workbench guidance, model card, validation notes, changelog and source checksums. Kept earlier metrics as historical results and included current scored summaries without referral storage or raw deployment backups.
- **407 Python tests passed**, with no skips, after configuring the existing Tesseract prerequisite. The earlier missing-prerequisite attempt was retained. Installation/baseline checks and mocked Windows prerequisite tests passed; no clean-PC install or new accuracy benchmark was claimed.
- Backed up the previous source and refreshed the source ZIP. This updates the prepared local source package; no GitHub commit or push was performed. The running app, saved cases and office policy were not changed by this synchronization.

## 2026-11-20

This entry consolidates today's implementation, local rollout and evaluation work. **Installed** means the normal local app was updated. **Candidate only** means the work remains isolated and has not replaced that app. Individual reports retain the earlier attempts, measurements and limitations.

### Installed: scope audit and remaining review repairs

- Audited the earlier intake, parsing, OCR, long-report, summary, history and workbench improvements. Kept the installed precision/recall repair and default-on guidance.
- Fixed vertical report status/date metadata and report sections that continue across pages. Joined headings share the source classifier; ordinary narrative report mentions cannot satisfy supplied-content checks. Withdrawn reports remain blocked when staff confirm a continuation page.
- Recognized explicitly patient-matched clinic-note sections inside combined referral PDFs without relaxing wrong/mixed-patient safeguards.
- Prevented date-order changes from making historical extraction current. Preserved original engine, prompt, model, settings and coverage metadata during model-free reassessment.
- Linked OCR recovery/disagreement warnings to accepted and withheld fields even at high recognition scores. Added page warnings/coverage and medication/report overview details to deterministic summaries.
- Extracted explicitly documented patient interpreter requests from accommodations while excluding family, other-person, staff and hypothetical requests. Preferred language and expectations remain uninferred.
- **391 tests passed**, including 31 audit regressions. The full suite also passed after installation (40.93 seconds). Final source passed the failed assessment, three other long reports, actual-model split recovery and nested-resource checks. Verified repaired behavior in the internal browser with isolated synthetic PDFs, then checked default-app startup, the selected model and historical save/copy protection.
- A fresh comparison of the remaining 25 synthetic packets (seven scans) scored **100% precision and 96.7% recall in both builds**, with no processing failures, false-ready cases or missed designated issues. This shows no shared-field accuracy increase on that sample. A later interpreter-context guard was checked by a separately labelled regression replay; earlier 93.6% results use different packets.
- Backed up the idle default app, installed eight verified files and restarted localhost:8501. Verified that all **15 saved cases**, every database table, original files and office policy were unchanged; no saved case was automatically reprocessed. Historical reviews require explicit reprocessing before current saving.
- Confirmed that installed source and bundle/review fingerprints match the evaluated final version. Schema 6, all 70 fields, default-on intake-v2 guidance, the 4,096-token output allowance, 8,192-token context and model weights remain unchanged. Closed the isolated preview on port 8503 while retaining the default app and local model server.
- Retained rollback backups and final installation verification in `work/scope-audit-20261120/promotion/`. Native 200% zoom remains unverified; uncertain OCR readings and unresolved patient-identity conflicts still require staff review.

Details and evidence: [scope audit and evaluation](SCOPE_AUDIT_20261120.md).

### Installed after user request: recall repair

- Installed the previously isolated recall repair into the normal local app after the user explicitly requested it despite the reported unmet recall/native-zoom gates. The original acceptance results remain unchanged; this rollout does not mark those gates passed.
- Promoted the verified decorated-heading classification, bounded OCR-region recovery, uncertain-text boundaries and orientation-order fixes, together with their instructions and tests. Default-on guidance and the 4,096-token output limit remain enabled; model weights and decoding are unchanged.
- The installed root app passed **360 tests**. Fresh staged resources validated all 70 fields and the matching instruction/review digests. Internal-browser startup and historical-review save protection were checked.
- Backed up replaced source files and the SQLite database before installation. Existing saved referrals, originals and policy were retained without automatic reprocessing; old reviews require an explicit recheck.
- The earlier fresh synthetic scores remain **100% precision and 93.6% recall**. Remaining OCR misses and identity withholding still apply; native 200% zoom remains unverified.

Rollout evidence and rollback backups: `work/recall-repair-v2-20261120/requested-promotion/`. The original candidate-only evaluation below describes the decision before this later user-requested installation.

### Installed: offline intake guidance and review bundle

- Added a fixed Markdown-and-Python intake bundle with extraction instructions, fictional examples, research references, deterministic review/summary helpers and an offline resource validator. Resources load in a fixed order with an 800-word model-facing cap; uploaded documents cannot select scripts or execute commands.
- Initially advanced clinical result schema 4 → 5 and intake coverage from 66 → 70 fields. Added separate consultation question, preferred language, interpreter need and documented patient expectations; these are optional unless office policy explicitly requires them.
- Preserved family-member, historical, hypothetical and negated context. Distinguished unknown information from explicit negatives and retained mixed positive/negative statements.
- Retained medication changes, doses, dates and source links. List freshness requires an explicit review/reconciliation date or scoped staff confirmation, not the date on one medication entry.
- Added report status/finality checks, separate investigation and issue dates, patient-match assessment, source-quality warnings and optional final-report requirements. Cancelled or withdrawn reports cannot satisfy usable-report requirements.
- Added source-linked deterministic summaries, correction provenance, processing coverage checks and required-omissions-only information requests. Bundle, policy and review-code fingerprints invalidate stale assessments and confirmations while preserving historical reviews.
- Enabled bundled AI guidance by default at the user's request. The initial bundle comparison did **not** pass its precision gate; enabling it was not presented as evidence that the gate passed. Later repaired intake-v2 pipelines underwent separate validation and rollout.

The write-up of that comparison was removed with the 8B model on 3 December 2026.

### Installed: document parsing, dates, identity and OCR safeguards

- Advanced schema 5 → 6 while retaining all 70 field names and the existing SQLite table structure.
- Added shared source analysis for referral requests, clinic notes and supporting reports, including ECG, laboratory, imaging, pathology, procedure and authorization documents. Combined files retain section roles; unknown layouts remain unclassified.
- Supported inline and vertical labels, wrapped addresses/values and clearly bounded compound labels. Separated requesting/reporting clinicians, facility contacts, provider identifiers, report dates and priority from referral and patient fields.
- Added field-role/type checks alongside exact-source validation. Incorrect model assignments cannot override explicit labelled source blocks; rejected readings and their evidence remain inspectable.
- Introduced shared date handling with office/document auto, DMY and MDY settings. Ambiguous, invalid and future dates remain distinct issues; recognized DOB age annotations remain in the original evidence. Date-order changes recalculate review without another model call and invalidate affected confirmations.
- Made report-only packets useful partial cases with an explicit referral-request requirement. Preserved wrong-patient and mixed-patient safeguards; supporting reports cannot become referral-ready by themselves.
- Selected checksum-verified offline RapidOCR assets with bounded 300-dpi scan rendering and independent Tesseract checks. Disputed identifiers, doses, decimals and units stay unverified; no guessed digit/lookalike substitution or model OCR correction was introduced.
- Preserved original-image coordinates, OCR readings, source navigation and correction provenance. Added controlled word-spacing recovery when independent readings contain the same characters, plus recognition of joined report headings without rewriting source evidence.
- Validated successive isolated repairs and promoted verified stages to the normal local app. Reprocessed only the specifically selected failed cases during their respective rollouts, retaining prior failures/results, originals, corrections and event history. Other saved records and office policy were checked for preservation at each rollout.

Details: [default pipeline and staged validation](DEFAULT_PIPELINE_20261120.md), [OCR repair and retest](../work/ocr-fix-20261120/RETEST.md).

### Installed: longer-report processing and extraction reliability

- Raised the model output allowance from 2,048 to **4,096 tokens**, retaining the 8,192-token context, model weights, seed and decoding settings.
- Introduced source sections targeting 2,000 units, counting characters plus 30 per original line, with at most 24 lines. Preserved label/value blocks, original numbering and complete coverage; retained the 2,400-character indivisible-line cap.
- Discarded truncated replies and automatically split their source at block/line boundaries, bounded to three split levels. Structural/citation failures retain one repair attempt per section; exhausted recovery or incomplete coverage cannot produce a successful result or cached partial extraction.
- Fixed speech-assessment headings, findings/background/therapy distinctions, wrapped report metadata and corroborated continuation-page identity headers. Reprocessed the failed assessment as a readable supporting-only case, retaining its ambiguous dates and missing-referral requirement.
- Preserved whole lines and short paragraphs in text, JSON and Word virtual pages instead of cutting words at page boundaries. Oversized indivisible lines fail with an actionable error.
- Added the existing single repair attempt for schema-valid values missing from their cited source. Persistent unsupported values remain rejected and require source-linked review; malformed JSON and invalid citations still fail processing.
- Improved referral-letter recipient/sender separation, RE/MRN identity, signatures and complete clinical/request sections. Prescriptions remain supporting documents with complete medication tables and separate prescriber/issue/instruction metadata.
- Kept clearly labelled facts on the deterministic path, avoiding model calls whose outputs would be replaced by the same parsed blocks. Remaining narrative still uses the local model and shared validation.

The long-report rollout passed **315 tests**; the later installed extraction-reliability rollout passed **334 tests**. Its final targeted 18-packet comparison recovered 128/128 keyed fields with no scored extra values or candidate processing failures. These targeted results were not treated as general clinical accuracy.

Details: [long-report repair](LONG_REPORT_REPAIR_20261120.md), [extraction reliability and rollout](EXTRACTION_RELIABILITY_20261120.md).

### Installed: workbench progress, Setup and copying

- Added processing stage, elapsed time and approximate remaining-time ranges based on observed local model-call timings. Retries, splits and saved failures stay visible; a failed run does not display successful completion.
- Simplified Setup around core/additional requirements and date order, with supporting-record, freshness and authorization options grouped behind expandable controls. Preserved saved policy choices and labelled unsaved settings.
- Added **Copy referral details** for all populated saved fields across Patient, Referral, Clinical and Reports, including available sources, required attention, currentness and correction labels. Empty fields are omitted; clipboard failure offers a manual-selection fallback.
- Verified upload/paste flows, live progress, clipboard contents, save gating and desktop/compact navigation in the internal browser. This UI rollout passed **321 tests** without changing model requests or adding model calls.

Details: [workspace improvements and verification](WORKSPACE_IMPROVEMENTS_20261120.md).

### Completed: cleanup, packaging and local operation

- Removed verified obsolete generated test workspaces, rebuildable caches, duplicate disposable staging copies and the unused legacy referral icon. Retained active runtime dependencies, saved originals, model assets, maintenance tools, frozen fixtures and raw evaluation evidence; cleanup inventories were recorded.
- Validated nested Markdown/Python resources in fresh staged source packages without overwriting existing release distributions. Preserved source/data backups and rollout manifests.
- Restarted and checked local app/model services during the requested tests. The normal app uses loopback port 8501 and its local model uses 11435; isolated preview services use separate data. These are local runtime checks, not a deployment to an external service.

### Completed: random 25-referral precision/recall test

- Sampled 25 unique synthetic test packets, including six scans, with frozen selection, keys and checksums before inference. Retained raw model replies, failures and exact normalized field-value scores.
- The recorded default scored **99.4% precision and 60.2% recall**: 522 correct values, three incorrect/extra values and 345 missing/incorrect reference values. All 25 packets processed; none was falsely marked ready under the supplied keys.
- Found a major classification blind spot: explicit referral/clinic-note headings with trailing disclaimers were treated as unclassified, withholding documented referral-role fields. Scans also exposed neighboring OCR noise appended to clinical values.
- Scored the original 40 fields; the other 30 lacked independent reference answers in this corpus. No default settings, application code or saved reviews were changed by this test.

Evidence: [original random-test report](../work/random-25-current-20261120/REPORT.md).

### Initially candidate only: recall repair and fresh validation

- Recognized explicit document headings followed by known separated nonclinical annotations while preserving original evidence and section-specific roles. Ordinary report mentions or missing-referral statements cannot establish a referral request.
- Added bounded recovery of at most six labelled image regions per page when independent Tesseract and high-quality RapidOCR crop readings agree. Preserved original readings, uncertainty and critical-value disagreements for staff review.
- Kept uncertain OCR regions and source annotations out of neighboring clinical values. Fixed region ordering through orientation transforms and added regression coverage for rotated scans and column separation.
- Updated parser/OCR versions and instruction resources in the isolated candidate; retained schema 6, all 70 fields, default-on guidance and existing model settings.
- Retained an earlier candidate's rotation failure and partial comparison. Excluded both prior selections from the final random sample; did not overwrite failed runs or tune repeatedly against the final sample.

| Final evaluation | Reference precision | Candidate precision | Reference recall | Candidate recall |
| --- | ---: | ---: | ---: | ---: |
| Fresh 25 packets, including four scans | 99.6% | **100%** | 58.2% | **93.6%** |
| Original 25, candidate development replay | 99.4% | **100%** | 60.2% | **96.3%** |

The fresh candidate accepted 809 correct values, no incorrect values and missed 55 reference values. Of those misses, 52 were clinical values withheld for unresolved DOB conflicts, two phones were cropped out of scan images, and one medication entry on a scanned table was not recovered. No designated required issues were missed; no processing failures or false-ready cases occurred. Separate checks of the 30 newer fields recovered **60/60** populated examples across two field orders.

- **360 automated tests passed**, along with the failed assessment, three long-report regressions, nested resource/package checks and a separate real-model multiline splitting probe. Retained the earlier forced-length probe that could not split its single eligible line; it did not produce a partial accepted result.
- Internal-browser checks verified source/keyboard navigation, original images, partial-case status, model-free date-order reassessment and narrow reflow. **Native 200% zoom remains unverified** because the internal browser's zoom shortcuts had no effect; equivalent half-width reflow was not represented as native zoom.
- **Not promoted at initial validation:** fresh recall fell below the agreed 95% gate, and native zoom verification remained incomplete. The default runtime and saved database were verified unchanged. The implementation, five-file patch and source archive remain reviewable in the isolated candidate.

Evidence: [final recall-repair report](../work/recall-repair-v2-20261120/REPORT.md), [acceptance results](../work/recall-repair-v2-20261120/acceptance.json), [reviewable patch](../work/recall-repair-v2-20261120/repair.patch).

### Boundaries and interpretation

ClearLeaf remains an offline administrative intake workbench requiring staff review. Today's work added no clinical triage, model retraining, terminology assignment, EHR connection, automatic sending, scheduling or ownership tracking. Synthetic/template-based comparisons and differing answer-key coverage are reported separately; their scores are not interchangeable or guarantees of real-world clinical performance. Earlier reports describe their own rollout stage and may quote older schemas, guidance versions or test totals.

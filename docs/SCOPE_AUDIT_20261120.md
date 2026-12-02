# ClearLeaf scope audit — 20 November 2026

The previously installed precision/recall repair is present. This audit found several incomplete edge cases in review and extraction, repaired them in an isolated copy, and installed the verified final source in the default local app. The scope remains offline administrative intake with staff review.

## Agreed features checked

| Agreed improvement | Current implementation and audit result |
| --- | --- |
| Fixed Markdown/Python bundle; guidance on by default | Present. Fixed resource order, offline validator, 800-word cap; actual model-facing guidance is 521 words. Application code selects helpers. No runtime script discovery or commands from documents. |
| Consultation question and documented patient needs | All 70 fields, optional defaults, evidence, corrections, recovery and historical handling are present. Added conservative extraction of an explicit patient interpreter request within accommodations; family, staff, other-person and hypothetical requests are not treated as the patient's need. Language and expectations are not inferred. |
| Medication changes and currentness | Entries, doses, historical/stopped wording, separate reconciliation date and scoped staff confirmations are present. A dated entry does not establish list reconciliation. Added medication/currentness information to the summary overview. |
| Negation, family history and hypothetical context | Existing source-preserving instructions, field-specific whole-statement negatives and role checks remain. Expanded interpreter-context regressions; no inference of consent or agreement. |
| Report status, date roles, age and finality | Existing policy controls and staff checks are present. Fixed vertical metadata, joined headings and content/status/date continuation across physical pages. A new recognized section ends the report. Narrative mentions do not establish supplied content. Withdrawal still blocks usability, including staff confirmations on continuation pages. |
| Classification, addresses, clinician roles and contacts | Shared section/label parser and semantic validation are present, including failed-ECG regressions. Kept requesting/reporting roles, facility information, provider identifiers and examination/issue/referral dates separate. No filename-derived clinical facts. |
| Ambiguous dates and model-free reassessment | Auto/DMY/MDY controls and shared date parsing are present. Fixed a stale-review bypass: an old extraction cannot be made current merely by changing its date order. Reassessment retains engine/model/prompt/settings/coverage provenance, invalidates staff decisions and records an event. |
| Combined files and patient matching | Existing whole-document wrong/mixed-patient checks remain. Fixed a matching clinic-note section inside a combined referral PDF failing the required-note check. The section must explicitly match name plus DOB or local ID; conflicting attachments remain excluded. |
| Useful report-only partial cases | Present. Supporting-report state shows available matched facts and requires a referral request. Browser-confirmed that a withdrawn report remains visible but cannot satisfy the report requirement or make the case referral-ready. |
| Scanned identifiers, doses and uncertainty | Installed OCR recovery and independent numeric checks are present. Fixed warning links for recovered and withheld candidates even when recognition scores are high. Page warnings remain available when no precise field can be linked. Scores are quality signals, not clinical probabilities. |
| Long reports, smaller sections, splitting and coverage | Present: 4,096 output tokens, 8,192 context, 2,000 source units/24 lines, split depth three, one structural/citation repair per section. Truncated/partial processing cannot become ready. Final source passed the known failed assessment, three long reports and a separate real-model truncation/splitting probe. |
| Deterministic summary, information request and copy | Present. Added medication/report overview and document/page processing coverage plus page-level warnings to the summary. Grouped populated fields, evidence and correction provenance remain; optional gaps do not automatically enter the required-information request. Copy retains all populated saved details. |
| History, stale saves, draft recovery and packaging | Present. Schema remains 6; SQLite tables and field names are unchanged. Review/bundle/parser fingerprints invalidate old assessments. Fresh staged nested resources matched final runtime bytes and passed the validator. Saved originals, policy and cases are preserved. |

## Repairs and automated verification

Eight files were installed: seven runtime/resource files and `tests/test_scope_audit.py`. No model weights, decoding settings, schema, database tables or office policy were changed.

The first targeted reproduction against the installed reference produced **15 failures and three passes**. The final suite has **391 passing tests**, including 31 new audit cases. These cover vertical final/withdrawn/cancelled metadata, report continuation and boundaries, narrative mentions, stale-date rejection without mutations, preserved processing provenance, combined-note identity, OCR warning links, summary coverage and explicit interpreter context.

The full suite passed in the isolated final source and was rerun after installation. A harmless pytest cache-directory warning occurred only in the isolated run; the installed check disables that cache provider.

## Synthetic comparison and its limits

The fresh comparison used the **remaining 25 previously uninspected packets** from the existing 100-packet test split, after excluding the three prior selections. It included seven scan variants. All remaining packets were used in randomized order; this was not a new random subsample of a large unseen population. Related document templates have been used before. Inputs, answer keys, runtime hashes and condition order were frozen before inference; each condition ran once and failures were retained.

| Original 40 scored fields, 25 packets | Installed reference | First audit candidate |
| --- | ---: | ---: |
| Correct accepted values | 842 | 842 |
| Incorrect accepted values | 0 | 0 |
| Missed reference values | 29 | 29 |
| Precision | 100% | 100% |
| Recall | 96.7% | 96.7% |
| Processing failures / false-ready cases | 0 / 0 | 0 / 0 |
| Missed designated required issues | 0 | 0 |
| Median packet runtime | 0.156 s | 0.160 s |

There was **no measured shared-field accuracy improvement on this sample**. The repairs address targeted cases not represented by that metric. Most packets have clear labels and avoid model calls, so these runtimes are not a claim about general narrative-model latency.

An independent optional-field context check then found an interpreter request for another person. The final parser was narrowed to explicit patient/subject-free documented requests. The evaluated first candidate and its results were retained unchanged. The final source replayed all 25 now-seen packets with the same 842/0/29 counts; this replay is **regression testing, not unseen validation**. Two existing synthetic fixtures for the other 30 fields recovered 60/60 populated values in both conditions and in the final regression. They do not establish comprehensive accuracy for those fields. Precision here concerns scored accepted pipeline values; raw model replies and rejected candidates are retained separately.

Of the 29 final misses, 26 are clinical facts withheld in two unresolved DOB-conflict packets, two are uncertain scanned complaint/medication passages, and one is a phone absent from the cropped scan evidence. The app must not invent those values to improve recall. Earlier 93.6% results used different packets and cannot be compared as an accuracy increase. The earlier user-authorized rollout and its unmet gates remain recorded unchanged.

## Interface checks and rollout

Internal-browser checks used a separate synthetic store and actual PDF pages. They verified finality and distinct dates across a real continuation page, diagnostic source navigation to page three, keyboard return, explicit interpreter need with an empty preferred-language field, model-free date reassessment with retained coverage/provenance, and a withdrawn report-only case remaining unresolved. The UI fixtures use the deterministic engine; separate recorded runs exercised the local model and scans.

The idle default app was backed up and updated at [the normal local URL](http://127.0.0.1:8501). The previous source and SQLite snapshot are retained under `work/scope-audit-20261120/promotion/`. No saved case was automatically reprocessed. Existing reviews stay readable and require explicit reprocessing before current saving; changing date order cannot bypass that requirement.

**Remaining limits:** native 200% browser zoom remains unverified. OCR disagreements, missing image content and identity conflicts still need staff inspection or a better source. Synthetic tests do not establish real-world clinical accuracy. No clinical triage, terminology assignment, EHR connection, sending, scheduling or ownership workflow was added.

## Retained evidence

All paths below are relative to the repository:

- `work/scope-audit-20261120/comparison-protocol.json`, `selection.json`, `comparison-results.json`, `runs/`: frozen comparison, raw calls, accepted/rejected facts and failures.
- `work/scope-audit-20261120/final-regression/`: final parser fingerprints and known-packet regression.
- `work/scope-audit-20261120/audit-before.txt`, `suite-final-context.txt`, `suite-installed.txt`: reproduction and full test results.
- `work/scope-audit-20261120/long-report-validation-final/`, `multiline-split-probe-final/`: final known-report replay and forced-length recovery.
- `work/scope-audit-20261120/package-check-final.json`, `package-stage-final/`: byte-checked nested package resources; existing release folders were not overwritten.
- `work/scope-audit-20261120/preview-fixtures.json`, `preview-data/`, `withdrawn-browser.jpg`: isolated interface evidence.
- `work/scope-audit-20261120/promotion/verification.json`: installed fingerprints, listener, preservation and test verification.

## Source-package edition

This file records the development audit and local rollout. Its `work/`, saved-store, backup and screenshot paths are development artifacts and are not published with this source package. The current downloadable source includes [paired scored records](../research/scope-audit-20261120.json), [final regression summary](../research/scope-audit-final-regression.json) and [package verification](../research/source-update-validation.json). Follow [INSTALL.md](../INSTALL.md) to install on another PC.

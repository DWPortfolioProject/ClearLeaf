# ClearLeaf recall repair: implementation and validation

**Promotion decision: not promoted; current default retained.**

| Packet set / pipeline | Correct values | Incorrect values | Missing or incorrect values | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original 25 / recorded default | 522 | 3 | 345 | 99.4% | 60.2% |
| Original 25 / repaired development replay | 835 | 0 | 32 | 100.0% | 96.3% |
| Fresh 25 / frozen reference | 503 | 2 | 361 | 99.6% | 58.2% |
| Fresh 25 / repaired candidate | 809 | 0 | 55 | 100.0% | 93.6% |
| Separate 30 newer fields / candidate | 60 | 0 | 0 | 100.0% | 100.0% |

Fresh sample: 25 unique packets, 4 scans; random seed `11799951749919765888`. All IDs from both prior samples were excluded. Source hashes, unchanged engineered keys, condition order and runtime hashes were frozen before inference. No failed packets were replaced or dropped.

Fresh candidate processing failures: 0; false-ready cases: 0; missed designated required issues: 0. Median warm end-to-end attempt: reference 37.50s; candidate 0.15s.

## What changed

- Recognize explicit referral/clinic-note titles with known separated nonclinical annotations, preserving section roles and original evidence.
- Recover at most six labelled image regions per page when Tesseract and a high-quality RapidOCR crop agree; retain original readings and source-quality warnings. Preserve critical-value disagreement for staff verification.
- Keep uncertain OCR regions and source annotations out of neighboring clinical values. Preserve reading order through orientation transforms.
- Update parser/OCR versions and existing cache/review fingerprints. Model weights, decoding, 4,096 output tokens, 8,192 context tokens and bounded splitting are unchanged. Guidance remains on by default.

## Remaining mismatches and safeguards

Fresh strict-key mismatches by scenario: conflicting_dob: 52, duplicate: 1, explicit_negatives: 2.
Fresh mismatched fields: medications: 5, medical_history: 4, surgical_history: 4, family_history: 4, social_history: 4, otc_medications: 4, previous_treatments: 4, allergies: 4, adverse_reactions: 4, examination_findings: 4, laboratory_results: 4, imaging_results: 4, diagnostic_results: 4, patient_phone: 2.
The original development replay retains 26 clinical omissions caused by unresolved identity conflicts and six phone values physically absent from scanned pages. These stay in the strict score. No phone values were invented and identity safeguards were not weakened.
Of the 55 fresh misses, 52 clinical values were withheld for unresolved DOB conflicts, two phone values were cropped out of scanned images, and one medication entry on a scanned table was not recovered. All remain in the primary score.

Inspect `comparison-results.json` and per-case `score.json` for every discrepancy. A source quotation alone does not prove the clinical correctness of OCR text.

## Acceptance gates

| Gate | Result |
| --- | --- |
| fresh recall at least 95 percent | FAIL |
| fresh precision at least 99 4 percent | PASS |
| no precision or recall regression | PASS |
| no incorrect accepted values | PASS |
| no false ready packets | PASS |
| no processing failures | PASS |
| all designated required issues detected | PASS |
| new fields correct | PASS |
| median runtime within 25 percent | PASS |
| full suite passed | PASS |
| long reports passed | PASS |
| package resources verified | PASS |
| browser checks passed | FAIL |

## Verification and preservation

- Full automated suite: 360 passed. Regression coverage includes heading variations, wrong roles, uncertain OCR boundaries, independent recovery, conflicting doses, column separation, rotated reading order, date controls, partial coverage, history and stale saves.
- Known failed assessment and long reports: see `long-report-validation/summary.json`; these are identified development regressions, not unseen validation.
- Nested bundle validation and source archive integrity: `package-check.txt`, `package-integrity.json`.
- Internal browser: `ui-verification.json` records source navigation, original-image display, date controls, partial-case state and reflow checks, including any unavailable native zoom verification.
- Default runtime unchanged before promotion: **True**. Saved database unchanged: **True**.

## Limits and reproducibility

Precision/recall is exact normalized accepted field-value micro scoring across the original 40 fields. Wrong values count as both FP and FN; empty/empty does not inflate results. Failure attempts retain all expected facts in the denominator. The 30 newer fields are assessed separately with 60 populated labelled examples across two orders; they are not a broad clinical benchmark.
These are templated synthetic packets with engineered references. Related templates have been evaluated before. Some reference facts are withheld by correct identity safeguards or absent from degraded images; the original references and strict primary scores were not changed after observing outputs.
An earlier isolated candidate failed a rotated-order regression. Its incomplete run and outputs remain under `../recall-repair-20261120/`; its selected packets were excluded from this final sample. The final sample was not repeatedly tuned against.
Raw model requests/replies, original decoding and review results: `runs/`. Frozen protocol: `comparison-protocol.json`. Per-case scores: `per-case.csv`. Accepted pipeline accuracy is distinct from raw model extraction accuracy.

## Rollback

No rollback is required while the default is unchanged. If promoted later, preserve a hash-verified backup of only the changed runtime and test files before replacing them while processing is idle. Restore that backup and restart the existing app to revert; do not restore or overwrite the referral database.

## Additional verification detail

The four actual long-report regressions passed. The original forced-length probe had only one extractable line and stopped at the safety limit; its failed attempt is retained unchanged. A separately frozen multiline probe then produced a real truncated reply, split into two child spans, restored 4,096 output tokens and completed with valid coverage and evidence. See `long-report-assessment.json` and `multiline-split-probe/`. No application changes or retuning followed the fresh comparison.

Native 200% zoom could not be verified in the internal browser: its zoom shortcuts had no effect. Half-width reflow at 433×440 CSS pixels passed with no horizontal overflow, but it is not claimed as native zoom verification. This leaves the browser gate unfulfilled as well as the 95% recall gate.

The 0.15-second median is specific to these predominantly labelled synthetic packets, which usually need no model call. It is not a speed promise for arbitrary documents. The four scanned packets had 100% accepted-value precision and 97.9% recall.

Reviewable implementation: `recall-repair.patch` (five changed runtime/instruction/test files), isolated `candidate/`, and verified source archive `candidate/dist/ReferralBot-pilot-source.zip`. Current default and saved reviews were not replaced.

## Later user-requested local installation

After reviewing these limitations, the user explicitly requested installation of the repair. The verified candidate was installed into the default local app. This is a user-requested rollout despite the original unmet gates, not a change to the frozen scores or acceptance decision above. Installed-root verification, source/database backups and the authorization record are under `requested-promotion/`; the root suite passed 360 tests. Saved referrals were not automatically reprocessed.

## Later user-requested local installation

After this evaluation, the user explicitly requested installation of this repair. The tested candidate is now installed in the normal local app. All 360 tests passed again in the installed runtime; the known synthetic smoke recovered 36/36 keyed fields. Original saved case tables, document bytes and office policy were verified unchanged. No saved referral was automatically reprocessed. The unmet recall and native-zoom gates remain recorded above; they were not changed to passing. See `requested-promotion/manifest.json`, `verification.json`, source/database backups and default-suite log.

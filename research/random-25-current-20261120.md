# ClearLeaf: 25 random referral precision/recall test

## Results

| Measure | Result |
| --- | --- |
| Packets attempted | 25 |
| Searchable / scanned | 19 / 6 |
| Processing completed / failed | 25 / 0 |
| Packet timeouts | 0 |
| Correct field values (TP) | 522 |
| Incorrect or extra accepted values (FP) | 3 |
| Missing or incorrect reference values (FN) | 345 |
| Micro precision: TP / (TP + FP) | 99.4% |
| Micro recall: TP / (TP + FN) | 60.2% |
| False-ready packets under the supplied keys | 0 |
| Median / 95th-percentile end-to-end attempt | 37.8s / 43.5s |

Searchable PDFs: precision 100.0%, recall 60.8%. Scanned PDFs: precision 97.7%, recall 58.3%.

## Method and limits

One uniform random sample without replacement from the existing 100-packet synthetic test split. Seed: `16512021543015538115`. The existing scanned PDF variant was used whenever available. Selection, PDF checksums, original source descriptions and answer keys were frozen before inference in `selection.json`. No failed packet was replaced, retried as a new attempt, or removed from the denominator. The app's existing per-section single repair and bounded automatic splitting were retained. Each packet had a predeclared 180-second test budget; timeouts score no accepted final facts and all populated reference fields as missed.

The current offline hybrid pipeline ran in an exact runtime copy with isolated storage, original-policy copy, refined model, default-on guidance, thinking disabled, 8,192-token context, 4,096-token output budget, seed 20261110 and 2,000-unit source blocks. Runtime/model/prompt/bundle hashes and raw model replies are retained. No application settings, code or saved reviews were changed for this test.

The primary metric is exact normalized **field-value** precision/recall across the original **40** fields with existing engineered keys. Whitespace/case, supported date formatting and patient-phone formatting are normalized. Wrong populated values count as both FP and FN; empty fields do not inflate scores. The 30 newer fields have no independent keys in this corpus and are listed separately rather than claimed as scored. Business statuses and false-ready counts are secondary checks. A completed processing run is not a referral-ready result.

These are templated synthetic documents and engineered references, not clinician-adjudicated truth or independent real-world clinical validation. This random set is separate from the previous 18-packet targeted comparisons, but related templates may have been evaluated before. Strict-key mismatches may include formatting differences or deliberately safety-withheld facts; all mismatches are retained for inspection without changing the primary score.

## Diagnostic observations

25 completed results were assessed as supporting-only. Source headings and rejected-role reasons should be inspected alongside the accepted values: the current classifier can fail to recognize a referral heading with a trailing disclaimer, which then withholds referring/destination fields. This is a pipeline recall limitation rather than evidence that the information was absent from the PDF.

All three false positives occurred in scans: two medical-history values and one allergy value contained extra OCR noise appended to the correct statement. Under the frozen exact-value metric these also count as three false negatives. These are accepted-value boundary errors, not three observed invented diagnoses.

The twelve listed referring/destination/referral fields account for 297 of the 345 field mismatches. Fixing heading recognition and then independently revalidating role assignments is the main next step; weakening evidence checks or increasing the output budget alone would not establish correctness. No candidate fix was applied or retested against this frozen sample.

Most frequently mismatched fields: referring_clinician (25), referring_organization (25), referrer_contact (25), requested_specialty (25), referral_date (25), requested_priority (25), referrer_phone (25), referrer_fax (25), referrer_email (25), receiving_clinician (25), receiving_clinic (25), requested_service (22).

Packet results and raw calls: `cases/`. Per-case and per-field counts: `per-case.csv`, `per-field.csv`. Full aggregate and per-case scores: `results.json`. Scoring protocol and runner hash: `protocol.json`. Additional diagnostics/settings/preservation checks: `analysis.json`.

Saved database unchanged: **True**. Default runtime unchanged: **True**.

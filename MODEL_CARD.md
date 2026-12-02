# Clear Leaf Qwen3 8B Q4_K_M

Clear Leaf uses a fine-tuned Qwen3 8B model to extract referral information locally.
The application combines the model with OCR, source-label extraction and validation.
ClearLeaf's task-specific fine-tuning and reported evaluations used synthetic
referral documents containing fictional patient information. The reported scores
are measured results from processing those documents. This statement does not
describe Qwen3's original pretraining data.

## Latest pipeline audit — November 20, 2026

The installed reference and first audit candidate each recovered 842 correct facts,
accepted no incorrect scored facts, and missed 29 reference facts across the
remaining 25 previously uninspected synthetic test packets (seven scan variants).
That is **100% precision and 96.7% recall on the original 40 scored fields**. Neither
condition had processing failures, false-ready packets or missed designated
required issues. Related document templates were previously used. This is not
independent clinical validation and does not evaluate all 70 runtime fields.

These builds had equal shared-field accuracy on that sample. The final parser
then narrowed an interpreter-subject rule found by a separate context check;
its replay retained the same scores and is labelled regression, not unseen
validation. Two existing fixtures covering the other 30 fields recovered 60/60
populated values; this is limited regression evidence. Most labelled packets
avoid model calls, so their roughly 0.16-second median runtime does not establish
narrative-model performance or reviewer time savings.

Of the 29 misses, 26 are withheld clinical facts in two DOB-conflict packets,
two are uncertain scanned passages and one is a phone absent from cropped image
evidence. Earlier scores below used different packets and must not be presented
as a direct improvement to 96.7% recall.

Sources: [paired scored records](research/scope-audit-20261120.json),
[final known-packet regression](research/scope-audit-final-regression.json),
and [scope audit](docs/SCOPE_AUDIT_20261120.md). Full raw replies, originals and
rollout backups remain development artifacts rather than source-package contents.

## Historical app results — November 11, 2026

The same 25 synthetic referral PDFs, containing 876 reference facts, were processed
before and after OCR and extraction fixes. Both runs used the same tuned Q4 model,
model digest, prompts and decoding settings. The PDF bytes, case order, reference
answers, office checklist and three-minute cutoff were also unchanged.

| Metric | Before fixes | After fixes |
|---|---:|---:|
| Correct reference facts recovered | 713/876 | 839/876 |
| Fact precision | 97.0% (713/735) | 98.9% (839/848) |
| Fact recall, including failed attempts | 81.4% (713/876) | 95.8% (839/876) |
| Extra or incorrect field values | 22 | 9 |
| Missed reference facts | 163 | 37 |
| Documents completing processing | 23/25 | 25/25 |
| Median processing attempt | 27.24 seconds | 28.17 seconds |

The updated app recovered 126 additional facts. Precision is the number of correct
scored field/value entries divided by all scored returned entries, including extra
or incorrect values. Recall is the number of correct reference facts recovered divided by all
876 reference facts. Correctly empty fields do not increase either score. A wrong
value can count as both an incorrect returned value and a missed reference fact.
Completing processing means the run returned a result without a processing error;
it does not mean every extracted value was correct or the referral was complete.

### Searchable PDFs and scans

| Input group | Facts recovered before → after | Precision before → after | Recall before → after | Completed before → after |
|---|---:|---:|---:|---:|
| 19 searchable PDFs | 628/675 → 675/675 | 98.0% → 100.0% | 93.0% → 100.0% | 18/19 → 19/19 |
| 6 scanned PDFs | 85/201 → 164/201 | 90.4% → 94.8% | 42.3% → 81.6% | 5/6 → 6/6 |

All nine extra or incorrect values and all 37 missed facts in the updated run
occurred in the six scans. Their results still require source review.

### What was measured

These PDFs were reused to diagnose and check the fixes. This is a development
regression comparison of the full app pipeline. It does not measure a new
fine-tuning improvement or performance on an independent test set. Scoring covers
the original 40 reference-backed fields; the app then supported 66 fields, and
these results did not evaluate all 66. The current version supports 70 fields.

Processing times include PDF decoding, OCR where needed, extraction, validation
and failed attempts. They exclude staff review. The existing model service was
reused and other computer activity was not controlled. These timings do not
establish CPU-only performance or staff-time savings.

Sources: [paired results](research/desktop-25-comparison.json),
[before summary](research/desktop-25-before-summary.json),
[after summary](research/desktop-25-after-summary.json) and
[recorded comparison](research/desktop-25-comparison.txt).

## Model file and runtime

Setup downloads the tuned model from
[TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4](https://huggingface.co/TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4)
and configures it automatically. Follow [INSTALL.md](INSTALL.md).

- File: `ClearLeaf-Qwen3-8B-Q4_K_M.gguf`, 5,027,783,680 bytes (5.03 GB).
- SHA-256: `8b004a8e3ac4f27d3ddb27a7682ef4c1c742d54848b4b3164f73bd66e8551cde`.
- Runtime model tag: `referral-refinement-v2:q4`.
- Thinking off; temperature 0; seed 20261110; context 8192 tokens; output cap 4096 tokens per request.
- Base: Qwen/Qwen3-8B revision `b968826d9c46dd6066d109eabc6255188de91218`.
- Adapted on synthetic referral documents, then merged and exported as Q4_K_M.

Running the GGUF in a chat interface does not reproduce the app's OCR, prompts,
source-label extraction or validation, so the app scores do not describe that use.

## Remaining failures and evaluation limits

The app processes short source chunks and rejects output that fails source or
format validation. Earlier tests of larger examples encountered repeated output,
output-limit failures and an unsupported date of birth. The 25-PDF rerun does not
establish reliable processing of every multi-document packet. Staff must check
extracted values against the cited source lines and original document images.

The older model-only study used 30 synthetic short-text documents and the earlier
40-field contract. The tuned model produced entirely exact scored values on 4/30
documents; 13/30 responses violated the sparse-output contract. Export-stage checks
also failed to preserve the saved adapter's extraction quality. Those results remain
in [the historical model study](research/final-summary.json) and
[the export comparison](research/stage-comparison-extended.json). They measure a
different workflow from the latest app results above.

No real-patient or clinical validation, frontier-model comparison, minimum-spec
hardware test or staff-time study has been performed. The app does not send
referrals, diagnose, assign clinical urgency or verify payer information.

## Licenses

Clear Leaf tuning contributions are offered under CC BY-NC 4.0 to the extent the
project owns applicable rights; see [MODEL_TERMS.md](MODEL_TERMS.md) and
[MODEL_NONCOMMERCIAL_LICENSE.txt](MODEL_NONCOMMERCIAL_LICENSE.txt).
Upstream Qwen material retains Apache-2.0 in [MODEL_LICENSE.txt](MODEL_LICENSE.txt).
The app separately uses PolyForm Noncommercial in LICENSE. Upstream rights and
notices remain intact.

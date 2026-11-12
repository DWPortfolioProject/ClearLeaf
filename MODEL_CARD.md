# Clear Leaf Qwen3 8B Q4_K_M

## Finished model

Clear Leaf uses the completed fine-tuned model hosted at
[TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4](https://huggingface.co/TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4).
Setup downloads and configures it automatically; follow INSTALL.md.

- File: `ClearLeaf-Qwen3-8B-Q4_K_M.gguf`, 5,027,783,680 bytes.
- SHA-256: `8b004a8e3ac4f27d3ddb27a7682ef4c1c742d54848b4b3164f73bd66e8551cde`.
- Runtime model tag: `referral-refinement-v2:q4`.
- Thinking off; temperature 0; seed 20261110; context 8192; output cap 2048.
- Current app: 66-field contract, source-backed extraction and strict validation.

For provenance, the model derives from Qwen/Qwen3-8B revision
`b968826d9c46dd6066d109eabc6255188de91218`, adapted on synthetic referral documents
and exported as Q4_K_M. This records its history, not additional installation steps.

## Measured historical benchmark

Same 30 unseen synthetic short-text documents, 237 labeled facts: 24 generated
documents and six independently authored challenges. Both model conditions used
matched Q4 quantization, prepared prompts and decoding; execution was GPU-assisted.

| Metric | Matched untuned Q4 | Clear Leaf tuned Q4 |
|---|---:|---:|
| Exact field/value precision | 74.4% | 85.8% |
| Exact field/value recall | 84.8% | 89.5% |
| Correct facts recovered | 201/237 | 212/237 |
| Extra/incorrect entries | 69 | 35 |
| Entirely correct scored documents | 1/30 | 4/30 |
| Median request time | 7.39s | 4.46s |

These used the historical 40-field model benchmark, not the current app's full
workflow. Only 4/30 tuned documents were entirely exact; 13/30 answers violated
the strict sparse contract. Unsupported evidence, numerical-copying errors,
field-role errors, missing facts and identity errors remained. Historical export
quality-preservation checks did not pass. The saved results under research document
those limitations. The 96% all-field score includes correctly empty fields and is
not a 96% fact-recovery claim.

## App processing results and limits

The same 25 development PDFs were rerun after OCR and extraction fixes: recovered
facts increased from 713/876 to 839/876, with 22 versus nine extra/wrong values.
These are hybrid-pipeline regression results on known cases, not an independent
clinical benchmark. Degraded scans and identity-conflict review holds remained.

The app uses short source chunks and can reject unsupported or truncated output.
Large exploratory examples previously exposed repetition/output limits and an
unsupported date of birth. No reliable-completion guarantee is made. Source line
numbers and original-image evidence coordinates remain available for staff review.

No frontier model comparison, clinical validation, minimum-spec certification or
staff-time savings study was performed. Historical request timing excludes OCR
and manual review. All output requires source checking. The app does not send
referrals, diagnose, assign clinical urgency or verify payer information.

## Licenses

Clear Leaf tuning contributions are offered under CC BY-NC 4.0 to the extent the
project owns applicable rights; see MODEL_TERMS.md and MODEL_NONCOMMERCIAL_LICENSE.txt.
Upstream Qwen material retains Apache-2.0 in MODEL_LICENSE.txt. The app separately
uses PolyForm Noncommercial in LICENSE. Upstream rights and notices remain intact.

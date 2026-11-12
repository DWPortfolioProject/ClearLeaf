# Clear Leaf refinement v2 — Qwen3 8B Q4_K_M

## Intended experiment

Task-specific local referral-information extraction on fictional printed-English documents, with explicit source evidence, deterministic administrative checks, and staff review. The project investigates whether an adapted 8B model can perform useful narrow work without a frontier-model API.

## Model and runtime

- Base: Qwen/Qwen3-8B, revision `b968826d9c46dd6066d109eabc6255188de91218`.
- QLoRA: rank 4, alpha 8, all-linear projection targets, completion-only loss, checkpoint 50 selected using validation extraction metrics.
- Training corpus: 300 synthetic training records; selected checkpoint had seen 200 presentations. Training used NF4, BF16 and an RTX 4070 Laptop GPU with 8GB VRAM.
- Export: merged, quantized Q4_K_M GGUF, 5,027,783,680 bytes.
- Weight SHA-256: `8b004a8e3ac4f27d3ddb27a7682ef4c1c742d54848b4b3164f73bd66e8551cde`.
- Ollama tag: `referral-refinement-v2:q4`. The model blob is stored as `vendor/models/blobs/sha256-` followed by the weight hash above. Ollama reads it directly; no duplicate raw GGUF is needed.
- Thinking off; temperature 0; seed 20261110; context 8192; output limit 2048. Tuned-model source chunks use a soft 600-character budget (including per-line overhead); short trailing notes stay with the preceding chunk for context. Individual long lines retain the existing 2400-character limit. Smaller chunks were introduced after release testing found repeated clinician/organization candidates exhausting the output limit on a larger request. All source lines retain original numbering and incomplete outputs remain rejected. This request segmentation has not received a new accuracy benchmark. Runtime settings/prompt are implemented in `referral_bot/extraction.py`, `refined_prompt.txt` and `completeness_prompt.txt`.
- This release uses the current 66-field application contract. Historical model measurements below used the earlier 40-field benchmark. No equivalence is asserted.

## Measured historical benchmark

30 unseen synthetic short-text documents, 237 labeled facts: 24 generated documents and six separately authored challenges. Same prepared prompt/settings for the matched comparisons; GPU-assisted execution.

| Metric | Matched untuned Q4 | Tuned Q4 |
|---|---:|---:|
| Exact field/value precision | 74.4% | 85.8% |
| Exact field/value recall | 84.8% | 89.5% |
| Correctly recovered facts | 201/237 | 212/237 |
| Extra/incorrect entries | 69 | 35 |
| Median request time | 7.39s | 4.46s |

The approximately 40% lower median latency partly reflects shorter outputs. It does not measure full packets, OCR, CPU-only office PCs, or staff intake time. The 96% all-field score includes correctly empty fields and is not a 96% fact-recovery claim.

Only 4/30 documents were entirely exact; 13/30 answers violated the strict sparse contract. Unsupported evidence, numeric-copying errors, field-role errors, missing facts and identity errors remained. Exported candidates failed quality preservation against the saved training adapter. See `research/final-summary.json` and `research/stage-comparison-extended.json`.

No frontier model was compared. These results do not establish clinical readiness, production safety, real-patient accuracy, or measured staff time savings. All output requires source checking. No sending, diagnosis, clinical triage, or payer verification is performed.

Release checks of the current expanded runtime found repetition/output-limit failures on the larger bundled example and an unsupported date of birth generated from its supporting note. Smaller chunks completed the main referral but have not established reliable completion of that whole packet. The app retains strict rejection and source validation. The minimal quick-start referral is a functional installation check, not a quality benchmark; larger inputs can still fail visibly.

## OCR and extraction processing update — November 11, 2026

Low-confidence orientation detection now compares right-angle OCR confidence before rotating. Original-image evidence coordinates are preserved, and retry processing refreshes pages produced by an older OCR version. Explicit source labels are cross-checked before value validation; unsupported narrative values still fail. Source-context annotations are excluded from extracted clinical values, wrapped dated list entries retain their field, and whitespace around email punctuation is normalized without guessing characters.

Weights, prompts and decoding are unchanged by these processing fixes. The same 25 synthetic development PDFs used to diagnose the issues are rerun for regression comparison; that rerun is not an independent accuracy benchmark. See VALIDATION.md for the recorded results.

## Licenses

Clear Leaf tuning contributions are offered under CC BY-NC 4.0 to the extent the project owns applicable rights; see `MODEL_TERMS.md` and `MODEL_NONCOMMERCIAL_LICENSE.txt`. Upstream Qwen3-8B material and the preserved model license layer retain Apache-2.0; see `MODEL_LICENSE.txt` and [upstream license](https://huggingface.co/Qwen/Qwen3-8B/blob/main/LICENSE). The app code separately uses PolyForm Noncommercial in `LICENSE`. Upstream rights and applicable third-party notices remain intact.

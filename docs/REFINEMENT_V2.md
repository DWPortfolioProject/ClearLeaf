# Qwen refinement experiment v2

> Historical implementation record. For the current schema, defaults and evaluation limits, see [the scope audit](SCOPE_AUDIT_20261120.md) and [changelog](CHANGELOG.md). Development-only previews and screenshots are not included in this source package.

At the time of this experiment the application model remained unchanged. The candidate improved fact precision and recall on both held-out sets, but the exported models failed the quality-preservation gate and still made critical errors. The user has since requested activation of this candidate in the local app for synthetic testing, using its matching prompt and non-thinking settings. This activation does not change the historical results or close the remaining quality gates.

## Changes implemented

- Kept the original 40-field vocabulary and request grammar. Added minimal distinctions for referral versus clinical dates, clinician versus organization, prescribed versus OTC medication, designated referral contacts, wrapped text, and patient identifiers versus document metadata.
- Added independently audited serialized examples, source annotations, absence labels, exact evidence spans, split checks, and versioned freezes. An early run was stopped to remove a scenario/document-type shortcut; the balanced run restarted from the untouched base.
- Required a prompt development gate before training. Validation checks recovered facts, extra entries, evidence, wrong fields, identities, schema validity, document type, transmission status, and truncation. Placeholder counts remain visible and already contribute to precision and schema validity.
- Used completion-only loss, all-linear rank-4 adapters, and checkpoint selection by extraction validation rather than training loss.
- Captured the deployed Ollama prompt from actual context token IDs. It has an extra blank line after the system header compared with the default HF template. Training and inference now share the captured prefix. Twelve development documents passed token round-trip checks and byte-identical chat/raw response checks.
- Compared greedy decoding separately with [Qwen's recommended non-thinking sampling settings](https://qwen.readthedocs.io/en/stable/getting_started/quickstart.html). Added adapter reload, merge, and quantized-export quality checks with matching source, prompt, prefix tokens, grammar, seed, context and output budget.

The production extractor and its default model were not changed. Runtime app dependencies were not changed; training dependencies are isolated in `work/qlora-py312`.

## Prompt and decoding checks

All results below are first-pass extraction from synthetic text. Extra entries include placeholders and incorrect field/value assignments; they are not all fabricated clinical facts.

| Condition, 12 development documents | Recovered / reference facts | Extra entries | Truncated or invalid JSON |
|---|---:|---:|---:|
| Original prompt, temperature 0 | 79 / 92 | 26 | 0 |
| Selected minimal prompt, temperature 0 | 80 / 92 | 26 | 0 |
| Selected prompt, temperature 0.7 / top_p 0.8 / top_k 20, seed 20261111 | 80 / 92 | 26 | 0 |
| Same sampling, seed 20261112 | 80 / 92 | 29 | 0 |

The selected prompt passed the limited development non-regression gate; this one-fact difference does not establish general superiority. Placeholder entries increased from 14 to 17, while documents violating the sparse output contract stayed at nine. Larger prompt candidates were rejected. Greedy decoding was retained. Thinking is disabled only for this experiment. Context is 8,192 tokens, generation is capped at 2,048 tokens, and incomplete answers are rejected rather than scored as successful partial responses.

## Examples and review limits

The separately versioned balanced corpus has 300 training, 12 development, 12 validation, and 60 reserved test records, with 384 distinct family IDs. Training contains 2,300 target entries covering all 40 fields and 89 distinct prescribed-medication entries. Cases vary values, narrative wording, dates, doses, multiple clinical entries, historical/current medication, explicit negatives, missing information, conflicting dates of birth, wrapped lines and incomplete transmissions. Each training scenario has both document types; transmission labels are scheduled independently.

The independent auditor reads serialized files and checks their hashes, full source annotation, literal evidence spans, messages versus keys, placeholders, field coverage, and split isolation. Development sources were manually inspected. These are generated and agent-reviewed examples, not hundreds of clinician-reviewed cases. Existing datasets and the first experiment's results remain separate.

Before final model outputs were read, evaluation was fixed at 24 generated test documents: two per scenario with opposite document types, covering all 40 fields and 184 reference facts. The other 36 remain reserved. Six separately authored challenge documents add 53 facts, compound lines, different wording, unrelated patient/document identifiers, historical medication, explicit negatives versus absence, wrapped text, conflicting identifiers, and an absent report with an interrupted transmission. They were not used for training or checkpoint selection.

## Training and checkpoint selection

Base: official Qwen/Qwen3-8B, revision `b968826d9c46dd6066d109eabc6255188de91218`. Local GPU: RTX 4070 Laptop, 8 GiB. NF4 double quantization, BF16 computation, rank 4 / alpha 8, all-linear targets, learning rate 5e-5, AdamW, batch 1 / accumulation 4, seed 20261110, gradient checkpointing, and chunked completion loss. No examples were dropped or truncated; training lengths were 785–1,208 tokens.

One-step feasibility runs reserved 7.02 GiB for q/v adapters and 7.25 GiB for all-linear adapters. The completed run updated 10,911,744 parameters across 504 tensors, took 1,443.856 seconds including validation, and peaked at 7.498 GiB reserved GPU memory. The 75-update run presented all 300 examples once. **Selected checkpoint 50 had seen 200 presentations**; it was selected before test inference.

Validation used four fixed documents from the 12-document validation split: 001, 002, 003 and 005, totaling 33 facts. This is a small selection set.

| Checkpoint | Recovered facts | Extra entries | Missing facts | Eligible against step 0 |
|---|---:|---:|---:|---|
| 0 | 29 | 11 | 4 | Reference |
| 25 | 28 | 1 | 5 | No: recall declined |
| **50** | **33** | **1** | **0** | **Yes, selected** |
| 75 | 32 | 0 | 1 | Yes, lower fact recovery than 50 |

The saved checkpoint-50 adapter reproduced all four original validation answers byte-for-byte after reload. All 252 LoRA B tensors are nonzero and all adapter weights are finite. Lower final training loss did not determine selection.

## Quality at export stages

The same four documents, source-only prefixes and decoding settings were evaluated at each stage.

| Stage | Recovered / 33 | Extra entries | Precision | Recall |
|---|---:|---:|---:|---:|
| Saved adapter on NF4 base, HF | 33 | 1 | 97.1% | 100% |
| Merged checkpoint reloaded as NF4, HF | 33 | 6 | 84.6% | 100% |
| Merged F16 GGUF, Ollama | 28 | 4 | 87.5% | 84.8% |
| Final Q4_K_M GGUF, Ollama | 29 | 3 | 90.6% | 87.9% |

All stages completed without truncation or missing/incorrect patient identifiers. Their extra-entry counts include 1, 6, 2 and 3 placeholders respectively. The F16 export additionally confused some clinic/service roles; both native exports omitted clinical entries in validation-005. The exported candidates fail the gate against the saved adapter.

Reloading the merged checkpoint as NF4 is an additional re-quantization diagnostic, not full-precision HF inference. F16 GGUF is the full-precision merged inference check. HF and Ollama differ in kernels and grammar implementation, so the cross-backend difference cannot be assigned solely to merging or quantization. Under the same native backend, Q4 recovered one more fact than F16 on these cases: this is **not** evidence that 4-bit quantization caused the entire loss. A plain HF CPU BF16 throughput probe took 162 seconds to emit its first token while another job ran; it is not an accuracy result or a fair office-runtime benchmark.

The BF16 merge completed with materialized CPU tensors and safe-merge checks. Tensor auditing found exactly the expected 252 projection tensors changed in Q4 and the other 147 remained byte-identical to the matched untuned export. All merged F16 tensors are finite. Original chat template, license, and sampling parameters were preserved on import.

Final Q4 file: 5,027,783,680 bytes. SHA256: `8b004a8e3ac4f27d3ddb27a7682ef4c1c742d54848b4b3164f73bd66e8551cde`.

## Final held-out comparison

Evaluation completed against current installed Qwen, the matched untuned Q4 export, and the new Q4 export. All three used the selected prompt, identical prepared source-only prefixes, grammar and decoding. Adoption was already blocked by the export-stage regression before this test began. No weights, settings, prompts or keys were changed after seeing test outputs.

**24 generated referrals, 184 reference facts:**

| Model | Recovered | Extra entries | Precision | Recall | Exact documents |
|---|---:|---:|---:|---:|---:|
| Current installed Qwen | 154 | 55 | 73.7% | 83.7% | 2 / 24 |
| Matched untuned Q4 | 161 | 51 | 75.9% | 87.5% | 1 / 24 |
| New tuned Q4 | 165 | 30 | 84.6% | 89.7% | 2 / 24 |

**Six separately authored referrals, 53 reference facts:**

| Model | Recovered | Extra entries | Precision | Recall | Exact documents |
|---|---:|---:|---:|---:|---:|
| Current installed Qwen | 41 | 13 | 75.9% | 77.4% | 0 / 6 |
| Matched untuned Q4 | 40 | 18 | 69.0% | 75.5% | 0 / 6 |
| New tuned Q4 | 47 | 5 | 90.4% | 88.7% | 2 / 6 |

Across the 30 documents, the new candidate recovered 212/237 facts with 35 extra entries, versus current Qwen's 195/237 with 68 extras and the matched control's 201/237 with 69. Combined precision/recall were 85.8%/89.5%, versus 74.1%/82.3% for current Qwen. These are normalized exact field/value metrics, not clinician-rated accuracy. The new model's 96% accuracy across all fields includes many correctly empty fields and must not be presented as 96% fact recovery or as satisfying the pilot's required-field/state targets.

All 90 requests completed without truncation or invalid JSON, and returned the requested model tags. The stricter sparse contract still rejected 13 of the tuned model's 30 answers, versus 22 for current Qwen. The candidate had three unsupported cited spans, one incorrect evidence range, and only four entirely exact documents. There were no patient-identity errors on the six authored challenge cases, but the generated set still had one missing identity entry and two extra identity entries, including an absence placeholder.

Important remaining errors:

- `R2-unseen-021`: supplied a patient ID that was not explicitly stated as an identifier. Its characters occurred inside the synthetic patient name and document metadata, showing that literal substring support alone cannot validate a field's role.
- `R2-unseen-044`: changed the source fax `202-555-0182` to `202-533-0182`. This is a numeric-copying error.
- `R2-unseen-018`: recovered a wrapped consultation question but cited only line 3 instead of lines 2–3.
- `HC-03`: recovered both medication entries but omitted their dates. `HC-01` still mixed clinician and organization text and missed the referral date. `HC-04` missed a wrapped requested service and an explicit negative surgical history.

Median GPU-assisted request times were 7.50 seconds for current Qwen, 7.39 for the matched control and 4.46 for the candidate, with cold first requests included in the sets. Different output lengths contribute to this difference. These short-text GPU timings do not establish CPU-only packet or staff-intake performance.

The next development experiment should check checkpoint choices through the final quantized runtime and test merge precision/representation separately. Add independently reviewed examples targeting metadata-derived identifiers, exact numeric copying, dated medication entries and wrapped evidence. Keep the now-observed 24-plus-6 test documents out of future model selection; 36 generated records remain reserved. More rank or a framework switch is not justified by these results alone.

## What the pasted optimization advice changes

All-linear targeting is a useful controlled change and is supported by [PEFT](https://huggingface.co/docs/peft/developer_guides/quantization). Completion masking, NF4, BF16 and alpha equal to twice rank were already used in the first failed experiment, so their absence cannot explain that failure. Exact formatting, better examples, validation selection and export checks matter alongside adapter capacity.

The one-step adapter profiles establish memory feasibility, not an all-linear versus q/v quality advantage. Several variables changed since v1; this study cannot attribute any improvement solely to layer coverage.

`alpha = 2 × rank` is a starting choice, not a mandatory ratio. BF16 has a wider exponent range than FP16, but hardware/backend measurements determine throughput. [FlashAttention-2](https://arxiv.org/abs/2307.08691) improves memory and execution efficiency; dense attention computation remains quadratic in sequence length. Gradient accumulation increases effective batch size and does not remove the activation memory needed for one example. Checkpointing remains necessary for this measured configuration. Unsloth may help speed, but its advertised multiplier is not a measured result for this laptop, and switching frameworks mid-experiment would confound the comparison. No Unsloth or FlashAttention dependency was added.

## Reproduction and artifacts

From the workspace, use the pinned local training environment with `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`. The passed gate rechecks prompt, data and proof hashes before any training updates. Choose new output paths; existing results are protected against overwrite.

```powershell
./work/qlora-py312/Scripts/python.exe -m evaluation.qlora_train --base work/qlora-experiment/base-hf --data work/refinement-v2/data-balanced --output work/refinement-v2/replay-training --steps 75 --max-length 2048 --gate-file work/refinement-v2/training-gate-balanced.json --prompt work/refinement-v2/prompt-minimal.txt --rank 4 --targets all-linear --learning-rate 0.00005 --validation work/refinement-v2/data-balanced/validation.jsonl --validation-ids R2-validation-001 R2-validation-002 R2-validation-003 R2-validation-005 --validate-every 25
./work/qlora-py312/Scripts/python.exe -m evaluation.qlora_merge --base work/qlora-experiment/base-hf --adapter work/refinement-v2/replay-training/checkpoint-50/adapter --output work/refinement-v2/replay-merged
./work/qlora-py312/Scripts/python.exe work/qlora-experiment/tools/source/ggml-org-llama.cpp-940a30e/convert_hf_to_gguf.py work/refinement-v2/replay-merged --outfile work/refinement-v2/replay-F16.gguf --outtype f16
./work/qlora-experiment/tools/llama-bin/llama-quantize.exe work/refinement-v2/replay-F16.gguf work/refinement-v2/replay-Q4_K_M.gguf Q4_K_M 8
```

Select the replay's recorded checkpoint rather than assuming a future rerun must select 50. Start the isolated Ollama service and import using the preserved Modelfiles, with paths updated for replay exports. The superseded experiment report was removed. For the preserved local runtime, set `OLLAMA_MODELS` to `work/qlora-experiment/ollama-models`, `OLLAMA_HOST` to `127.0.0.1:11436`, `OLLAMA_NO_CLOUD=1`, `OLLAMA_MAX_LOADED_MODELS=1`, and `OLLAMA_NUM_PARALLEL=1`, then start the local Ollama executable with `serve`. In the inference terminal set `REFERRAL_OLLAMA_URL=http://127.0.0.1:11436`. The shared model resources and archived source scripts remain available.

Local artifacts under `work/refinement-v2` include the balanced dataset and audit, frozen challenge, prompt and training gates, decoding reports, checkpoint selection, training log, dependency lock, source archive and hashes, adapter parity/integrity checks, merged checkpoint, GGUF files, import/weight audits, and extended stage comparison. `final-evaluation-freeze.json` records the fixed candidate and test protocol before inference. Prepared prompt files contain no answer keys.

- [Balanced dataset manifest](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/data-balanced/manifest.json>) and [independent audit](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/data-balanced/audit.json>)
- [Checkpoint selection](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/train-balanced/selection.json>)
- [Export-stage comparison](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/stage-comparison-extended.json>)
- [Generated test outputs](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/unseen-comparison/results.json>) and [separately authored challenge outputs](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/challenge-comparison/results.json>)
- [Combined results and verification](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/final-summary.json>)
- [Experimental Q4 model](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/refined-Q4_K_M.gguf>) and [adapter](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/train-balanced/checkpoint-50/adapter/adapter_model.safetensors>)
- [Weight audit](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/weight-audit.json>) and [dependency lock](<C:/Users/david/Documents/Referral Bot/work/refinement-v2/training-requirements-lock.txt>)

## Verification and limits

104 unit tests passed, including prompt coverage, field roles, per-document identity regression, serialized audit corruption, source mismatches between stages, and Windows line-ending hash handling. The memory-saving completion loss and adapter gradients also passed the earlier tiny-model equivalence check. Source and data freeze hashes were rechecked after exports and after all test inference. All 90 response model tags were verified. The owned isolated Ollama service on port 11436 was stopped after unloading its model; the application service was left alone.

This is synthetic, short-text, GPU-assisted extraction research. It does not validate OCR/scans, full referral packets, staff workflow, clinician accuracy, CPU-only office performance, thinking mode, installation/reboot offline behavior, or clinical use. The reserved test is small, and generated cases share scenario patterns. No pilot release gate or real-patient deployment is approved by these results.

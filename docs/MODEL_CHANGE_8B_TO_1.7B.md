# Model change: tuned Qwen3 8B to tuned Qwen3 1.7B

3 December 2026

Clear Leaf now reads referrals with a fine-tuned Qwen3 1.7B (`clearleaf-qwen3-1.7b:q8`) instead of a
fine-tuned Qwen3 8B (`referral-refinement-v2:q4`). The 8B model, its training code, its release kit and
its records have been removed from the project.

## Why change

The 8B was a 5.03 GB download. That was the main obstacle to installing the app on another computer.
The 1.7B is 1.83 GB, and 1.1 GB in its 4-bit build.

|                         | Tuned 8B (removed)            | Tuned 1.7B (now the default)   |
|-------------------------|-------------------------------|--------------------------------|
| Parameters              | about 8.2 billion             | about 1.7 billion              |
| Download                | 5.03 GB (4-bit)               | 1.83 GB (8-bit), 1.1 GB (4-bit) |
| Fits on an 8 GB card    | not measured                  | yes, fully (measured)          |
| Time per referral       | not measured on this test     | about 1 to 1.5 seconds         |
| Thinking                | off                           | off                            |
| Instructions sent       | long prompt in three layers   | one short prompt               |
| How it was tuned        | QLoRA on a 4-bit copy, rank 4 | LoRA at 16-bit, rank 16        |
| Text per request        | 2,000 characters, 24 lines    | 2,400 characters, 24 lines     |

## Why a small model is enough

The model's job shrank before the model did. On 2 December the app became rules first:

1. Rules read labelled lines, letter headers, sign-offs and packed fax lines. On the test set the
   rules alone get 204 of 242 details right and none wrong.
2. The model is shown only the lines the rules could not read, at most 24 at a time.
3. The model may only fill blanks. It cannot overwrite a value the rules found.
4. Every value the model returns must appear word for word on the line it cites, or it is dropped.

So the model does a narrow copying task on a few lines, not a whole-document reading task. A narrow
task is what a small model can be trained to do well.

## Results

Same test for every row: the 25 fictional text referrals in
`Synthetic Referrals\08 - New test referrals (text)`, 242 details, run through the app's own pipeline
and scored by `scripts\score_text_referrals.py`. Precision is the share of filled-in values that were right. Recall is the share of all 242 details the app got right.

| Run | Right | Wrong | Blank | Precision | Recall | Seconds for all 25 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rules only | 198 | 0 | 44 | 100% | 81.8% | 1 |
| Untuned 1.7B, long prompt | 210 | 1 | 31 | 99.5% | 86.8% | 1,496 |
| Untuned 1.7B, short prompt | 206 | 2 | 34 | 99.0% | 85.1% | 37 |
| Tuned 1.7B, 8-bit | 215 | 0 | 27 | 100% | 88.8% | 38 |
| Tuned 1.7B, 4-bit | 214 | 1 | 27 | 99.5% | 88.4% | 23 |
| Rules only, with the letter-address rule | 204 | 0 | 38 | 100% | 84.3% | 1 |
| **Tuned 1.7B, 8-bit, with that rule (the app today)** | **221** | **0** | **21** | **100%** | **91.3%** | **25** |

The long-prompt time was inflated by another job using the graphics card during part of that run.

### Without tuning

The untuned 1.7B already helps a little: 8 to 12 more details right than rules alone. It also does
harm. It gave 1 or 2 wrong values, and it turned 4 details the rules had right into blanks (9 with
the long prompt), mostly by reporting a second patient name that the app then treats as a conflict.
With the long prompt it took about a minute per referral.

### With tuning

Against the untuned model on the same short prompt, the tuned 8-bit model gained 10 details and lost 1
(exact McNemar test, p = 0.012):

- Wrong values: 2 to 0.
- Details the rules had right that the model run spoiled: 4 to 0.
- Requested priority: 15 right to 20 of 20. Patient name: 20 to 24.
- No gain on date of birth, referral date or requested specialty.

Against rules alone it gained 17 and lost 0 (p = 0.00002).

Tuning left one gap: the patient's address on a bare line under a letter's "RE:" line. That was
fixed with a rule (`RE_LINE_ADDRESS` in `referral_bot\source_layout.py`), which took the score from
215 to 221.

Still blank today: referral date 8, date of birth 6, requested specialty 6, patient name 1.

### CPU-only runs, 4 December 2026

Same test: 25 fictional text referrals, 242 details. Ollama 0.17.1 was started with the graphics card hidden; it reported 0% of the model on the card and used 8 processor threads. Computer: Intel Core i9-14900HX, 32 GB RAM, Windows 11.

| Run | Seconds for all 25 | Right | Wrong | Blank | Precision | Recall | Peak Ollama memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Graphics card (RTX 4070 Laptop, 8 GB) | 26.0 | 221 | 0 | 21 | 100% | 91.3% | not measured |
| CPU only | 136.6 | 221 | 0 | 21 | 100% | 91.3% | 3.5 GB |
| CPU only, Ollama limited to 4 GB | 138.1 | 222 | 0 | 20 | 100% | 91.7% | 3.5 GB |

Peak Ollama memory is the most memory the model process reserved. The 4 GB limit was a cap on the memory Ollama could reserve, not on the computer's RAM. The one detail that differs between the two CPU runs is the referral date in file 17.

Not measured: a computer with 8 GB of RAM in total, and any other processor.

## How the 1.7B was tuned

- Base: Qwen/Qwen3-1.7B at 16-bit, no quantisation. Plain LoRA, rank 16, all linear layers.
- Data: 2,482 training and 241 validation requests, captured from the app's own request code on
  2,000 generated fictional referrals (`evaluation\small_model_data.py`). No teacher model.
- Training: `evaluation\lora_train_small.py`, 2 passes, 137 minutes on an RTX 4070 Laptop (8 GB),
  plus about 28 minutes of validation checks.
- Export: `evaluation\qlora_merge.py`, then llama.cpp to GGUF, then `ollama create`.
- The 25 test referrals were not used for training or for choosing the checkpoint.

Full detail: `run-results\checks\2026-12-03-qwen3-1.7b-baseline\README.txt`.

## Could the model be smaller still

Probably, and it is worth testing. The reasons to expect it:

- The rules do most of the work, and they get better with each rule added. Every rule removes lines
  from the model's share.
- The checks catch a model that invents values, so a weaker model costs blanks, not errors.
- Going from 8-bit to 4-bit (1.83 GB to 1.1 GB) cost one detail on this test.

The next test is a Qwen3 0.6B student trained on the same data with the same script. It is a
candidate only if it keeps wrong values at or near 0 and stays within a few details of 221. Nothing
smaller than 1.7B has been trained or scored yet, so this is an expectation, not a result.

## What was changed in the project

- `referral_bot\extraction.py`: default model is `clearleaf-qwen3-1.7b:q8`; thinking off and the short
  prompt are the defaults. `REFERRAL_THINKING=1`, `REFERRAL_PROMPT=long` and `REFERRAL_MODEL` still
  override.
- `app.py` and `scripts\launch.ps1`: use and name the new model.
- Removed: the 8B training, comparison, hardware-benchmark and release scripts and their tests; the
  8B prompt and contract files; the 8B training files under `work\`; the packaged 8B release and the
  GitHub and Hugging Face copies; the 8B run records; the two 8B models in Ollama.

## Limits

- **The 8B was never scored on this test.** There is no measured accuracy comparison between the 8B
  and the 1.7B. This document shows that the 1.7B is good on this test, not that it equals the 8B.
- All documents are synthetic. Nothing here shows accuracy on real referrals, scans or handwriting.
- 242 details is a small test. The intervals for the model runs overlap; differences of a few
  details are noise.
- The rules, including the letter-address rule, were written while looking at these 25 referrals, so
  the rules' share of every score is optimistic.
- There is no packaged installer or published copy of the 1.7B version yet. On another computer the
  model must be created in Ollama from `work\small-1.7b\clearleaf-1.7b-Q8_0.gguf`.

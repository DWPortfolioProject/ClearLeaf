# Clear Leaf Qwen3 1.7B Q8_0

Clear Leaf uses a fine-tuned Qwen3 1.7B model for one narrow job: copying details
out of the few lines of a referral that the app's written rules could not read.
It is not a general assistant and not a medical model.

Clear Leaf's fine-tuning and the reported evaluations used synthetic referral
documents containing fictional patient information. The reported scores are
measured results from processing those documents. This statement does not
describe Qwen3's original pretraining data.

This model replaced a fine-tuned Qwen3 8B (5.03 GB) on 3 December 2026. **The 8B
was never scored on the test below, so there is no measured accuracy comparison
between the two.** The results show that the 1.7B is good on this test, not that
it equals the 8B.

## How the app uses it

1. Rules read labelled lines, letter headers, sign-offs and packed fax lines.
2. The model is shown only the lines the rules could not read, at most 24 at a time.
3. The model may only fill blanks. It cannot overwrite a value the rules found.
4. Every value the model returns must appear word for word on the line it cites,
   or it is dropped.

## Results — 3 December 2026

One test: 25 fictional text referrals, 242 details (10 per referral where
present), run through the app's own pipeline. Precision is the share of filled-in values that were right. Recall is the share of all 242 details the app got right.

| Run | Right | Wrong | Blank | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rules only, no model | 204 | 0 | 38 | 100% | 84.3% |
| Rules + tuned model (the app's default) | 221 | 0 | 21 | 100% | 91.3% |

A blank is a detail the app left empty for staff
to fill. Still blank in the default run: referral date 8, date of birth 6,
requested specialty 6, patient name 1. All 25 referrals were processed in about
26 seconds in total on an RTX 4070 Laptop (8 GB), with the model fully on the card.

### Tuned against untuned

Measured before one later rule (the patient's address under a letter's "RE:"
line) was added, on the same short prompt:

| Run | Right | Wrong | Blank |
|---|---:|---:|---:|
| Rules + untuned Qwen3 1.7B | 206 | 2 | 34 |
| Rules + tuned model | 215 | 0 | 27 |

Tuning gained 10 details and lost 1 (exact McNemar test, p = 0.012). Wrong values
went from 2 to 0. Details the rules had right that the model run spoiled went
from 4 to 0. Requested priority went from 15 to 20 of 20. There was no gain on
date of birth, referral date or requested specialty.

Sources: [rules only](research/rules-only.json),
[rules and tuned model](research/rules-and-tuned-model.json),
[rules and untuned model](research/rules-and-untuned-model.json),
[tuned model before the address rule](research/rules-and-tuned-model-before-address-rule.json)
and [the test record](research/qwen3-1.7b-test-record.txt).

### What was measured, and what was not

- All documents are synthetic. Nothing here shows accuracy on real referrals.
- These are text files. Scanned PDFs, images and handwriting were not part of
  this test, so OCR quality is not measured here.
- 242 details is a small test. Differences
  of a few details are noise.
- The rules, including the address rule, were written while looking at these 25
  referrals, so the rules' share of every score is optimistic. The 25 referrals
  were not used to train the model or to choose the checkpoint.
- The test scores 10 details per referral. The app supports 70 fields; the other
  fields are not evaluated here.
- The scores are for the whole pipeline (rules, model, checks), not for the model
  on its own.

### CPU-only runs, 4 December 2026

Same test: 25 fictional text referrals, 242 details. Ollama 0.17.1 was started with the graphics card hidden; it reported 0% of the model on the card and used 8 processor threads. Computer: Intel Core i9-14900HX, 32 GB RAM, Windows 11.

| Run | Seconds for all 25 | Right | Wrong | Blank | Precision | Recall | Peak Ollama memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Graphics card (RTX 4070 Laptop, 8 GB) | 26.0 | 221 | 0 | 21 | 100% | 91.3% | not measured |
| CPU only | 136.6 | 221 | 0 | 21 | 100% | 91.3% | 3.5 GB |
| CPU only, Ollama limited to 4 GB | 138.1 | 222 | 0 | 20 | 100% | 91.7% | 3.5 GB |

Peak Ollama memory is the most memory the model process reserved. The 4 GB limit was a cap on the memory Ollama could reserve, not on the computer's RAM. The one detail that differs between the two CPU runs is the referral date in file 17.

Not measured: a computer with 8 GB of RAM in total, and any other processor.

The saved score files are `research/cpu-only-no-cap.json` and
`research/cpu-only-ollama-capped-4gb.json`.

## Model file and runtime

Setup downloads the tuned model from
[TimeSeriesDave/clearleaf-qwen3-1.7b-referral-GGUF](https://huggingface.co/TimeSeriesDave/clearleaf-qwen3-1.7b-referral-GGUF)
and configures it automatically. Follow [INSTALL.md](INSTALL.md).

- File: `clearleaf-1.7b-Q8_0.gguf`, 1,834,426,208 bytes (1.83 GB).
- SHA-256: `fae5c9860d7e20c2493b8647e978c46b84f6640e2c0e10a08a553572c2aac0bf`.
- Runtime model tag: `clearleaf-qwen3-1.7b:q8`.
- Thinking off; one short prompt; temperature 0; no fixed seed; context 8192
  tokens; output cap 4096 tokens per request; at most 2,400 characters and 24
  lines of source text per request.
- Base: Qwen/Qwen3-1.7B revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`.

## How it was tuned

- Qwen/Qwen3-1.7B at 16-bit, no quantisation. Plain LoRA, rank 16, all linear layers.
- 2,482 training and 241 validation requests, captured from the app's own request
  code on 2,000 generated fictional referrals. No real patient data. No teacher model.
- 2 passes, 137 minutes on an RTX 4070 Laptop (8 GB).
- The adapter was merged into the base, converted to GGUF with llama.cpp and
  quantised to 8-bit (Q8_0).

Running the GGUF in a chat interface does not reproduce the app's rules, prompt
or checks, so the app scores do not describe that use. Without the app's checks
nothing stops the model returning a wrong value.

## Limits

No real-patient or clinical validation, frontier-model comparison, minimum-spec
hardware test or staff-time study has been performed. Staff must check extracted
values against the cited source lines and original document images. The app does
not send referrals, diagnose, assign clinical urgency or verify payer information.
English only; the test referrals use Australian-style layouts, addresses and dates.

## Licenses

Clear Leaf tuning contributions are offered under CC BY-NC 4.0 to the extent the
project owns applicable rights; see [MODEL_TERMS.md](MODEL_TERMS.md) and
[MODEL_NONCOMMERCIAL_LICENSE.txt](MODEL_NONCOMMERCIAL_LICENSE.txt).
Upstream Qwen material retains Apache-2.0 in [QWEN_APACHE-2.0.txt](QWEN_APACHE-2.0.txt).
The app separately uses PolyForm Noncommercial in LICENSE. Upstream rights and
notices remain intact.

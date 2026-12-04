# Clear Leaf

A local referral-review workbench. It reads a referral with written rules first,
then uses a small fine-tuned Qwen3 1.7B model only for the lines the rules could
not read. It checks administrative completeness and prepares editable summaries
for staff review. All bundled examples are fictional.

## The point of this project

**A very small model can help with a big job, if the job is cut down to fit it.**

Reading a whole referral is a big task. Clear Leaf does not hand that task to the
model. Written rules do most of the reading, the model is shown only the few
lines the rules could not read, and every value it returns is checked against
the line it came from. That leaves the model a narrow copying task, which a
1.7-billion-parameter model that fits in 1.83 GB can be tuned to do.

On the project's test (25 fictional referrals, 242 details) the rules alone got
204 right. Adding the small tuned model took that to 221 right with 0 wrong.
The limits of that test are listed below and in [MODEL_CARD.md](MODEL_CARD.md).

**Start with [INSTALL.md](INSTALL.md). Windows x64 is the supported setup path.**

1. Download this repository using **Code → Download ZIP**, then extract it to a writable folder.
2. Double-click **Setup Clear Leaf.cmd**. It checks Python 3.13 x64, Ollama and
   Tesseract, and uses Windows Package Manager to install missing tools. Complete
   any installer prompts; include English data in Tesseract. Manual installation
   links are in [INSTALL.md](INSTALL.md).
3. Setup then installs app dependencies and downloads the finished
   **1.83 GB tuned model** from
   [TimeSeriesDave/clearleaf-qwen3-1.7b-referral-GGUF](https://huggingface.co/TimeSeriesDave/clearleaf-qwen3-1.7b-referral-GGUF).
   It verifies the exact file checksum and installs the tested model template.
4. Double-click **Launch Clear Leaf.cmd**. Open `http://127.0.0.1:8501` and upload
   `examples/quickstart/referral.txt`.

Plan for **10 GB free storage**, plus referral documents and backups. This and
**16 GB RAM are planning estimates; neither has been validated.** A graphics card
is optional. The model fits fully on an 8 GB card (measured on an RTX 4070 Laptop).
CPU only, with no graphics card: 136.6 seconds for 25 referrals on an Intel
i9-14900HX, with Ollama using 3.5 GB (see [MODEL_CARD.md](MODEL_CARD.md)).
A computer with 8 GB of RAM in total has not been tested.

Setup downloads the finished model once from Hugging Face and verifies it.
After setup, Clear Leaf processes documents locally without a paid model API.
Interrupted downloads can resume when setup is run again.

## How it reads a referral

1. Rules read labelled lines, letter headers, sign-offs and packed fax lines.
2. The model is shown only the lines the rules could not read, at most 24 at a time.
3. The model may only fill blanks. It cannot overwrite a value the rules found.
4. Every value the model returns must appear word for word on the line it cites,
   or it is dropped.

**Rules only, no AI** is available under *Local setup and diagnostics* and needs
no model or graphics card.

Clear Leaf used to need a 5 GB Qwen3 8B model. Because the rules now do most of
the reading, a 1.83 GB model is enough. See
[why Clear Leaf moved to a smaller model](docs/WHY_A_SMALLER_MODEL.md).

## Latest measured results

One test: 25 fictional text referrals, 242 details, run through the app. Precision is the share of filled-in values that were right. Recall is the share of all 242 details the app got right.

| Run | Right | Wrong | Blank | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rules only, no model | 204 | 0 | 38 | 100% | 84.3% |
| Rules + tuned model (the default) | 221 | 0 | 21 | 100% | 91.3% |

The rules were written while looking at these 25 referrals, so the rules' share
of each score is optimistic. 242 details is a small test. These are text files;
scanned documents were not part of this test. See [MODEL_CARD.md](MODEL_CARD.md)
for the comparison with the untuned model, how the model was tuned, and the
limits. These are development results, not clinical validation.

## Included

- The Clear Leaf app: rules-first reading, OCR for scans, source evidence for
  every value, a referral queue, bulk select and Trash, and local draft recovery.
- Checksum-pinned RapidOCR assets with independent Tesseract checks for disputed
  scanned identifiers and doses. Setup installs these assets without OCR downloads.
- A downloader that checks file size and SHA-256 before installing the model.
- The tested model template, parameters and upstream license notices.
- Fictional examples, tests, the evaluation and model-tuning scripts, and the
  saved score files in `research`.

See [the changelog](docs/CHANGELOG.md) for the change history.

See [MODEL_CARD.md](MODEL_CARD.md) for results and measured limits,
[VALIDATION.md](VALIDATION.md) for installation verification, and
[docs/WORKBENCH.md](docs/WORKBENCH.md) for the review workflow.

## Scope and licensing

This is an experimental synthetic-data demonstration. Staff must verify output
against its source. It is not clinically validated and does not autonomously
diagnose, triage, send referrals or verify payer coverage.

With the supplied launcher, referral documents, extracted results and review
history are stored in the local `data` folder. Model requests stay on the same
computer; the app has no endpoint for sending referral data to the project author.
Streamlit usage telemetry is disabled. A cloud-synced folder such as OneDrive can
still copy local files through that separate service.

Original application code uses **PolyForm Noncommercial 1.0.0** in LICENSE.
Clear Leaf tuning contributions are offered under **CC BY-NC 4.0**, to the extent
the project owns applicable rights. Read [MODEL_TERMS.md](MODEL_TERMS.md) and
[LICENSING.md](LICENSING.md). Upstream Qwen material retains Apache-2.0 and other
components retain their own licenses. This is noncommercial/source-available,
not OSI open source.
